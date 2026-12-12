import pytest

from app.audio.windowing import Window, plan_windows


@pytest.mark.parametrize("seconds", [30.0, 29.98, 20.0])
def test_previews_and_short_clips_use_the_whole_clip(seconds):
    assert plan_windows(seconds) == [Window(0.0, seconds)]


def test_full_song_gets_four_evenly_spaced_windows_in_the_middle_80_percent():
    windows = plan_windows(240.0)  # a 4-minute song

    assert len(windows) == 4
    assert windows[0].offset == pytest.approx(24.0)  # skips the first 10% (intro)
    assert windows[-1].offset + 30 == pytest.approx(216.0)  # ends at 90% (before outro)
    gaps = {round(b.offset - a.offset, 3) for a, b in zip(windows, windows[1:], strict=False)}
    assert len(gaps) == 1  # evenly spaced
    assert all(w.duration == 30.0 for w in windows)


def test_medium_track_gets_fewer_windows():
    # 100 s: middle 80% = 10..90 s, so only 2 non-overlapping-ish windows fit
    assert [w.offset for w in plan_windows(100.0)] == [10.0, 60.0]


def test_track_slightly_longer_than_a_window_is_centred():
    assert plan_windows(35.0) == [Window(2.5, 30.0)]


def test_max_windows_is_respected():
    assert len(plan_windows(600.0, max_windows=2)) == 2


def test_empty_or_invalid_duration_gives_no_windows():
    assert plan_windows(0.0) == []
