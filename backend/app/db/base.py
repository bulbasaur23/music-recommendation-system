"""Declarative base shared by all ORM models.

The naming convention gives every constraint and index a predictable name
(e.g. ``uq_tracks_itunes_track_id``), so migrations can reference and drop them
reliably instead of relying on database-generated names.
"""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# Expression indexes are written by hand in migrations. Alembic cannot compare
# their expressions (DB reports text, models hold SQL expressions), so they are
# excluded from autogenerate; tests check them explicitly instead.
HAND_MANAGED_INDEXES = frozenset({"ix_tracks_search_trgm"})


def include_object(obj, name, type_, reflected, compare_to) -> bool:
    """Alembic autogenerate filter (used by migrations/env.py and schema tests)."""
    return not (type_ == "index" and name in HAND_MANAGED_INDEXES)
