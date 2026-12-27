from enum import StrEnum


class Status(StrEnum):
    CREATED = "CREATED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


ALLOWED = {
    Status.CREATED: {Status.PROCESSING, Status.CANCELLED},
    Status.PROCESSING: {Status.COMPLETED, Status.FAILED},
    Status.COMPLETED: set(),
    Status.FAILED: set(),
    Status.CANCELLED: set(),
}


class IllegalTransition(Exception):
    pass


def move(current: Status, target: Status) -> Status:
    if target not in ALLOWED[current]:
        raise IllegalTransition(f"cannot move from {current} to {target}")
    return target
