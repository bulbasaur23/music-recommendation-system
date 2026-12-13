---
tags: [concept, track/database]
track: database
task: 2
status: written
---
# SQLAlchemy ORM

> Track 5: Databases · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 2 (`backend/app/db/`)
> 📒 Learned in: [[Task 02 - Database schema]]

## What an ORM does
An **object-relational mapper** maps **tables ↔ classes** and **rows ↔ objects**:
```python
class Track(Base):
    __tablename__ = "tracks"
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    album: Mapped[str | None] = mapped_column(Text)   # `| None` → nullable column
```
In SQLAlchemy 2.0, `Mapped[...]` type hints define nullability (`str` = NOT NULL, `str | None` = NULL allowed), and your editor knows `track.id` is an `int`.

## The four core objects
```
Engine ──owns──► connection pool ──lends──► Connection ◄──uses── Session (unit of work)
```
| Object | What it is | Lifetime in our app |
|---|---|---|
| **Engine** | config + a **connection pool** | one per process, created in `lifespan` |
| **Connection pool** | a few open DB connections, reused | `pool_size=5, max_overflow=5, pool_pre_ping=True` |
| **Session** | a **unit of work**: tracks changes, flushes them in one transaction | one per request (`get_db` dependency) |
| **sessionmaker** | a factory that makes Sessions | one per engine |

### Why a pool?
Opening a Postgres connection means a TCP handshake, TLS, authentication and starting a server process, roughly 20–50 ms, more to Supabase. The pool keeps connections open and lends them out, so each request skips that cost.
`pool_pre_ping=True` runs a tiny check before reusing a connection, because hosted databases silently close idle connections.

## Transactions and ACID
A Session collects changes, then `commit()` sends them as **one transaction**:
- **A**tomic: all or nothing (if inserting the features fails, the track insert is undone too).
- **C**onsistent: constraints hold before and after.
- **I**solated: other sessions don't see half-finished work.
- **D**urable: once committed, it survives a crash.

`session_scope()` in `session.py` encodes the pattern: **commit on success, rollback on exception, always close**.

## The identity map: a lesson from Task 2's tests
A Session keeps **one Python object per database row** (keyed by primary key). Query the same row twice and you get the **same object**:
```python
track = Track(...); session.add(track); session.commit()
loaded = session.scalars(select(Track)).one()
loaded is track   # True! SQL ran, but the session returned its cached object
```
Our first round-trip test "passed" for the wrong reason: it compared the list we *put in* with itself. `session.expire_all()` forces a real reload from Postgres. **Lesson: when testing persistence, make sure you're reading from the database, not from memory.**

## Flush vs commit
- **flush**: sends pending SQL to the DB *inside* the open transaction (so you get generated IDs), still reversible.
- **commit**: flush + make it permanent.

## When *not* to use the ORM
ORMs are great for ordinary row reads and writes. For performance-critical bulk work, use SQL expressions directly:
- upserts: `insert(Track).on_conflict_do_nothing(...)` (Task 6)
- loading every vector into numpy at once (Task 8)
A good engineer knows what SQL their ORM produces (`echo=True` on the engine prints it).

## Sync vs async: our choice
We use **sync** SQLAlchemy + psycopg 3. ML endpoints are plain `def` (they run in a thread pool, see [[FastAPI Internals]]), so blocking DB calls there are fine. Async SQLAlchemy would add complexity (`await` everywhere, greenlets, and lazy loading doesn't work) for no gain here.

## Testing pattern: transaction-per-test
```python
connection = engine.connect(); outer = connection.begin()
session = Session(bind=connection, join_transaction_mode="create_savepoint")
... test runs, may even call session.commit() ...
outer.rollback()   # everything the test did disappears
```
`commit()` inside the test only releases a **SAVEPOINT** (a nested transaction). The outer transaction still rolls everything back. Tests are isolated and fast, and leave nothing behind.

## Exercise
Set `echo=True` in `make_engine`, run `test_track_and_features_round_trip`, and read the SQL. How many statements does one `commit()` send? Where does `RETURNING id` appear, and why?

## Connects to
- [[Relational Modelling]]
- [[Alembic Migrations]]
- [[FastAPI Internals]]
- [[Testing with Mocks]]
- [[HTTP and REST]]
- [[Transaction Design]]
