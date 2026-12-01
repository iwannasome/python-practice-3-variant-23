"""Relational record types and domain constants."""

import time

SCHEMAS = {
    "member": {"uid": int, "datetime": int, "ip": str, "locale": str},
    "task": {
        "uid": int,
        "datetime": int,
        "input": str,
        "member": int,
        "tags": str,
        "completed": int,
        "launched": int,
    },
    "response": {
        "uid": int,
        "datetime": int,
        "response": str,
        "status": str,
        "failure": str,
        "task": int,
        "duration": int,
    },
}
ZERO = 0
ONE = 1
WINDOW_SECONDS = 540


class MissingError(ValueError):
    """The referenced record does not exist."""


class ConflictError(ValueError):
    """A primary key is already in use."""


def uid_value(uid):
    """Reject non-positive or non-integer primary keys."""
    if type(uid) is not int or uid < ONE:
        raise ValueError("uid must be a positive integer")
    return uid


def validate(entity, values, partial=False):
    """Reject unknown fields, wrong types and invalid keys."""
    fields = SCHEMAS[entity]
    if not isinstance(values, dict) or not values.keys() <= fields.keys():
        raise ValueError("Unknown fields")
    if not partial and values.keys() != fields.keys():
        raise ValueError("Missing required fields")
    for name, value in values.items():
        if type(value) is not fields[name]:
            raise ValueError(f"Invalid type for {name}")
        if name in {"uid", "member", "task"}:
            uid_value(value)


def defaults(entity, uid, values):
    """Create validated records without accepting forged queue state."""
    uid_value(uid)
    row = {"uid": uid, "datetime": int(time.time())}
    if entity == "member":
        row.update(ip="", locale="ru")
    else:
        row.update(tags="", completed=ZERO, launched=ZERO)
    row.update(values)
    validate(entity, row)
    if row["uid"] != uid:
        raise ValueError("Path uid differs from record uid")
    if entity == "task" and (row["completed"] or row["launched"]):
        raise ValueError("New tasks must be unlaunched and incomplete")
    return row
