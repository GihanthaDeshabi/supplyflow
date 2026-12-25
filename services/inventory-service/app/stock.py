"""Pure stock arithmetic: no database, no HTTP, trivially unit-testable."""

from dataclasses import dataclass

from .schemas import StockState


class InsufficientStock(Exception):
    pass


@dataclass(frozen=True)
class Level:
    available: int
    reserved: int

    def _checked(self, available: int, reserved: int) -> "Level":
        if available < 0 or reserved < 0:
            raise InsufficientStock
        return Level(available, reserved)

    def adjust(self, delta: int) -> "Level":
        return self._checked(self.available + delta, self.reserved)

    def reserve(self, quantity: int) -> "Level":
        """Promise units to an order. They stay on the shelf but can no longer be sold."""
        return self._checked(self.available - quantity, self.reserved + quantity)

    def release(self, quantity: int) -> "Level":
        """The order was cancelled: the units can be sold again."""
        return self._checked(self.available + quantity, self.reserved - quantity)

    def commit(self, quantity: int) -> "Level":
        """The order shipped: the units leave the building."""
        return self._checked(self.available, self.reserved - quantity)


def stock_state(available: int, reorder_level: int) -> StockState:
    if available <= 0:
        return StockState.OUT
    return StockState.LOW if available <= reorder_level else StockState.OK
