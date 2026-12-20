import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_env_vars_override_defaults(monkeypatch):
    monkeypatch.setenv("MUSICREC_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("MUSICREC_UPLOAD_MAX_MB", "10")
    monkeypatch.setenv("MUSICREC_CORS_ORIGINS", '["https://example.com"]')

    s = Settings(_env_file=None)

    assert s.log_level == "DEBUG"
    assert s.upload_max_mb == 10  # parsed from string to int
    assert s.cors_origins == ["https://example.com"]


@pytest.mark.parametrize(
    ("var", "value"),
    [
        ("MUSICREC_UPLOAD_MAX_MB", "abc"),  # not an int
        ("MUSICREC_UPLOAD_MAX_MB", "0"),  # must be > 0
        ("MUSICREC_ITUNES_COUNTRY", "USA"),  # must be a 2-letter code
        ("MUSICREC_ENVIRONMENT", "staging"),  # not an allowed value
    ],
)
def test_invalid_config_fails_fast(monkeypatch, var, value):
    monkeypatch.setenv(var, value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


@pytest.mark.parametrize("revision", ["main", "a0b4534", "refs/pr/1"])
def test_clap_revision_must_be_a_full_commit_hash(monkeypatch, revision):
    """A branch name would let the (pickle-based) weights change under us."""
    monkeypatch.setenv("MUSICREC_CLAP_MODEL_REVISION", revision)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_retention_defaults():
    s = Settings(_env_file=None)
    assert s.catalog_cap == 80_000
    assert s.evict_start_fraction == 0.95
    assert s.evict_target_fraction == 0.90
    assert s.famous_top_songs == 50
    assert s.other_top_songs == 20
    assert s.plan_max_requests == 60
    assert s.db_size_budget_mb == 500
    assert s.chart_share == 0.25


@pytest.mark.parametrize("share", ["-0.1", "1.5"])
def test_chart_share_is_a_fraction(monkeypatch, share):
    monkeypatch.setenv("MUSICREC_CHART_SHARE", share)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_evict_target_must_be_below_start(monkeypatch):
    monkeypatch.setenv("MUSICREC_EVICT_START_FRACTION", "0.9")
    monkeypatch.setenv("MUSICREC_EVICT_TARGET_FRACTION", "0.95")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_charts_are_read_from_english_speaking_stores_by_default():
    assert Settings(_env_file=None).chart_countries == ["US", "GB", "CA", "AU", "IE", "NZ"]


def test_plan_settings_defaults_match_settings():
    # PlanSettings is also built without Settings (tests, scripts); both must agree.
    from app.worker.planner import PlanSettings

    s = Settings(_env_file=None)
    assert PlanSettings().other_top_songs == s.other_top_songs == 20
    assert PlanSettings().famous_top_songs == s.famous_top_songs == 50


def test_api_settings_defaults():
    """Task 9 design: the limits a small shared CPU needs."""
    s = Settings(_env_file=None)
    assert s.search_min_catalog_matches == 5
    assert s.analysis_max_waiting == 3
    assert s.visitor_analyses_per_minute == 5
    assert s.analysis_cache_ttl_minutes == 60
    assert s.analysis_cache_max == 500
    assert s.upload_max_mb == 25
    assert s.index_check_minutes == 10


@pytest.mark.parametrize(
    "field",
    [
        {"upload_max_mb": 0},
        {"analysis_max_waiting": -1},
        {"visitor_analyses_per_minute": 0},
        {"analysis_cache_max": 0},
        {"index_check_minutes": 0},
    ],
)
def test_api_settings_reject_nonsense(field):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **field)


def test_old_upload_setting_name_is_gone():
    """`max_upload_mb` was a dead duplicate of `upload_max_mb` (Task 9 review)."""
    assert "max_upload_mb" not in Settings.model_fields


def test_map_sample_size_default_and_bounds(monkeypatch):
    assert Settings(_env_file=None).map_sample_size == 3000
    monkeypatch.setenv("MUSICREC_MAP_SAMPLE_SIZE", "50")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_production_settings_defaults(monkeypatch):
    """Task 11: no site, no trusted proxy, today's pool sizes unless the server sets them."""
    s = Settings(_env_file=None)
    assert s.frontend_dist is None
    assert s.trusted_proxies == []
    assert (s.db_pool_size, s.db_max_overflow) == (5, 5)

    monkeypatch.setenv("MUSICREC_TRUSTED_PROXIES", '["172.30.0.10"]')
    monkeypatch.setenv("MUSICREC_DB_POOL_SIZE", "4")
    s = Settings(_env_file=None)
    assert s.trusted_proxies == ["172.30.0.10"]
    assert s.db_pool_size == 4
