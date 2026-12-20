"""Task 11: only the deploy migrates; the worker refuses a schema its code doesn't match."""

import json

import pytest
from sqlalchemy import text

import app.worker.__main__ as cli
from app.db.schema_check import schema_state


def test_current_at_head(db):
    assert schema_state(db.connection()) == "current"


def test_behind_after_older_revision(db):
    db.execute(text("UPDATE alembic_version SET version_num = '0006'"))
    assert schema_state(db.connection()) == "behind"


def test_ahead_when_revision_unknown(db):
    db.execute(text("UPDATE alembic_version SET version_num = 'ffffffffffff'"))
    assert schema_state(db.connection()) == "ahead"


def test_missing_without_version_table(db):
    db.execute(text("ALTER TABLE alembic_version RENAME TO alembic_version_hidden"))
    assert schema_state(db.connection()) == "missing"


@pytest.mark.parametrize(
    "argv", [["crawl", "--limit", "5"], ["evict"], ["map"], ["stats"]], ids=lambda a: a[0]
)
def test_worker_refuses_mismatched_schema(monkeypatch, capsys, argv):
    def boom(*args, **kwargs):
        raise AssertionError("must not run on a mismatched schema")

    monkeypatch.setattr(cli, "check_schema", lambda settings: "behind")
    for name in ("crawl", "evict_now", "map_now", "recompute_stats"):
        monkeypatch.setattr(cli, name, boom)

    assert cli.main(argv) == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out == {"skipped": "schema behind"}
