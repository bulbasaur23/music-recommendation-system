"""Task 11: the workflows' safety properties (read as YAML, never run here)."""

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

from tests.test_migrate_script import BASH, SCRIPT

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
    for name in ("crawl.yml", "deploy.yml", "evaluate.yml", "clean.yml"):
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
    assert "github.event.workflow_run.event == 'push'" in job["if"]


def test_deploy_builds_for_azure_on_x86():
    """Task 11 (Azure): Container Apps runs linux/amd64."""
    wf = load("deploy.yml")
    job = wf["jobs"]["deploy"]
    assert job["runs-on"] == "ubuntu-latest"
    build = step_named(wf, "Build and push the image")
    assert build["with"]["platforms"] == "linux/amd64"


def test_deploy_has_least_privilege_and_no_overlap():
    wf = load("deploy.yml")
    # id-token: OIDC login to Azure, no stored Azure password
    assert wf["permissions"] == {"contents": "read", "packages": "write", "id-token": "write"}
    assert wf["concurrency"] == {"group": "deploy", "cancel-in-progress": False}
    assert wf["jobs"]["deploy"]["environment"] == "production"


DEPLOY_ORDER = [
    "Check the image name",
    "Build and push the image",
    "Log in to Azure",
    "Migrate the database",
    "Update the API",
    "Wait for the API to be ready",
    "Build the site",
    "Publish the site",
]


def step_named(wf: dict, name: str) -> dict:
    return next(s for s in steps(wf, "deploy") if s.get("name") == name)


def test_deploy_steps_run_in_order():
    """Migrate with the new image before the API switches; the site goes last, so a failed
    publish leaves the new API (compatible with the old site) in place."""
    names = [s.get("name") for s in steps(load("deploy.yml"), "deploy")]
    assert [n for n in names if n in DEPLOY_ORDER] == DEPLOY_ORDER


def test_only_the_migrate_step_sees_the_database():
    wf = load("deploy.yml")
    job = wf["jobs"]["deploy"]
    assert "MUSICREC_DATABASE_URL" not in job.get("env", {})
    holders = [
        s["name"] for s in steps(wf, "deploy") if "MUSICREC_DATABASE_URL" in s.get("env", {})
    ]
    assert holders == ["Migrate the database"]
    text = (WORKFLOWS / "deploy.yml").read_text(encoding="utf-8")
    assert text.count("secrets.MUSICREC_DATABASE_URL") == 1
    assert "deploy/migrate.sh" in step_named(wf, "Migrate the database")["run"]


def test_azure_steps_wait_until_azure_is_set_up():
    """Merging before the Azure hand-off still builds and pushes the image, green."""
    wf = load("deploy.yml")
    for name in DEPLOY_ORDER[2:]:
        assert "AZURE_CONTAINERAPP" in step_named(wf, name).get("if", ""), name


def test_a_never_ready_api_gets_the_previous_image_back():
    wf = load("deploy.yml")
    update = step_named(wf, "Update the API")["run"]
    assert "PREVIOUS_IMAGE" in update and "az containerapp update" in update
    wait = step_named(wf, "Wait for the API to be ready")["run"]
    assert "/api/ready" in wait
    assert '--image "$PREVIOUS_IMAGE"' in wait


def test_the_site_is_built_against_the_api_address():
    wf = load("deploy.yml")
    build = step_named(wf, "Build the site")
    assert build["env"]["VITE_API_BASE"] == "${{ vars.API_URL }}"
    publish = step_named(wf, "Publish the site")
    assert publish["uses"].startswith("Azure/static-web-apps-deploy@")
    assert publish["with"]["app_location"] == "frontend/dist"
    assert publish["with"]["skip_app_build"] is True


def test_a_cut_off_crawl_still_refreshes_stats_and_map():
    """Final review I4: a backfill stopped by its time limit skips the crawl's own finish."""
    job = load("crawl.yml")["jobs"]["crawl"]
    crawl = next(s for s in job["steps"] if s.get("name") == "Crawl")
    assert crawl["id"] == "crawl"
    assert crawl["timeout-minutes"] == "${{ inputs.backfill && 330 || 55 }}"  # < the job's
    finish = next(s for s in job["steps"] if s.get("name", "").startswith("Finish"))
    assert finish["if"] == "${{ !cancelled() && steps.crawl.outcome == 'failure' }}"
    assert "app.worker stats" in finish["run"] and "app.worker map" in finish["run"]


def test_crawl_pool_is_bounded():
    """Final review I5: the crawl shares Supabase's session pooler with the live app."""
    env = load("crawl.yml")["jobs"]["crawl"]["env"]
    assert env["MUSICREC_DB_POOL_SIZE"] == "5"
    assert env["MUSICREC_DB_MAX_OVERFLOW"] == "1"


def test_files_the_deploy_names_exist():
    root = WORKFLOWS.parents[1]
    for s in steps(load("deploy.yml"), "deploy"):
        with_ = s.get("with", {})
        for key in ("node-version-file", "cache-dependency-path"):
            if key in with_:
                assert (root / with_[key]).is_file(), with_[key]
    assert (root / "deploy" / "migrate.sh").is_file()


def test_a_manual_run_deploys_only_from_main():
    """Final review: "Use workflow from <branch>" must not deploy (and migrate) unmerged code."""
    job = load("deploy.yml")["jobs"]["deploy"]
    assert (
        "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'" in job["if"]
    )


def test_the_tag_is_checked_before_anything_is_checked_out():
    """A raw input must not pick which code (and whose migrate.sh) runs with the DB secret."""
    deploy_steps = steps(load("deploy.yml"), "deploy")
    first = deploy_steps[0]
    assert first.get("name") == "Check the tag"
    assert "[0-9a-f]{40}" in first["run"]
    checkout = next(
        i for i, s in enumerate(deploy_steps) if s.get("uses", "").startswith("actions/checkout@")
    )
    assert checkout > 0
    assert deploy_steps[checkout]["with"]["fetch-depth"] == 0


def test_only_commits_on_main_are_deployed():
    names = [s.get("name") for s in steps(load("deploy.yml"), "deploy")]
    on_main = step_named(load("deploy.yml"), "Check the commit is on main")
    assert "git merge-base --is-ancestor" in on_main["run"] and "origin/main" in on_main["run"]
    assert names.index("Check the commit is on main") < names.index("Migrate the database")


def check_image_name(tmp_path: Path, *, rollback: bool) -> tuple[int, str, str]:
    """Run the real "Check the image name" step on a checkout of a commit older than main,
    whose own migrate.sh refuses today's image name (as before the GitHub rename)."""

    def git(*args: str) -> str:
        who = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false")
        return subprocess.run(
            ["git", *who, *args], cwd=tmp_path, check=True, capture_output=True, text=True
        ).stdout.strip()

    script = tmp_path / "deploy" / "migrate.sh"
    script.parent.mkdir()
    git("init", "-q")
    script.write_text("exit 2\n", encoding="utf-8", newline="\n")
    git("add", ".")
    git("commit", "-qm", "before the rename")
    old = git("rev-parse", "HEAD")
    script.write_bytes(SCRIPT.read_bytes())
    git("commit", "-qam", "after the rename")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    git("checkout", "-q", old)

    github_env = tmp_path / "github_env"
    run = step_named(load("deploy.yml"), "Check the image name")["run"]
    env = os.environ | {
        "TAG": old,
        "ROLLBACK_TAG": old if rollback else "",
        "GITHUB_ENV": github_env.as_posix(),
    }
    result = subprocess.run([BASH, "-ec", run], cwd=tmp_path, env=env, capture_output=True)
    written = github_env.read_text(encoding="utf-8") if github_env.exists() else ""
    return result.returncode, written.strip(), old


@pytest.mark.skipif(BASH is None, reason="needs a POSIX bash")
def test_a_rollback_past_the_github_rename_uses_mains_migrate_script(tmp_path):
    code, written, old = check_image_name(tmp_path, rollback=True)
    assert code == 0
    assert written == f"IMAGE=ghcr.io/alanjopaul/segue:{old}"


@pytest.mark.skipif(BASH is None, reason="needs a POSIX bash")
def test_a_normal_deploy_keeps_its_own_commits_migrate_script(tmp_path):
    code, written, _ = check_image_name(tmp_path, rollback=False)
    assert code == 1  # the stand-in script refuses everything
    assert written == ""


def test_the_deploy_pushes_latest_under_the_same_name():
    tags = step_named(load("deploy.yml"), "Build and push the image")["with"]["tags"].split("\n")
    assert "ghcr.io/alanjopaul/segue:latest" in tags


def test_the_deploy_tells_the_api_its_release_and_waits_for_it():
    """Live (first deploy): Azure leaves latestReadyRevisionName empty for an app at zero
    replicas, so the wait asks the API itself: ready AND release == the commit deployed."""
    wf = load("deploy.yml")
    update = step_named(wf, "Update the API")["run"]
    assert '--set-env-vars "MUSICREC_RELEASE=$TAG"' in update
    wait = step_named(wf, "Wait for the API to be ready")["run"]
    assert "latestReadyRevisionName" not in wait
    assert "/api/ready" in wait and ".release" in wait and '"$TAG"' in wait
    # the rollback names the previous release (the tag after the colon) as well
    assert "MUSICREC_RELEASE=${PREVIOUS_IMAGE##*:}" in wait


def test_installing_ffmpeg_gives_up_on_a_stalled_server_and_tries_again():
    # A stalled Ubuntu mirror held this step for 15+ min in the crawl (2026-12-22) and 46+ min
    # in CI (2026-12-24); it normally takes seconds
    script = (WORKFLOWS.parent / "scripts" / "install-ffmpeg.sh").read_text(encoding="utf-8")
    assert "timeout" in script and "for attempt in 1 2 3" in script
    for name, job in (("crawl.yml", "crawl"), ("ci.yml", "backend")):
        step = next(s for s in steps(load(name), job) if "ffmpeg" in s.get("name", ""))
        assert step["run"] == "bash ../.github/scripts/install-ffmpeg.sh", name
        assert 0 < step["timeout-minutes"] <= 10, name


def test_ci_never_hangs_for_hours():
    """Without a limit a stuck job runs for GitHub's 6 hours and blocks the merge."""
    for name, job in load("ci.yml")["jobs"].items():
        assert 0 < job["timeout-minutes"] <= 25, name


def deployed_trusted_proxies() -> list[str]:
    """The MUSICREC_TRUSTED_PROXIES value the deploy gives the API."""
    update = step_named(load("deploy.yml"), "Update the API")
    return json.loads(update.get("env", {}).get("TRUSTED_PROXIES", "[]"))


def test_the_deploy_sets_the_trusted_proxies():
    update = step_named(load("deploy.yml"), "Update the API")["run"]
    assert '"MUSICREC_TRUSTED_PROXIES=$TRUSTED_PROXIES"' in update
    assert deployed_trusted_proxies()


def test_the_evaluation_is_started_by_hand_from_main_and_changes_nothing():
    wf = load("evaluate.yml")
    on = wf[True] if True in wf else wf["on"]
    assert set(on) == {"workflow_dispatch"}
    assert wf["permissions"] == {"contents": "read"}
    job = wf["jobs"]["evaluate"]
    assert job["if"] == "github.ref == 'refs/heads/main'"
    assert job["timeout-minutes"] <= 30
    runs = [s.get("run", "") for s in job["steps"]]
    assert any("app.worker evaluate" in r for r in runs)
    assert not any(w in r for r in runs for w in ("crawl", "evict", "alembic", "${{"))
    # the database address goes only to the step that needs it
    # testing weights is a tick box, on by default, passed through env
    assert on["workflow_dispatch"]["inputs"]["weights"]["default"] is True
    assert any("--weights" in r for r in runs)
    holders = [s["name"] for s in job["steps"] if "MUSICREC_DATABASE_URL" in s.get("env", {})]
    assert holders == ["Measure"] and "MUSICREC_DATABASE_URL" not in job.get("env", {})


def test_removing_songs_is_started_by_hand_from_main_and_lists_unless_given_a_code():
    wf = load("clean.yml")
    assert set(triggers(wf)) == {"workflow_dispatch"}
    confirm = triggers(wf)["workflow_dispatch"]["inputs"]["confirm"]
    assert confirm["default"] == "" and confirm["required"] is False
    assert wf["permissions"] == {"contents": "read"}
    # never cut a removal off halfway
    assert wf["concurrency"] == {"group": "clean", "cancel-in-progress": False}
    job = wf["jobs"]["clean"]
    assert job["if"] == "github.ref == 'refs/heads/main'"
    step = next(s for s in job["steps"] if "app.worker clean" in s.get("run", ""))
    assert step["env"]["CONFIRM"] == "${{ inputs.confirm }}"
    assert '--confirm="$CONFIRM"' in step["run"] and '-n "$CONFIRM"' in step["run"]
    holders = [s["name"] for s in job["steps"] if "MUSICREC_DATABASE_URL" in s.get("env", {})]
    assert holders == [step["name"]] and "MUSICREC_DATABASE_URL" not in job.get("env", {})


NODE_24 = {  # first major of each action that runs on Node 24 (GitHub is retiring Node 20)
    "actions/checkout": 5,
    "actions/setup-node": 5,
    "actions/cache": 5,
    "actions/upload-artifact": 6,
    "astral-sh/setup-uv": 7,
    "docker/setup-buildx-action": 4,
    "docker/login-action": 4,
    "docker/build-push-action": 7,
    "azure/login": 3,
    "Azure/static-web-apps-deploy": 1,  # a Docker action: no Node of its own
}


def all_uses() -> list[tuple[str, str, dict]]:
    return [
        (path.name, step["uses"], step)
        for path in sorted(WORKFLOWS.glob("*.yml"))
        for job in load(path.name)["jobs"].values()
        for step in job["steps"]
        if "uses" in step
    ]


def test_no_action_runs_on_node_20():
    assert len(all_uses()) > 10
    for name, uses, _ in all_uses():
        action, version = uses.split("@")
        assert int(version.removeprefix("v").split(".")[0]) >= NODE_24[action], (name, uses)


def test_setup_uv_names_an_exact_release_and_keeps_its_cache_small():
    """setup-uv has no `v10` tag, only full versions. Since v9 it caches every wheel unless
    told to prune: torch would crowd the CLAP model and the image layers out of the 10 GB."""
    found = [(name, uses, s) for name, uses, s in all_uses() if "setup-uv" in uses]
    assert len(found) == 4
    for name, uses, step in found:
        assert uses.split("@")[1].count(".") == 2, (name, uses)
        assert step["with"] == {"enable-cache": True, "prune-cache": True}, name
