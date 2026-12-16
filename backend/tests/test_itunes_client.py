"""ItunesClient tests. All HTTP is mocked with respx: no real network calls."""

import os
import tempfile
from datetime import date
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
from app.itunes.models import ItunesAlbum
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


# ------------------------------------------------- artists and albums (8b)


def album(collection_id: int = 10, artist_id: int = 886834, **overrides) -> dict:
    """A trimmed copy of a real `entity=album` lookup result."""
    return {
        "wrapperType": "collection",
        "collectionType": "Album",
        "collectionId": collection_id,
        "collectionName": f"Album {collection_id}",
        "artistId": artist_id,
        "artistName": "Ozzy Osbourne",
        "releaseDate": "2022-09-09T07:00:00Z",
        "trackCount": 13,
    } | overrides


ARTIST_ROW = {"wrapperType": "artist", "artistType": "Artist", "artistId": 886834}


@respx.mock
def test_lookup_parses_artist_id_release_date_and_collection(client):
    respx.get(f"{API}/lookup").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    song(1, artistId=886834, collectionId=42, releaseDate="1980-09-12T07:00:00Z")
                ]
            },
        )
    )
    (track,) = client.lookup([1])
    assert track.artist_id == 886834
    assert track.release_date == date(1980, 9, 12)
    assert track.collection_id == 42


@respx.mock
def test_missing_release_date_and_ids_parse_as_none(client):
    respx.get(f"{API}/lookup").mock(
        return_value=httpx.Response(
            200,
            json={"results": [song(1), song(2, releaseDate="not a date"), song(3, releaseDate="")]},
        )
    )
    tracks = client.lookup([1, 2, 3])
    assert [(t.artist_id, t.release_date, t.collection_id) for t in tracks] == [
        (None, None, None)
    ] * 3


def test_album_without_ids_is_not_parsed():
    assert ItunesAlbum.from_api(album()) is not None
    assert ItunesAlbum.from_api(album(collectionId=None)) is None
    assert ItunesAlbum.from_api(album(artistId=None)) is None
    assert ItunesAlbum.from_api(album(releaseDate=None)).release_date is None
    assert ItunesAlbum.from_api(ARTIST_ROW) is None
    assert ItunesAlbum.from_api(song(1)) is None


def artist_row(artist_id: int, name: str = "Ozzy Osbourne") -> dict:
    return {
        "wrapperType": "artist",
        "artistType": "Artist",
        "artistId": artist_id,
        "artistName": name,
    }


@respx.mock
def test_artist_albums_requests_recent_albums_per_artist(client):
    route = respx.get(f"{API}/lookup").mock(
        return_value=httpx.Response(
            200, json={"results": [ARTIST_ROW, album(10), album(11, releaseDate=None), song(1)]}
        )
    )
    by_artist = client.artist_albums([886834, 5], per_artist=5)

    params = route.calls[0].request.url.params
    assert params["id"] == "886834,5"
    assert (params["entity"], params["sort"], params["limit"]) == ("album", "recent", "5")
    albums = by_artist[886834]
    assert [a.collection_id for a in albums] == [10, 11]  # artist and track rows skipped
    assert by_artist.get(5, []) == []
    assert albums[0] == ItunesAlbum(
        collection_id=10,
        name="Album 10",
        artist_id=886834,
        artist="Ozzy Osbourne",
        release_date=date(2022, 9, 9),
        track_count=13,
    )


@respx.mock
def test_album_tracks_batches_collection_ids(client):
    from app.itunes.client import ALBUM_BATCH_SIZE

    route = respx.get(f"{API}/lookup").mock(
        return_value=httpx.Response(200, json={"results": [album(10), song(1, collectionId=10)]})
    )
    tracks = client.album_tracks(range(ALBUM_BATCH_SIZE + 1))

    assert route.call_count == 2
    params = route.calls[0].request.url.params
    assert (params["entity"], params["limit"]) == ("song", "200")
    assert len(params["id"].split(",")) == ALBUM_BATCH_SIZE
    assert [t.itunes_track_id for t in tracks] == [1, 1]  # collection rows skipped


@respx.mock
def test_artist_top_songs_keeps_apples_order(client):
    route = respx.get(f"{API}/lookup").mock(
        return_value=httpx.Response(200, json={"results": [ARTIST_ROW, song(3), song(1), song(2)]})
    )
    by_artist = client.artist_top_songs([886834], per_artist=20)

    params = route.calls[0].request.url.params
    assert (params["entity"], params["limit"]) == ("song", "20")
    assert "sort" not in params  # default order = popularity
    assert [t.itunes_track_id for t in by_artist[886834]] == [3, 1, 2]


@respx.mock
def test_rows_are_grouped_under_the_artist_that_was_asked_for(client):
    """Apple lists each requested artist's row, then its results. A joint song is
    filed under the first-credited artist's id, so the id alone can't say which
    requested artist it came for; the position does."""
    respx.get(f"{API}/lookup").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    song(99),  # before any artist row: no owner, dropped
                    artist_row(1500139475, "Peso Pluma"),
                    song(1, artistId=1482429034, artistName="Eslabon Armado & Peso Pluma"),
                    song(2, artistId=1500139475, artistName="Peso Pluma & Grupo Frontera"),
                    artist_row(886834),
                    song(3, artistId=886834),
                ]
            },
        )
    )
    by_artist = client.artist_top_songs([1500139475, 886834], per_artist=5)

    assert {a: [t.itunes_track_id for t in ts] for a, ts in by_artist.items()} == {
        1500139475: [1, 2],
        886834: [3],
    }
    assert by_artist[1500139475][0].artist_id == 1482429034  # the row's own id is kept


@respx.mock
def test_artist_lookups_batch_ids(client):
    from app.itunes.client import ARTIST_BATCH_SIZE

    route = respx.get(f"{API}/lookup").mock(return_value=httpx.Response(200, json={"results": []}))
    client.artist_top_songs(range(ARTIST_BATCH_SIZE + 1), per_artist=10)
    assert route.call_count == 2


@respx.mock
def test_api_calls_counts_http_requests_not_retries(client):
    respx.get(f"{API}/lookup").mock(
        side_effect=[httpx.Response(503), httpx.Response(200, json={"results": []})]
    )
    assert client.api_calls == 0
    client.lookup([1])
    assert client.api_calls == 1


@respx.mock
def test_invisible_characters_are_stripped_from_names(client):
    """Apple has look-alike profiles such as "\u200eThe \u200eWeeknd \u200e"."""
    respx.get(f"{API}/lookup").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    song(
                        1,
                        trackName="Blinding\u200b Lights\ufeff",
                        artistName="\u200eThe \u200eWeeknd \u200e",
                        collectionName="After\u00a0Hours\u200f",
                        primaryGenreName="R&B/Soul\u2060",
                    )
                ]
            },
        )
    )
    (track,) = client.lookup([1])
    assert (track.title, track.artist, track.album, track.itunes_genre) == (
        "Blinding Lights",
        "The Weeknd",
        "After Hours",
        "R&B/Soul",
    )
    assert ItunesAlbum.from_api(album(collectionName="\u200eAlbum\u200e")).name == "Album"


@respx.mock
def test_top_song_ids_can_read_another_stores_chart(client):
    route = respx.get(f"{API}/gb/rss/topsongs/limit=3/genre=21/json").mock(
        return_value=httpx.Response(200, json={"feed": {"entry": []}})
    )
    assert client.top_song_ids(21, limit=3, country="GB") == []
    assert route.called


# ------------------------------------------------------------------ preview check (Task 9)


@respx.mock
def test_preview_is_live_true_on_200(client, limiter):
    route = respx.head(PREVIEW_URL).mock(return_value=httpx.Response(200))
    assert client.preview_is_live(PREVIEW_URL) is True
    assert route.call_count == 1
    assert limiter.calls == 0  # Apple's audio server, not the rate-limited Search API


@respx.mock
@pytest.mark.parametrize("status", [403, 404, 410])
def test_preview_is_live_false_when_gone(client, status):
    respx.head(PREVIEW_URL).mock(return_value=httpx.Response(status))
    assert client.preview_is_live(PREVIEW_URL) is False


@respx.mock
def test_preview_is_live_falls_back_to_ranged_get_on_405(client):
    respx.head(PREVIEW_URL).mock(return_value=httpx.Response(405))
    get = respx.get(PREVIEW_URL).mock(return_value=httpx.Response(206, content=b"\0"))
    assert client.preview_is_live(PREVIEW_URL) is True
    assert get.calls.last.request.headers["Range"] == "bytes=0-0"


@respx.mock
def test_preview_check_network_error_is_unavailable_without_retries(client, sleeps):
    route = respx.head(PREVIEW_URL).mock(side_effect=httpx.ConnectError("down"))
    with pytest.raises(ItunesUnavailableError):
        client.preview_is_live(PREVIEW_URL)
    assert route.call_count == 1 and sleeps == []


def test_preview_is_live_rejects_non_apple_urls(client):
    with pytest.raises(ItunesError, match="untrusted"):
        client.preview_is_live("https://evil.example.com/p.m4a")


@respx.mock
def test_request_path_client_gives_up_quickly_when_the_budget_is_used():
    """Final review I2: the API's client waits at most a few seconds for a token, then
    reports iTunes as unavailable instead of hanging the request."""
    from app.core.config import Settings
    from app.itunes.rate_limiter import TokenBucket

    route = respx.get(f"{API}/search").mock(return_value=httpx.Response(200, json={"results": []}))
    s = Settings(_env_file=None, itunes_requests_per_minute=20, itunes_burst=1)
    c = ItunesClient.from_settings(s, request_path=True)
    c._limiter = TokenBucket.per_minute(20, burst=1, clock=lambda: 0.0, sleep=lambda x: None)
    try:
        c.search("x")
        with pytest.raises(ItunesUnavailableError):
            c.search("y")
    finally:
        c.close()
    assert route.call_count == 1
    assert c._retry.max_attempts == 2 and c._retry.max_delay <= 2


def test_crawl_client_still_waits_as_long_as_it_takes():
    from app.core.config import Settings

    c = ItunesClient.from_settings(Settings(_env_file=None))
    try:
        assert c._max_wait is None
    finally:
        c.close()
