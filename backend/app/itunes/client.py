"""iTunes Search API client.

- ``search(term)``         free-text song search
- ``lookup(ids)``          metadata for known track IDs (batched)
- ``top_song_ids(genre)``  per-genre Top Songs chart -> track IDs (feed is awkward,
                           so we take only the IDs and ``lookup`` them)
- ``download_preview(url)`` context manager yielding a temp file that is ALWAYS
                           deleted afterwards (project rule: never keep audio)

Every API call goes through a shared token bucket (~20 req/min) and a retry
policy (exponential backoff + full jitter). Previews come from Apple's CDN, which
is not subject to the Search API limit, so downloads skip the bucket.
"""

import logging
import os
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlsplit

import httpx

from app.core.config import Settings
from app.itunes.models import ItunesAlbum, ItunesTrack
from app.itunes.rate_limiter import LimiterBusyError, TokenBucket
from app.itunes.retry import RETRYABLE_STATUS, RetryPolicy

logger = logging.getLogger(__name__)
T = TypeVar("T")

# Apple quirk (found by the live test, 2026-12-12): tiny `limit` values can return
# ZERO results for queries that do match (limit=1 -> 0, limit=3 -> 2). Apple seems
# to apply the limit before its own filtering, so we over-fetch and trim.
MIN_SEARCH_FETCH = 10
LOOKUP_BATCH_SIZE = 150  # Apple accepts many comma-separated IDs per lookup call
# Artist/album lookups return many rows per id (the limit applies per id). Measured
# live 2026-12-15: no truncation at 100 artists x 20 songs (2,100 rows) or 25 x 100
# (2,438 rows); 100 album tracklists answered 100/100. Guarded by test_itunes_live.py.
# Planners keep ids x per-id limit within MAX_LOOKUP_ROWS: beyond what was measured,
# Apple might silently drop artists (a famous batch of 50 x 150 would be ~7,500 rows).
ARTIST_BATCH_SIZE = 50
ALBUM_BATCH_SIZE = 100
MAX_LOOKUP_ROWS = 2_400
ALLOWED_DOWNLOAD_HOST_SUFFIXES = (".apple.com", ".mzstatic.com")
DOWNLOAD_CHUNK_BYTES = 64 * 1024
PREVIEW_PREFIX, PREVIEW_SUFFIX = "musicrec-", ".m4a"  # temp file names, see the sweep below
USER_AGENT = "musicrec/0.1 (music recommendation research project)"


def sweep_orphaned_previews(
    directory: Path | str | None = None,
    *,
    older_than_s: float = 3600.0,
    now: Callable[[], float] = time.time,
) -> int:
    """Delete our temp previews left behind by a killed process; returns how many.

    `download_preview` deletes its file in `finally`, but a hard kill (out of memory,
    a closed terminal, a CI timeout) never runs `finally`. A real download lives for
    seconds, so a file older than `older_than_s` belongs to a dead process.
    """
    folder = Path(directory or tempfile.gettempdir())
    removed = 0
    for path in folder.glob(f"{PREVIEW_PREFIX}*{PREVIEW_SUFFIX}"):
        try:
            if now() - path.stat().st_mtime > older_than_s:
                path.unlink()
                removed += 1
        except OSError:  # vanished meanwhile, or still open elsewhere: skip it
            continue
    if removed:
        logger.warning("orphaned_previews_deleted", extra={"count": removed, "dir": str(folder)})
    return removed


class ItunesError(Exception):
    """A request to iTunes failed permanently (or after all retries)."""


class ItunesUnavailableError(ItunesError):
    """Every retry hit a transient condition (DNS, connection, timeout, 429/5xx).

    Only transient conditions are retried, so running out of retries means iTunes
    can't be reached right now, not that this request is bad. Callers shouldn't
    hold it against the track (Task 7: a 2-minute DNS outage once failed 230 tracks).
    """


class _RetryableError(Exception):
    def __init__(self, reason: str, retry_after: str | None = None) -> None:
        super().__init__(reason)
        self.retry_after = retry_after


class ItunesClient:
    def __init__(
        self,
        *,
        country: str = "US",
        api_base: str = "https://itunes.apple.com",
        http: httpx.Client | None = None,
        limiter: TokenBucket | None = None,
        retry: RetryPolicy | None = None,
        max_preview_bytes: int = 10 * 1024 * 1024,
        timeout_seconds: float = 15.0,
        connect_timeout_seconds: float = 5.0,
        max_wait_seconds: float | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.country = country.upper()
        self.api_base = api_base.rstrip("/")
        # One pooled client for the whole lifetime: reuses TCP+TLS connections (keep-alive)
        self._http = http or httpx.Client(
            timeout=httpx.Timeout(timeout_seconds, connect=connect_timeout_seconds),
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
        )
        self._limiter = limiter or TokenBucket.per_minute(20, burst=3)
        self._retry = retry or RetryPolicy()
        self._max_preview_bytes = max_preview_bytes
        self.api_calls = 0  # HTTP requests made (the crawl planner budgets these)
        self._max_wait = max_wait_seconds  # None: wait as long as the limit needs (crawl)
        self._sleep = sleep

    @classmethod
    def from_settings(cls, settings: Settings, *, request_path: bool = False) -> "ItunesClient":
        """`request_path=True` is the API's client (a visitor is waiting): it waits at
        most `api_itunes_max_wait_seconds` for the rate limit and retries once, quickly,
        then reports iTunes as unavailable. The crawl's client waits as long as needed."""
        return cls(
            country=settings.itunes_country,
            api_base=settings.itunes_api_base,
            timeout_seconds=min(settings.itunes_timeout_seconds, 8.0)
            if request_path
            else settings.itunes_timeout_seconds,
            connect_timeout_seconds=settings.itunes_connect_timeout_seconds,
            limiter=TokenBucket.per_minute(
                settings.itunes_requests_per_minute, burst=settings.itunes_burst
            ),
            retry=RetryPolicy(max_attempts=2, max_delay=2.0)
            if request_path
            else RetryPolicy(max_attempts=settings.itunes_max_attempts),
            max_preview_bytes=settings.max_preview_mb * 1024 * 1024,
            max_wait_seconds=settings.api_itunes_max_wait_seconds if request_path else None,
        )

    # ------------------------------------------------------------ lifecycle

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "ItunesClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ------------------------------------------------------------ public API

    def search(self, term: str, limit: int = 10) -> list[ItunesTrack]:
        term = term.strip()
        if not term:
            return []
        limit = max(1, min(limit, 200))
        data = self._get_json(
            f"{self.api_base}/search",
            params={
                "term": term,
                "country": self.country,
                "media": "music",
                "entity": "song",
                "limit": max(limit, MIN_SEARCH_FETCH),
            },
        )
        return _parse_results(data)[:limit]

    def lookup(self, track_ids: Iterable[int]) -> list[ItunesTrack]:
        ids = list(dict.fromkeys(int(i) for i in track_ids))  # dedupe, keep order
        tracks: list[ItunesTrack] = []
        for start in range(0, len(ids), LOOKUP_BATCH_SIZE):
            batch = ids[start : start + LOOKUP_BATCH_SIZE]
            data = self._get_json(
                f"{self.api_base}/lookup",
                params={
                    "id": ",".join(map(str, batch)),
                    "country": self.country,
                    "entity": "song",
                },
            )
            tracks.extend(_parse_results(data))
        return tracks

    def artist_albums(
        self, artist_ids: Iterable[int], per_artist: int = 5
    ) -> dict[int, list[ItunesAlbum]]:
        """Each artist's newest albums and singles (``sort=recent``), keyed by the
        artist that was asked for (see ``_group_by_requested_artist``)."""
        grouped: dict[int, list[ItunesAlbum]] = {}
        for data in self._lookup_batches(
            artist_ids,
            ARTIST_BATCH_SIZE,
            entity="album",
            sort="recent",
            limit=_clamp(per_artist),
        ):
            for owner, raw in _group_by_requested_artist(data):
                if (album := ItunesAlbum.from_api(raw)) is not None:
                    grouped.setdefault(owner, []).append(album)
        return grouped

    def album_tracks(self, collection_ids: Iterable[int]) -> list[ItunesTrack]:
        """The full tracklists of these albums (playable songs only)."""
        tracks: list[ItunesTrack] = []
        for data in self._lookup_batches(
            collection_ids, ALBUM_BATCH_SIZE, entity="song", limit=200
        ):
            tracks.extend(_parse_results(data))
        return tracks

    def artist_top_songs(
        self, artist_ids: Iterable[int], per_artist: int
    ) -> dict[int, list[ItunesTrack]]:
        """Each artist's songs in Apple's default order (popularity), keyed by the
        artist that was asked for. Includes joint songs filed under a co-artist's id
        and features on other artists' songs; the caller decides what counts."""
        grouped: dict[int, list[ItunesTrack]] = {}
        for data in self._lookup_batches(
            artist_ids, ARTIST_BATCH_SIZE, entity="song", limit=_clamp(per_artist)
        ):
            for owner, raw in _group_by_requested_artist(data):
                if (track := ItunesTrack.from_api(raw)) is not None:
                    grouped.setdefault(owner, []).append(track)
        return grouped

    def lookup_one(self, track_id: int) -> ItunesTrack | None:
        found = self.lookup([track_id])
        return found[0] if found else None

    def top_song_ids(
        self, genre_id: int, limit: int = 100, country: str | None = None
    ) -> list[int]:
        """A genre's Top Songs chart in one store (default: the client's country)."""
        store = (country or self.country).lower()
        url = (
            f"{self.api_base}/{store}/rss/topsongs/"
            f"limit={max(1, min(limit, 200))}/genre={genre_id}/json"
        )
        entries = self._get_json(url).get("feed", {}).get("entry", [])
        if isinstance(entries, dict):  # a single-entry feed is an object, not a list
            entries = [entries]
        ids = []
        for entry in entries:
            try:
                ids.append(int(entry["id"]["attributes"]["im:id"]))
            except (KeyError, TypeError, ValueError):
                logger.warning("rss_entry_unparseable", extra={"genre_id": genre_id})
        return ids

    @contextmanager
    def download_preview(self, url: str) -> Iterator[Path]:
        """Download a preview to a temp file; the file is deleted when the block exits."""
        _check_download_url(url)
        fd, name = tempfile.mkstemp(prefix=PREVIEW_PREFIX, suffix=PREVIEW_SUFFIX)
        os.close(fd)
        path = Path(name)
        try:
            self._with_retries(lambda: self._stream_to(url, path), what="download_preview")
            yield path
        finally:
            path.unlink(missing_ok=True)

    # ------------------------------------------------------------ internals

    def _lookup_batches(
        self, ids: Iterable[int], batch_size: int, **params: object
    ) -> Iterator[dict[str, Any]]:
        unique = list(dict.fromkeys(int(i) for i in ids))  # dedupe, keep order
        for start in range(0, len(unique), batch_size):
            batch = unique[start : start + batch_size]
            yield self._get_json(
                f"{self.api_base}/lookup",
                params={"id": ",".join(map(str, batch)), "country": self.country, **params},
            )

    def _get_json(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.api_calls += 1  # one per request we make; retries don't count

        def call() -> dict[str, Any]:
            if self._max_wait is None:
                self._limiter.acquire()
            else:
                try:
                    self._limiter.acquire(max_wait=self._max_wait)
                except LimiterBusyError as exc:
                    raise ItunesUnavailableError(f"rate limit busy: {exc}") from exc
            response = self._http.get(url, params=params)
            _raise_for_status(response)
            try:
                return response.json()
            except ValueError as exc:
                raise ItunesError(f"iTunes returned invalid JSON from {url}") from exc

        return self._with_retries(call, what=urlsplit(url).path)

    def preview_is_live(self, url: str) -> bool:
        """Does Apple's audio server still serve this preview? (Task 9 preview refresh)

        One small request: `HEAD`, or a 1-byte ranged `GET` if the server refuses HEAD.
        2xx -> True; 403/404/410 -> False (gone). Anything else, or a network error,
        raises `ItunesUnavailableError`. No retries (a visitor is waiting) and not
        rate-limited: the 20/min limit is the Search API's, not the audio server's.
        """
        _check_download_url(url)
        try:
            response = self._http.head(url)
            if response.status_code == 405:
                response = self._http.get(url, headers={"Range": "bytes=0-0"})
        except httpx.TransportError as exc:
            raise ItunesUnavailableError(f"preview check failed: {exc}") from exc
        if response.is_success:
            return True
        if response.status_code in (403, 404, 410):
            return False
        raise ItunesUnavailableError(f"preview check got HTTP {response.status_code}")

    def _stream_to(self, url: str, path: Path) -> None:
        with self._http.stream("GET", url) as response:
            _raise_for_status(response)
            declared = int(response.headers.get("Content-Length") or 0)
            if declared > self._max_preview_bytes:
                raise ItunesError(f"preview too large ({declared} bytes)")
            written = 0
            with path.open("wb") as f:  # "wb" truncates, so a retry starts clean
                for chunk in response.iter_bytes(DOWNLOAD_CHUNK_BYTES):
                    written += len(chunk)
                    if written > self._max_preview_bytes:
                        raise ItunesError(f"preview exceeded {self._max_preview_bytes} bytes")
                    f.write(chunk)
        if written == 0:
            raise ItunesError("preview download was empty")

    def _with_retries(self, operation: Callable[[], T], *, what: str) -> T:
        attempts = self._retry.max_attempts
        for attempt in range(attempts):
            try:
                return operation()
            except (_RetryableError, httpx.TransportError) as exc:
                retry_after = getattr(exc, "retry_after", None)
                if attempt == attempts - 1:
                    raise ItunesUnavailableError(
                        f"{what} failed after {attempts} attempts: {exc}"
                    ) from exc
                delay = self._retry.delay(attempt, retry_after)
                logger.warning(
                    "itunes_retry",
                    extra={
                        "what": what,
                        "attempt": attempt + 1,
                        "delay_s": round(delay, 2),
                        "reason": str(exc) or type(exc).__name__,
                    },
                )
                self._sleep(delay)
        raise AssertionError("unreachable")  # pragma: no cover


def _raise_for_status(response: httpx.Response) -> None:
    status = response.status_code
    if status in RETRYABLE_STATUS:
        raise _RetryableError(f"HTTP {status}", response.headers.get("Retry-After"))
    if status >= 400:
        raise ItunesError(f"HTTP {status} from {response.request.url}")


def _clamp(limit: int) -> int:
    return max(1, min(int(limit), 200))  # Apple's per-id result limit


def _group_by_requested_artist(data: dict[str, Any]) -> Iterator[tuple[int, dict[str, Any]]]:
    """Pair each result with the requested artist it was returned for.

    A batched artist lookup lists each requested artist's own row, then that
    artist's results (verified live 2026-12-15). A row's ``artistId`` is not enough:
    "Eslabon Armado & Peso Pluma" is filed under Eslabon Armado's id even when it
    came back for Peso Pluma. Rows before the first artist row have no owner.
    """
    owner: int | None = None
    for raw in data.get("results", []):
        if raw.get("wrapperType") == "artist":
            owner = raw.get("artistId")
        elif owner is not None:
            yield owner, raw


def _parse_results(data: dict[str, Any]) -> list[ItunesTrack]:
    tracks = []
    for raw in data.get("results", []):
        track = ItunesTrack.from_api(raw)
        if track is not None:
            tracks.append(track)
    return tracks


def _check_download_url(url: str) -> None:
    """SSRF guard: only fetch audio over HTTPS from Apple's own hosts."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host.endswith(ALLOWED_DOWNLOAD_HOST_SUFFIXES):
        raise ItunesError(f"refusing to download from untrusted URL host {host!r}")
