"""Task 11: deploy.sh runs on the server from an SSH key that can do nothing else, with the
tag as its only input. Anything but a full commit id or `latest` must be refused."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "deploy.sh"
SHA = "3b91b3f332820f671793d250f4596068fac22b86"


def find_bash() -> str | None:
    bash = shutil.which("bash")
    # On Windows, System32's bash.exe is WSL, not Git Bash: don't use it.
    if bash is None or (sys.platform == "win32" and "system32" in bash.lower()):
        return None
    return bash


BASH = find_bash()
pytestmark = pytest.mark.skipif(BASH is None, reason="needs a POSIX bash")


def check(tag: str) -> int:
    return subprocess.run(
        [BASH, SCRIPT.as_posix(), "--check-tag", tag], capture_output=True, timeout=30
    ).returncode


@pytest.mark.parametrize("tag", [SHA, "latest"])
def test_accepts_sha_or_latest(tag):
    assert check(tag) == 0


@pytest.mark.parametrize(
    "tag",
    [
        "",
        "main",
        "latest; rm -rf /",
        "$(id)",
        "../x",
        SHA[:-1],  # 39 characters
        SHA.upper(),
        SHA + "0",
        f"{SHA} --rm",
    ],
)
def test_refuses_anything_else(tag):
    assert check(tag) == 2


# ---- Final review: deploy.sh against a fake `docker` (no real containers) ----------------

FAKE_DOCKER = r"""#!/usr/bin/env bash
echo "$*" >> "$FAKE_LOG"
case "$*" in
  *"schema_check"*) echo "$FAKE_STATE" ;;
  *"exec"*"/api/ready"*) [[ -f "$FAKE_DIR/ready" ]]; exit $? ;;
  "image ls"*) printf '%s\n' ghcr.io/bulbasaur23/segue:old1 ghcr.io/bulbasaur23/segue:old2 \
      "ghcr.io/bulbasaur23/segue:$FAKE_PREV" "ghcr.io/bulbasaur23/segue:$FAKE_TAG" ;;
esac
exit 0
"""
NEW = "a" * 40
PREV = "b" * 40


def run_deploy(tmp_path, *, state="current", ready=True):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    docker.write_text(FAKE_DOCKER, encoding="utf-8", newline="\n")
    docker.chmod(0o755)
    (tmp_path / "current_tag").write_text(PREV + "\n", encoding="utf-8")
    if ready:
        (tmp_path / "ready").touch()
    log = tmp_path / "docker.log"
    env = {
        "PATH": f"{bin_dir.as_posix()}:/usr/bin:/bin",
        "SEGUE_DIR": tmp_path.as_posix(),
        "READY_TIMEOUT": "1",
        "READY_POLL": "0.1",
        "FAKE_LOG": log.as_posix(),
        "FAKE_DIR": tmp_path.as_posix(),
        "FAKE_STATE": state,
        "FAKE_TAG": NEW,
        "FAKE_PREV": PREV,
    }
    result = subprocess.run(
        [BASH, SCRIPT.as_posix(), NEW], env=env, capture_output=True, text=True, timeout=60
    )
    calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    return result, calls


def test_migrates_when_schema_behind(tmp_path):
    result, calls = run_deploy(tmp_path, state="behind")
    assert result.returncode == 0, result.stderr
    assert any("alembic upgrade head" in c for c in calls)


def test_rollback_across_a_migration_skips_upgrade(tmp_path):
    """Review I2: the old image doesn't know the newer revision; never run its alembic."""
    result, calls = run_deploy(tmp_path, state="ahead")
    assert result.returncode == 0, result.stderr
    assert not any("alembic" in c for c in calls)
    assert any(" up -d " in f" {c} " for c in calls)


def test_never_ready_puts_previous_back(tmp_path):
    result, calls = run_deploy(tmp_path, ready=False)
    assert result.returncode == 1
    assert (tmp_path / "current_tag").read_text(encoding="utf-8").strip() == PREV
    assert "rolling back" in result.stderr


def test_success_removes_old_images_but_keeps_current_and_previous(tmp_path):
    """Review I3: tagged images pile up (prune -f only removes untagged ones)."""
    result, calls = run_deploy(tmp_path)
    assert result.returncode == 0, result.stderr
    removed = [c for c in calls if c.startswith("rmi ")]
    assert any("old1" in c for c in removed) and any("old2" in c for c in removed)
    assert not any(NEW in c or PREV in c for c in removed)
    assert (tmp_path / "current_tag").read_text(encoding="utf-8").strip() == NEW


def test_compose_gives_the_app_no_fixed_address():
    """Review C1: `compose run` copies the service's fixed IP, which the running app holds."""
    import yaml

    compose = yaml.safe_load((SCRIPT.parent / "compose.yaml").read_text(encoding="utf-8"))
    nets = compose["services"]["app"].get("networks", {})
    settings = nets.values() if isinstance(nets, dict) else []
    assert not any(isinstance(v, dict) and "ipv4_address" in v for v in settings)
