"""Expose the unchanged HTTP operations without computing in PUT."""

import time

from practice3.events import emit
from practice3.schema import WINDOW_SECONDS


class Model:
    """Keep HTTP orchestration separate from queue execution."""

    def __init__(self, storage):
        """Use a connection owned by the web process."""
        self.storage = storage

    def save_member(self, uid, values):
        """Save a participant, never a computation."""
        return self.storage.save("member", uid, values)

    def collect_member(self, filters=None):
        """Select participants by exact field values."""
        return self.storage.collect("member", filters or {})

    def read_member(self, uid):
        """Read one participant."""
        return self.storage.read("member", uid)

    def save_task(self, uid, values):
        """Persist only; a separate process discovers tasks later."""
        task = self.storage.save("task", uid, values)
        emit("task_saved", uid, completed=task["completed"])
        return task

    def collect_task(self, member, filters=None):
        """Select tasks belonging to one participant."""
        return self.storage.collect("task", dict(filters or {}, member=member))

    def read_task(self, uid):
        """Read current durable task state."""
        return self.storage.read("task", uid)

    def collect_response(self, task, filters=None):
        """Return no answers until computation has actually finished."""
        return self.storage.collect("response", dict(filters or {}, task=task))

    def read_response(self, uid):
        """Read one completed computation result."""
        return self.storage.read("response", uid)

    def collect_report(self):
        """Project distinct joined tuples in the strict time window."""
        rows = self.storage.connection.execute(
            "SELECT DISTINCT m.ip, r.duration, t.tags FROM response r "
            "JOIN task t ON t.uid=r.task "
            "JOIN member m ON m.uid=t.member "
            "WHERE r.datetime > ? ORDER BY m.ip,r.duration,t.tags",
            (time.time() - WINDOW_SECONDS,),
        )
        return [list(row) for row in rows]
