import numpy as np
import pytest

from app.audio.keys import MAJOR_PROFILE, MINOR_PROFILE, estimate_key


def test_major_profile_itself_is_c_major_with_perfect_clarity():
    key = estimate_key(MAJOR_PROFILE)
    assert key.name == "C major"
    assert key.clarity == pytest.approx(1.0)


def test_rotated_minor_profile_is_found_at_the_right_tonic():
    key = estimate_key(np.roll(MINOR_PROFILE, 9))  # tonic moved from C to A
    assert key.name == "A minor"


def test_flat_chroma_has_no_clear_key():
    key = estimate_key(np.ones(12))
    assert key.clarity == pytest.approx(0.0)  # no correlation with any profile
