"""Final review I3: a code-only change must not re-download CLAP or re-ship the venv."""

import re
from pathlib import Path

DOCKERFILE = Path(__file__).resolve().parents[2] / "Dockerfile"


def stages() -> dict[str, list[str]]:
    """Instructions per stage name (continuation lines joined)."""
    text = DOCKERFILE.read_text(encoding="utf-8").replace("\\\n", " ")
    out: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"FROM\s+\S+\s+AS\s+(\w+)", line, re.IGNORECASE)
        if m:
            current = m.group(1)
            out[current] = [line]
        elif current:
            out[current].append(line)
    return out


def test_model_fetch_does_not_depend_on_the_whole_backend():
    fetching = [
        s
        for s, lines in stages().items()
        if any("fetch_clap.py" in i and i.startswith("RUN") for i in lines)
    ]
    assert len(fetching) == 1
    for i in stages()[fetching[0]]:
        assert not re.match(r"COPY\s+backend/\s", i), i


def test_runtime_copies_venv_apart_from_the_code():
    runtime = stages()["runtime"]
    copies = [i for i in runtime if i.startswith("COPY")]
    venv = next(n for n, i in enumerate(copies) if "/app/backend/.venv" in i)
    code = next(n for n, i in enumerate(copies) if re.search(r"COPY\s+(--\S+\s+)*backend/\s", i))
    assert venv < code  # code last: a code change re-ships only the code layer


def test_the_image_is_the_api_only():
    """Task 11 (Azure): the site is published to Static Web Apps on its own. If the API also
    served a copy, /robots.txt would fall through to it (not `Disallow: /`) and crawlers
    would keep waking the sleeping API."""
    assert "site" not in stages()
    text = DOCKERFILE.read_text(encoding="utf-8")
    assert "MUSICREC_FRONTEND_DIST" not in text
    assert "frontend/dist" not in text
