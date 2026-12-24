"""Clean-up (Task 12): remove stored songs the originals filter would reject today.

The filter only looks at new songs, so what got in before a rule existed stays until this
runs. Deleting can't be undone and the filter can be wrong ("Itsumo Nando Demo" is Japanese,
not a demo), so a person reads the list first: a run without a code only lists the songs and
gives a code; a run with that code deletes exactly the songs it was made from. If the list has
changed since, the code no longer fits and nothing is deleted.

Eviction's protections (charts, new releases, famous artists' top 10) don't apply: they decide
which originals to keep when space runs out, and these aren't originals.
"""

import hashlib
import logging
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Track
from app.worker.evict import DELETE_BATCH, delete_tracks
from app.worker.originals import title_rejection

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RuleBreaker:
    id: int
    itunes_track_id: int
    title: str
    artist: str
    reason: str  # title_rejection's: "marker", "spoken", "script"

    @property
    def label(self) -> str:
        return f"{self.reason}: {self.title} | {self.artist}"


@dataclass
class CleanReport:
    found: list[RuleBreaker] = field(default_factory=list)
    code: str | None = None  # what confirms this list; None when it's empty
    removed: int = 0
    refused: bool = False  # a code was given, but not this list's


def find_rule_breakers(session: Session) -> list[RuleBreaker]:
    """Stored songs whose names the filter rejects today, by artist."""
    rows = session.execute(
        select(Track.id, Track.itunes_track_id, Track.title, Track.artist).order_by(
            Track.artist, Track.id
        )
    )
    return [
        RuleBreaker(*row, reason=reason)
        for row in rows
        if (reason := title_rejection(row.title, row.artist))
    ]


def confirm_code(found: list[RuleBreaker]) -> str:
    """ "63-0a1b2c3d": how many songs, and a fingerprint of which ones."""
    listed = "\n".join(sorted(f"{f.itunes_track_id} {f.label}" for f in found))
    return f"{len(found)}-{hashlib.sha256(listed.encode()).hexdigest()[:8]}"


def clean(sessions: sessionmaker[Session], *, now: datetime, confirm: str | None) -> CleanReport:
    """List the rule breakers; delete them only if `confirm` is this very list's code."""
    with sessions() as session:
        found = find_rule_breakers(session)
    report = CleanReport(found=found, code=confirm_code(found) if found else None)
    if confirm is None:
        return report
    if report.code is None or confirm.strip() != report.code:
        report.refused = True
        logger.warning("clean_refused", extra={"found": len(found)})
        return report
    for start in range(0, len(found), DELETE_BATCH):
        delete_tracks(sessions, found[start : start + DELETE_BATCH], now)
    report.removed = len(found)
    logger.info("clean", extra={"removed": report.removed})
    return report
