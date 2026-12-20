"""Task 11: the image bakes in exactly the pinned CLAP revision, safetensors only."""

import importlib.util
from pathlib import Path

from app.core.config import Settings

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "fetch_clap.py"


def load_script():
    spec = importlib.util.spec_from_file_location("fetch_clap", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_fetch_pins_revision_and_skips_pickles(monkeypatch, tmp_path):
    fetch_clap = load_script()
    seen = {}

    def fake_download(**kwargs):
        seen.update(kwargs)
        return str(tmp_path / "snapshot")

    monkeypatch.setattr(fetch_clap, "snapshot_download", fake_download)
    settings = Settings(_env_file=None)

    path = fetch_clap.fetch(settings, tmp_path)

    assert path == tmp_path / "snapshot"
    assert seen["repo_id"] == settings.clap_model_id
    assert seen["revision"] == settings.clap_model_revision
    assert seen["cache_dir"] == tmp_path
    patterns = seen["allow_patterns"]
    assert "*.safetensors" in patterns and "*.json" in patterns
    assert not any(p.endswith(".bin") or p == "*" for p in patterns)
