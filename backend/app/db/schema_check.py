"""Is the database at the schema this code expects? (Task 11)

Only the deploy migrates production (spec: migrations and rollback). A crawl that starts
while a deploy is half done, or after one failed, must not run against a schema its code
doesn't match: it checks first and skips the run instead.
"""

from pathlib import Path
from typing import Literal

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, inspect

SchemaState = Literal["current", "behind", "ahead", "missing"]
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def schema_state(conn: Connection) -> SchemaState:
    """`current` = at this code's head; `behind` = an older known revision (migrations not
    applied yet); `ahead` = a revision this code doesn't know (a newer deploy, or rolled
    back code); `missing` = never migrated."""
    if not inspect(conn).has_table("alembic_version"):
        return "missing"
    revision = MigrationContext.configure(conn).get_current_revision()
    if revision is None:
        return "missing"
    script = ScriptDirectory.from_config(Config(str(ALEMBIC_INI)))
    if revision == script.get_current_head():
        return "current"
    try:
        script.get_revision(revision)
    except Exception:  # alembic raises a few kinds for an unknown id
        return "ahead"
    return "behind"


if __name__ == "__main__":  # deploy/migrate.sh asks the new image: python -m app.db.schema_check
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import get_settings

    engine = create_engine(get_settings().database_url, poolclass=NullPool)
    try:
        with engine.connect() as conn:
            print(schema_state(conn))
    finally:
        engine.dispose()
