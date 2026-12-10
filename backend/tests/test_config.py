import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_env_vars_override_defaults(monkeypatch):
    monkeypatch.setenv("MUSICREC_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("MUSICREC_MAX_UPLOAD_MB", "10")
    monkeypatch.setenv("MUSICREC_CORS_ORIGINS", '["https://example.com"]')

    s = Settings(_env_file=None)

    assert s.log_level == "DEBUG"
    assert s.max_upload_mb == 10  # parsed from string to int
    assert s.cors_origins == ["https://example.com"]


@pytest.mark.parametrize(
    ("var", "value"),
    [
        ("MUSICREC_MAX_UPLOAD_MB", "abc"),  # not an int
        ("MUSICREC_MAX_UPLOAD_MB", "0"),  # must be > 0
        ("MUSICREC_ITUNES_COUNTRY", "USA"),  # must be a 2-letter code
        ("MUSICREC_ENVIRONMENT", "staging"),  # not an allowed value
    ],
)
def test_invalid_config_fails_fast(monkeypatch, var, value):
    monkeypatch.setenv(var, value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
