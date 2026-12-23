"""Simulated time.  Everything the simulation decides goes by this clock, never the computer's."""

import math


class Clock:
    """Counts ticks.  A tick is always the same length, so a run does not depend on the computer."""

    def __init__(self, tick_rate: int):
        self.tick_rate = tick_rate
        self.tick_length = 1.0 / tick_rate
        self.ticks = 0

    @property
    def now(self) -> float:
        """Simulated seconds since the start."""
        return self.ticks / self.tick_rate

    def advance(self) -> None:
        self.ticks += 1

    def ticks_in(self, seconds: float) -> int:
        """How many whole ticks *seconds* take."""
        return round(seconds * self.tick_rate)

    def every(self, seconds: float) -> bool:
        """True once every *seconds*."""
        return self.ticks % max(self.ticks_in(seconds), 1) == 0

    def share(self, seconds: float) -> float:
        """How far a smoothed value moves to its target in one tick.

        After *seconds*, 63 % of the way is done, whatever the tick rate.
        """
        return 1.0 - math.exp(-self.tick_length / seconds)
