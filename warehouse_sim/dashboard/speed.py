"""How well this computer keeps up: the window's own loop at its real speed, with no window."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from warehouse_sim.dashboard import window
from warehouse_sim.dashboard.dashboard import Dashboard
from warehouse_sim.engine.warehouse import Warehouse
from warehouse_sim.settings import Settings

_WARM_UP = 20.0  # simulated seconds for robots to come in and packages to spread


@dataclass(frozen=True)
class Speed:
    """What the loop managed, against what it aims for."""

    ticks: float  # a second
    ticks_wanted: float
    pictures: float  # a second
    pictures_wanted: float
    longest_gap: float  # seconds between two pictures

    def __str__(self) -> str:
        return (
            f"simulation   {self.ticks:.1f} of {self.ticks_wanted:g} ticks a second\n"
            f"pictures     {self.pictures:.1f} a second, of at most {self.pictures_wanted:g}\n"
            f"longest gap  {self.longest_gap * 1000:.0f} ms between two pictures"
        )


class _Unseen:
    """Stands in for the screen: it notes when pictures come, and closes after a while."""

    def __init__(self, seconds: float, timer: Callable[[], float]):
        self._timer, self._closes_at = timer, timer() + seconds
        self.shown_at: list[float] = []

    @property
    def is_open(self) -> bool:
        return self._timer() < self._closes_at

    def show(self, picture: np.ndarray) -> None:
        self.shown_at.append(self._timer())

    def key(self) -> int | None:
        return None


def measure(
    settings: Settings,
    seconds: float,
    timer: Callable[[], float] = time.perf_counter,
    sleep: Callable[[float], None] = time.sleep,
) -> Speed:
    """Run the window's loop for so many real seconds, and see how much it gets done."""
    dashboard = Dashboard(Warehouse(settings))
    clock = dashboard.warehouse.clock
    for _ in range(clock.ticks_in(_WARM_UP)):
        dashboard.tick()
    ticks_then, began, screen = clock.ticks, timer(), _Unseen(seconds, timer)
    window.run(dashboard, screen, timer, sleep)
    took = timer() - began
    return Speed(
        ticks=(clock.ticks - ticks_then) / took,
        ticks_wanted=settings.simulation.tick_rate * settings.simulation.speed,
        pictures=len(screen.shown_at) / took,
        pictures_wanted=settings.dashboard.redraws,
        longest_gap=max((b - a for a, b in pairwise(screen.shown_at)), default=took),
    )
