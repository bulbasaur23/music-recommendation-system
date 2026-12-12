class AudioError(Exception):
    """Base class for audio problems the API can report as a 400."""


class AudioDecodeError(AudioError):
    """ffmpeg could not read the file (corrupt, unsupported, not audio)."""


class AudioTooShortError(AudioError):
    """Too little audio to estimate tempo/key reliably."""
