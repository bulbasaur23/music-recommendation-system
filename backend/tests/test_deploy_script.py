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
