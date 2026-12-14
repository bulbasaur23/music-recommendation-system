"""ItunesClient tests. All HTTP is mocked with respx: no real network calls."""

import os
import tempfile
from pathlib import Path

import httpx
import pytest
import respx

from app.itunes.client import (
    ItunesClient,
    ItunesError,
    ItunesUnavailableError,
    sweep_orphaned_previews,
)
from app.itunes.retry import RetryPolicy

API = "https://itunes.apple.com"
PREVIEW_URL = "https://audio-ssl.itunes.apple.com/itunes-assets/x/preview.m4a"


def song(track_id: int = 1, **overrides) -> dict:
    """A trimmed copy of a real iTunes search result."""
    return {
        "wrapperType": "track",
        "kind": "song",
        "trackId": track_id,
        "trackName": f"Song {track_id}",
        "artistName": "Artist",
        "collectionName": "Album",
        "primaryGenreName": "Pop",
        "trackTimeMillis": 200000,
        "previewUrl": PREVIEW_URL,
        "artworkUrl100": "https://is1-ssl.mzstatic.com/image/thumb/a/100x100bb.jpg",
        "trackViewUrl": "https://music.apple.com/us/album/x?i=1",
    } | overrides


class CountingLimiter:
    def __init__(self) -> None:
        self.calls = 0

    def acquire(self) -> float:
        self.calls += 1
        return 0.0


@pytest.fixture
def sleeps() -> list[float]:
    return []


@pytest.fixture
def limiter() -> CountingLimiter:
    return CountingLimiter()


@pytest.fixture
def client(sleeps, limiter):
    c = ItunesClient(
        country="us",
        limiter=limiter,
        retry=RetryPolicy(max_attempts=4, base_delay=0.5, rand=lambda lo, hi: hi),
        max_preview_bytes=1000,
        sleep=sleeps.append,  # record instead of actually sleeping
    )
    yield c
    c.close()


# ------------------------------------------------------------------ search


@respx.mock
def test_search_parses_songs_and_skips_unplayable_results(client):
    route = respx.get(f"{API}/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    song(1),
                    song(2, kind="music-video"),  # not a song
                    song(3, previewUrl=None),  # no preview -> can't analyse
                    {"wrapperType": "collection", "collectionId": 9},  # an album
                ]
            },
        )
    )

    tracks = client.search("  blinding lights  ", limit=5)

    assert [t.itunes_track_id for t in tracks] == [1]
    track = tracks[0]
    assert str(track.artwork_url).endswith("600x600bb.jpg")  # upgraded from 100x100
    assert track.duration_ms == 200000
    params = route.calls.last.request.url.params
    assert params["term"] == "blinding lights"
    assert params["country"] == "US"
    assert params["entity"] == "song" and params["media"] == "music"
    assert params["limit"] == "10"  # over-fetch (MIN_SEARCH_FETCH), then trim to 5


@respx.mock
def test_small_limits_over_fetch_then_trim(client):
    """Apple returns 0 results for limit=1 on some matching queries; we ask for 10."""
    route = respx.get(f"{API}/search").mock(
        return_value=httpx.Response(200, json={"results": [song(1), song(2), song(3)]})
    )
    tracks = client.search("blinding lights the weeknd", limit=1)
    assert route.calls.last.request.url.params["limit"] == "10"
    assert [t.itunes_track_id for t in tracks] == [1]


@respx.mock
def test_blank_search_makes_no_request(client, limiter):
    route = respx.get(f"{API}/search")
    assert client.search("   ") == []
    assert route.call_count == 0 and limiter.calls == 0


@respx.mock
def test_every_api_call_goes_through_the_rate_limiter(client, limiter):
    respx.get(f"{API}/search").mock(return_value=httpx.Response(200, json={"results": []}))
    for _ in range(3):
        client.search("x")
    assert limiter.calls == 3


# ------------------------------------------------------------------ lookup


@respx.mock
def test_lookup_batches_and_dedupes_ids(client):
    route = respx.get(f"{API}/lookup").mock(
        return_value=httpx.Response(200, json={"results": [song(1)]})
    )
    client.lookup([*range(1, 161), 1, 2])  # 160 unique ids -> batches of 150 + 10

    assert route.call_count == 2
    first_ids = route.calls[0].request.url.params["id"].split(",")
    second_ids = route.calls[1].request.url.params["id"].split(",")
    assert len(first_ids) == 150 and len(second_ids) == 10


@respx.mock
def test_lookup_one_returns_none_when_not_found(client):
    respx.get(f"{API}/lookup").mock(return_value=httpx.Response(200, json={"results": []}))
    assert client.lookup_one(123) is None


# -------------------------------------------------------------- RSS charts


@respx.mock
def test_top_song_ids_reads_ids_from_rss_feed(client):
    respx.get(f"{API}/us/rss/topsongs/limit=3/genre=21/json").mock(
        return_value=httpx.Response(
            200,
            json={
                "feed": {
                    "entry": [
                        {"id": {"attributes": {"im:id": "111"}}},
                        {"id": {"attributes": {}}},  # malformed: skipped
                        {"id": {"attributes": {"im:id": "333"}}},
                    ]
                }
            },
        )
    )
    assert client.top_song_ids(21, limit=3) == [111, 333]


@respx.mock
def test_top_song_ids_handles_single_entry_object_and_empty_feed(client):
    respx.get(url__regex=rf"{API}/us/rss/topsongs/.*genre=1/json").mock(
        return_value=httpx.Response(
            200, json={"feed": {"entry": {"id": {"attributes": {"im:id": "7"}}}}}
        )
    )
    respx.get(url__regex=rf"{API}/us/rss/topsongs/.*genre=2/json").mock(
        return_value=httpx.Response(200, json={"feed": {}})
    )
    assert client.top_song_ids(1) == [7]
    assert client.top_song_ids(2) == []


# ----------------------------------------------------------------- retries


@respx.mock
def test_transient_errors_are_retried_with_exponential_backoff(client, sleeps):
    route = respx.get(f"{API}/search").mock(
        side_effect=[
            httpx.Response(503),
            httpx.ConnectTimeout("timed out"),
            httpx.Response(200, json={"results": [song(1)]}),
        ]
    )
    assert len(client.search("x")) == 1
    assert route.call_count == 3
    assert sleeps == [0.5, 1.0]  # base * 2**0, base * 2**1 (jitter pinned to max)


@respx.mock
def test_retry_after_header_is_honoured(client, sleeps):
    respx.get(f"{API}/search").mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "7"}),
            httpx.Response(200, json={"results": []}),
        ]
    )
    client.search("x")
    assert sleeps == [7.0]


@respx.mock
def test_gives_up_after_max_attempts(client, sleeps):
    route = respx.get(f"{API}/search").mock(return_value=httpx.Response(503))
    with pytest.raises(ItunesError, match="after 4 attempts"):
        client.search("x")
    assert route.call_count == 4
    assert len(sleeps) == 3  # no sleep after the final failure


@respx.mock
@pytest.mark.parametrize("status", [400, 404])
def test_permanent_errors_are_not_retried(client, status):
    route = respx.get(f"{API}/search").mock(return_value=httpx.Response(status))
    with pytest.raises(ItunesError, match=f"HTTP {status}") as excinfo:
        client.search("x")
    assert route.call_count == 1
    assert not isinstance(excinfo.value, ItunesUnavailableError)  # the request's fault


@respx.mock
def test_exhausted_retries_mean_itunes_is_unavailable(client, sleeps):
    """Retries only happen for transient conditions, so running out of them says
    "can't reach iTunes right now", not "this request is bad" (DNS outage, Task 7)."""
    respx.get(PREVIEW_URL).mock(side_effect=httpx.ConnectError("getaddrinfo failed"))
    with (
        pytest.raises(ItunesUnavailableError, match="getaddrinfo"),
        client.download_preview(PREVIEW_URL),
    ):
        pass


@respx.mock
def test_invalid_json_raises_itunes_error(client):
    respx.get(f"{API}/search").mock(return_value=httpx.Response(200, text="<html>oops"))
    with pytest.raises(ItunesError, match="invalid JSON"):
        client.search("x")


# --------------------------------------------------------------- downloads


def leftover_temp_files() -> list[Path]:
    return list(Path(tempfile.gettempdir()).glob("musicrec-*.m4a"))


@respx.mock
def test_download_yields_file_then_deletes_it(client):
    respx.get(PREVIEW_URL).mock(return_value=httpx.Response(200, content=b"audio-bytes"))

    with client.download_preview(PREVIEW_URL) as path:
        assert path.read_bytes() == b"audio-bytes"
        kept = path
    assert not kept.exists()


@respx.mock
def test_download_file_is_deleted_even_when_processing_fails(client):
    respx.get(PREVIEW_URL).mock(return_value=httpx.Response(200, content=b"audio"))
    before = set(leftover_temp_files())

    with pytest.raises(RuntimeError), client.download_preview(PREVIEW_URL) as path:
        kept = path
        raise RuntimeError("feature extraction crashed")

    assert not kept.exists()
    assert set(leftover_temp_files()) == before


@pytest.mark.parametrize(
    "url",
    [
        "http://audio-ssl.itunes.apple.com/p.m4a",  # not https
        "https://evil.example.com/p.m4a",  # not Apple
        "https://apple.com.evil.com/p.m4a",  # suffix trick
        "https://169.254.169.254/latest/meta-data",  # cloud metadata (SSRF classic)
        "file:///etc/passwd",
    ],
)
def test_download_refuses_untrusted_urls(client, url):
    with pytest.raises(ItunesError, match="untrusted"), client.download_preview(url):
        pass


@respx.mock
def test_download_rejects_oversized_preview_by_content_length(client):
    respx.get(PREVIEW_URL).mock(
        return_value=httpx.Response(200, content=b"x" * 10, headers={"Content-Length": "5000"})
    )
    before = set(leftover_temp_files())
    with pytest.raises(ItunesError, match="too large"), client.download_preview(PREVIEW_URL):
        pass
    assert set(leftover_temp_files()) == before


@respx.mock
def test_download_aborts_when_stream_exceeds_limit_without_content_length(client):
    def stream_without_length(request):
        return httpx.Response(200, stream=httpx.ByteStream(b"x" * 5000))

    respx.get(PREVIEW_URL).mock(side_effect=stream_without_length)
    with pytest.raises(ItunesError, match="exceeded"), client.download_preview(PREVIEW_URL):
        pass


@respx.mock
def test_download_retries_server_errors(client, sleeps):
    respx.get(PREVIEW_URL).mock(
        side_effect=[httpx.Response(502), httpx.Response(200, content=b"ok")]
    )
    with client.download_preview(PREVIEW_URL) as path:
        assert path.read_bytes() == b"ok"
    assert sleeps == [0.5]


@respx.mock
def test_empty_download_is_an_error(client):
    respx.get(PREVIEW_URL).mock(return_value=httpx.Response(200, content=b""))
    with pytest.raises(ItunesError, match="empty"), client.download_preview(PREVIEW_URL):
        pass


def test_sweep_removes_only_old_preview_files(tmp_path):
    """A hard-killed process can't run `finally`, so its temp previews stay behind
    (found in Task 7: 4 files per killed crawl). The next crawl sweeps them."""
    now = 1_000_000.0
    old = [tmp_path / "musicrec-aaa.m4a", tmp_path / "musicrec-bbb.m4a"]
    fresh = tmp_path / "musicrec-ccc.m4a"  # a download in progress right now
    other = tmp_path / "someone-else.m4a"  # not ours
    for f in [*old, fresh, other]:
        f.write_bytes(b"audio")
    for f in [*old, other]:
        os.utime(f, (now - 7200, now - 7200))  # 2 h old
    os.utime(fresh, (now - 10, now - 10))

    removed = sweep_orphaned_previews(tmp_path, older_than_s=3600, now=lambda: now)

    assert removed == 2
    assert not any(f.exists() for f in old)
    assert fresh.exists() and other.exists()
