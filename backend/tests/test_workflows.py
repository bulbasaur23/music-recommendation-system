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
    for name in ("crawl.yml", "deploy.yml"):
        for job in load(name)["jobs"]:
            for s in steps(load(name), job):
                assert "${{" not in s.get("run", ""), (name, s.get("name"))


def triggers(wf: dict) -> dict:
    return wf[True] if True in wf else wf["on"]


def test_deploy_runs_only_after_green_ci_on_main():
    wf = load("deploy.yml")
    run = triggers(wf)["workflow_run"]
    assert run["workflows"] == ["CI"]
    assert run["types"] == ["completed"]
    assert run["branches"] == ["main"]
    assert "tag" in triggers(wf)["workflow_dispatch"]["inputs"]
    job = wf["jobs"]["deploy"]
    assert "github.event.workflow_run.conclusion == 'success'" in job["if"]
    assert job["runs-on"] == "ubuntu-24.04-arm"


def test_deploy_has_least_privilege_and_no_overlap():
    wf = load("deploy.yml")
    assert wf["permissions"] == {"contents": "read", "packages": "write"}
    assert wf["concurrency"] == {"group": "deploy", "cancel-in-progress": False}


def test_deploy_never_sees_the_database():
    text = (WORKFLOWS / "deploy.yml").read_text(encoding="utf-8")
    assert "MUSICREC_DATABASE_URL" not in text
