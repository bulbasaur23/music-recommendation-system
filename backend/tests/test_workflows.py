"""Task 11: the workflows' safety properties (read as YAML, never run here)."""

from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"


def load(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def steps(wf: dict, job: str) -> list[dict]:
    return wf["jobs"][job]["steps"]


def test_crawl_does_not_migrate():
    """Only the deploy changes the schema (spec: migrations and rollback)."""
    assert not any("alembic" in s.get("run", "") for s in steps(load("crawl.yml"), "crawl"))


def test_crawl_backfill_input():
    wf = load("crawl.yml")
    on = wf[True] if True in wf else wf["on"]  # PyYAML reads the key `on` as True
    inputs = on["workflow_dispatch"]["inputs"]
    assert inputs["backfill"]["type"] == "boolean"
    assert inputs["limit"].get("required", False) is False
    job = wf["jobs"]["crawl"]
    assert job["timeout-minutes"] == "${{ inputs.backfill && 350 || 60 }}"
    crawl = next(s for s in job["steps"] if s.get("name") == "Crawl")
    assert "CRAWL_LIMIT" in crawl["env"]
    assert "inputs.backfill" in crawl["env"]["CRAWL_LIMIT"]


def test_no_expressions_inside_run_scripts():
    """Inputs reach scripts through env: only (injection hardening)."""
    for name in ("crawl.yml",):
        for job in load(name)["jobs"]:
            for s in steps(load(name), job):
                assert "${{" not in s.get("run", ""), (name, s.get("name"))
