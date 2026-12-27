"""Presupuesto de lanzas y tiempo activo de una sola sesión."""

from dataclasses import dataclass
from decimal import Decimal
from time import monotonic


@dataclass(frozen=True)
class SpearBudget:
    total: int
    remaining: int

    @staticmethod
    def stacks(spears: int) -> Decimal:
        return Decimal(spears) / 50_000


def spear_budget(goal: int, hits: int, cost: int, kills: int,
                 partial: tuple[int, int] | None, limit: int, sent: int) -> SpearBudget | None:
    if goal < 0 or hits < 1 or cost < 1 or (not goal and limit < 1):
        return None
    if goal:
        total = goal * hits
        used = kills * hits + (partial[1] if partial and partial[0] == hits else 0)
    else:
        total, used = limit, sent
    return SpearBudget(total * cost, max(0, total - used) * cost)


def clock_text(seconds: float) -> str:
    hours, remainder = divmod(int(seconds), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


class SessionClock:
    """El agente cambia el estado y el panel lee una instantánea inmutable."""

    def __init__(self):
        self._state: tuple[float, float | None] = (0.0, None)

    @property
    def seconds(self) -> float:
        accumulated, start = self._state
        return accumulated if start is None else accumulated + monotonic() - start

    def resume(self) -> None:
        accumulated, start = self._state
        if start is None:
            self._state = accumulated, monotonic()

    def pause(self) -> None:
        self._state = self.seconds, None
