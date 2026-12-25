import pytest

from app.stock import InsufficientStock, Level, stock_state


def test_reserve_moves_units_without_changing_what_is_on_the_shelf():
    after = Level(10, 2).reserve(4)
    assert after == Level(6, 6)
    assert after.available + after.reserved == 12


def test_release_undoes_reserve_and_commit_removes_units():
    assert Level(6, 6).release(4) == Level(10, 2)
    assert Level(6, 6).commit(4) == Level(6, 2)


@pytest.mark.parametrize(
    "action",
    [
        lambda: Level(3, 0).reserve(4),
        lambda: Level(3, 0).adjust(-4),
        lambda: Level(3, 1).commit(2),
        lambda: Level(3, 1).release(2),
    ],
)
def test_no_operation_can_go_below_zero(action):
    with pytest.raises(InsufficientStock):
        action()


@pytest.mark.parametrize(("available", "expected"), [(0, "out"), (5, "low"), (6, "ok")])
def test_stock_state(available, expected):
    assert stock_state(available, reorder_level=5) == expected
