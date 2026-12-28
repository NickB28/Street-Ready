import pytest
from sendlah_pg.transitions import ALLOWED, IllegalTransition, Status, move

LEGAL = [
    (Status.CREATED, Status.PROCESSING),
    (Status.CREATED, Status.CANCELLED),
    (Status.PROCESSING, Status.COMPLETED),
    (Status.PROCESSING, Status.FAILED),
]

ILLEGAL = [
    (Status.CREATED, Status.COMPLETED),
    (Status.PROCESSING, Status.CANCELLED),
    (Status.COMPLETED, Status.CREATED),
    (Status.FAILED, Status.PROCESSING),
    (Status.CANCELLED, Status.PROCESSING),
    (Status.CREATED, Status.CREATED),
]


@pytest.mark.parametrize(("current", "target"), LEGAL)
def test_legal_moves_return_the_new_status(current: Status, target: Status) -> None:
    assert move(current, target) == target


@pytest.mark.parametrize(("current", "target"), ILLEGAL)
def test_illegal_moves_raise(current: Status, target: Status) -> None:
    with pytest.raises(IllegalTransition):
        move(current, target)


def test_the_error_message_names_the_current_state() -> None:
    with pytest.raises(IllegalTransition, match="COMPLETED"):
        move(Status.COMPLETED, Status.CREATED)


@pytest.mark.parametrize("final", [Status.COMPLETED, Status.FAILED, Status.CANCELLED])
def test_final_states_have_no_exits(final: Status) -> None:
    assert ALLOWED[final] == set()


def test_every_status_is_in_the_table() -> None:
    assert set(ALLOWED) == set(Status)


def test_the_error_message_names_the_target_state_too() -> None:
    with pytest.raises(IllegalTransition, match="COMPLETED to CREATED"):
        move(Status.COMPLETED, Status.CREATED)
