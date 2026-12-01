"""SQLite adapter with separate connections for each process."""

import sqlite3
import time
from pathlib import Path

from practice3.schema import (
    SCHEMAS,
    ConflictError,
    MissingError,
    defaults,
    uid_value,
    validate,
)

DDL = """
CREATE TABLE IF NOT EXISTS member (
 uid INTEGER PRIMARY KEY, datetime INTEGER NOT NULL,
 ip TEXT NOT NULL, locale TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS task (
 uid INTEGER PRIMARY KEY, datetime INTEGER NOT NULL,
 input TEXT NOT NULL, member INTEGER NOT NULL REFERENCES member(uid),
 tags TEXT NOT NULL, completed INTEGER NOT NULL CHECK(completed IN (0,1)),
 launched INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS response (
 uid INTEGER PRIMARY KEY, datetime INTEGER NOT NULL,
 response TEXT NOT NULL, status TEXT NOT NULL, failure TEXT NOT NULL,
 task INTEGER NOT NULL REFERENCES task(uid), duration INTEGER NOT NULL
);
"""


class Storage:
    """Use transactions without sharing SQLite connections."""

    def __init__(self, path):
        """Enable WAL, foreign keys and bounded lock waiting."""
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, timeout=30)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA busy_timeout=30000")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.executescript(DDL)

    def __enter__(self):
        """Return the connection-owning adapter."""
        return self

    def __exit__(self, *_error):
        """Close this process-local connection."""
        self.connection.close()

    def save(self, entity, uid, values):
        """Insert a new record; saving never runs computation."""
        row = defaults(entity, uid, values)
        if self.collect(entity, {"uid": uid}):
            raise ConflictError(f"Duplicate {entity} {uid}")
        if entity == "task":
            self.read("member", row["member"])
        columns = ",".join(SCHEMAS[entity])
        markers = ",".join("?" for _ in SCHEMAS[entity])
        with self.connection:
            self.connection.execute(
                f"INSERT INTO {entity} ({columns}) VALUES ({markers})",
                tuple(row[name] for name in SCHEMAS[entity]),
            )
        return row

    def collect(self, entity, filters):
        """Select records by exact field equality in uid order."""
        validate(entity, filters, partial=True)
        clauses = [f"{name} = ?" for name in filters]
        where = " AND ".join(clauses) if clauses else "1"
        rows = self.connection.execute(
            f"SELECT * FROM {entity} WHERE {where} ORDER BY uid",
            tuple(filters.values()),
        )
        return [dict(row) for row in rows]

    def claim(self, uid):
        """Commit launch time before any external computation."""
        with self.connection:
            self.connection.execute(
                "UPDATE task SET launched=? WHERE uid=? AND completed=0",
                (int(time.time()), uid),
            )
        return self.read("task", uid)

    def finish(self, uid, result):
        """Atomically insert the response and mark the task complete."""
        with self.connection:
            cursor = self.connection.execute(
                "INSERT INTO response "
                "(datetime,response,status,failure,task,duration) "
                "VALUES (?,?,?,?,?,?)",
                (
                    int(time.time()),
                    result["response"],
                    result["status"],
                    result["failure"],
                    uid,
                    result["duration"],
                ),
            )
            self.connection.execute(
                "UPDATE task SET completed=1 WHERE uid=?", (uid,)
            )
        return self.read("response", cursor.lastrowid)

    def read(self, entity, uid):
        """Read an existing record by primary key."""
        uid_value(uid)
        rows = self.collect(entity, {"uid": uid})
        if not rows:
            raise MissingError(f"Missing {entity} {uid}")
        return rows[0]

    def pending(self):
        """Read the durable queue in deterministic submission order."""
        rows = self.connection.execute(
            "SELECT * FROM task WHERE completed=0 ORDER BY datetime,uid"
        )
        return [dict(row) for row in rows]
