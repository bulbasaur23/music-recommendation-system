"""Task 11 (Azure): deploy/migrate.sh migrates production with the NEW image before the API
switches to it. It runs in the deploy workflow with the database URL in its environment, so
the image must be ours (a full commit id) and the URL must never reach a command line."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "migrate.sh"
SHA = "3b91b3f332820f671793d250f4596068fac22b86"
IMAGE = f"ghcr.io/alanjopaul/segue:{SHA}"
DB_URL = "postgresql+psycopg://postgres.secret:hunter2@pooler.example:5432/postgres"


def find_bash() -> str | None:
    bash = shutil.which("bash")
    # On Windows, System32's bash.exe is WSL, not Git Bash: don't use it.
    if bash is None or (sys.platform == "win32" and "system32" in bash.lower()):
        return None
    return bash


BASH = find_bash()
pytestmark = pytest.mark.skipif(BASH is None, reason="needs a POSIX bash")


def check(image: str) -> int:
    return subprocess.run(
        [BASH, SCRIPT.as_posix(), "--check-image", image], capture_output=True, timeout=30
    ).returncode


def test_accepts_our_image_at_a_commit():
    assert check(IMAGE) == 0


@pytest.mark.parametrize(
    "image",
    [
        "",
        "ghcr.io/alanjopaul/segue:latest",  # a deploy names the exact commit
        f"docker.io/someone/segue:{SHA}",
        f"ghcr.io/bulbasaur23/segue:{SHA}",  # the account's old name: anyone could take it
        f"ghcr.io/alanjopaul/other:{SHA}",
        f"{IMAGE}; rm -rf /",
        f"{IMAGE} --rm",
        IMAGE[:-1],  # 39 characters
        IMAGE.upper(),
        IMAGE + "0",
    ],
)
def test_refuses_anything_else(image):
    assert check(image) == 2


# ---- against a fake `docker` (no real containers) ----------------------------------------

FAKE_DOCKER = r"""#!/usr/bin/env bash
echo "$*" >> "$FAKE_LOG"
case "$*" in
  *"schema_check"*) echo '{"event": "log line before the answer"}'; echo "$FAKE_STATE" ;;
esac
exit 0
"""


def run_migrate(tmp_path, *, state="current", url=DB_URL):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    docker.write_text(FAKE_DOCKER, encoding="utf-8", newline="\n")
    docker.chmod(0o755)
    log = tmp_path / "docker.log"
    env = {
        "PATH": f"{bin_dir.as_posix()}:/usr/bin:/bin",
        "FAKE_LOG": log.as_posix(),
        "FAKE_STATE": state,
    }
    if url is not None:
        env["MUSICREC_DATABASE_URL"] = url
    result = subprocess.run(
        [BASH, SCRIPT.as_posix(), IMAGE], env=env, capture_output=True, text=True, timeout=60
    )
    calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    return result, calls


def upgrades(calls: list[str]) -> list[str]:
    return [c for c in calls if "alembic upgrade head" in c]


@pytest.mark.parametrize("state", ["behind", "missing"])
def test_behind_or_missing_schema_is_upgraded_once_with_the_new_image(tmp_path, state):
    result, calls = run_migrate(tmp_path, state=state)
    assert result.returncode == 0, result.stderr
    assert len(upgrades(calls)) == 1
    assert IMAGE in upgrades(calls)[0]


def test_current_schema_is_left_alone(tmp_path):
    result, calls = run_migrate(tmp_path, state="current")
    assert result.returncode == 0, result.stderr
    assert upgrades(calls) == []


def test_ahead_means_a_rollback_and_never_migrates(tmp_path):
    """Rollback puts an older image back; it doesn't know the newer revision."""
    result, calls = run_migrate(tmp_path, state="ahead")
    assert result.returncode == 0, result.stderr
    assert not any("alembic" in c for c in calls)
    assert "rollback" in result.stdout


def test_an_unexpected_answer_fails(tmp_path):
    result, calls = run_migrate(tmp_path, state="")
    assert result.returncode == 1
    assert upgrades(calls) == []


def test_without_a_database_url_nothing_runs(tmp_path):
    result, calls = run_migrate(tmp_path, url=None)
    assert result.returncode == 2
    assert calls == []


def test_the_url_is_passed_by_name_never_by_value(tmp_path):
    result, calls = run_migrate(tmp_path, state="behind")
    assert result.returncode == 0, result.stderr
    assert calls and all("-e MUSICREC_DATABASE_URL " in c for c in calls)
    assert not any("hunter2" in c or "postgresql" in c for c in calls)
    assert "hunter2" not in result.stdout + result.stderr
