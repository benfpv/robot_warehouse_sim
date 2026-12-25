"""What has happened so far, counted once and in one place, and the score of a run."""

import heapq
from collections import deque
from dataclasses import dataclass

from warehouse_sim.engine.clock import Clock

_WINDOW = 60  # seconds over which throughput is counted


@dataclass(frozen=True)
class Score:
    """How well a run went.  Every strategy is judged by these, and ranked by the first."""

    on_time_per_minute: float  # packages waiting to be collected in time, over the whole run
    due: int  # packages whose deadline has come, with those that were turned away
    on_time: float  # share of those that were waiting to be collected in time, 0 if none was due
    lateness: float  # seconds the others were late, on average, so far
    collected: int
    collected_per_minute: float  # on time or late, over the whole run
    distance: float  # cells driven for each package collected
    turns: float  # changes of direction for each package collected
    energy: float  # % of a full battery used for each package collected


class Tally:
    """Counts over the whole run.  Only the last minute of collections is kept one by one."""

    def __init__(self, clock: Clock):
        self._clock = clock
        self.entered = 0  # packages let into the building
        self.turned_away = 0  # packages there was no room for, even to wait outside
        self.turned_away_due = 0  # those of them whose deadline has come
        self._turned_away_until: list[float] = []  # the deadlines of the others, as a heap
        self.collected = 0
        self.due = 0  # packages whose deadline has come, without those turned away
        self.on_time = 0  # packages that were waiting to be collected by then
        self.late_collected = 0  # packages collected that were late
        self.lateness = 0.0  # seconds those were late, added up
        self.distance = 0.0  # cells driven by all robots
        self.turns = 0  # times a robot changed direction, by however much
        self.energy = 0.0  # % of a full battery used by all robots
        self.searches = 0  # routes looked for
        self._seconds: deque[int] = deque()  # packages collected in each recent second
        self._second = 0

    @property
    def late(self) -> int:
        """Packages that missed their deadline, whether or not they have been collected since."""
        return self.due - self.on_time

    @property
    def judged(self) -> int:
        """Every package whose deadline has come, whatever became of it."""
        return self.due + self.turned_away_due

    @property
    def on_time_share(self) -> float | None:
        """Share of those that were on time, or None before the first deadline."""
        return self.on_time / self.judged if self.judged else None

    def turn_away(self, deadline: float) -> None:
        """There is no room for a package with this *deadline*."""
        self.turned_away += 1
        heapq.heappush(self._turned_away_until, deadline)

    def judge_turned_away(self) -> None:
        """Count those whose deadline has come.

        Not before, or ways of running the warehouse that turn more away would be
        judged on other packages than the rest.
        """
        while self._turned_away_until and self._turned_away_until[0] <= self._clock.now:
            heapq.heappop(self._turned_away_until)
            self.turned_away_due += 1

    @property
    def last_minute(self) -> float:
        """Packages collected in the last 60 whole seconds, or at that rate since the start."""
        self._catch_up()
        whole = min(self._second, _WINDOW)
        return (sum(self._seconds) - self._seconds[-1]) * 60.0 / max(whole, 1)

    def note_collected(self) -> None:
        self._catch_up()
        self.collected += 1
        self._seconds[-1] += 1

    def _catch_up(self) -> None:
        """Begin a new count for each second that has begun."""
        second = int(self._clock.now)
        if not self._seconds:
            self._second = second
            self._seconds.append(0)
        for _ in range(min(second - self._second, _WINDOW + 1)):
            self._seconds.append(0)
        self._second = second
        while len(self._seconds) > _WINDOW + 1:  # the present second is not whole yet
            self._seconds.popleft()

    def score(self, lateness_left: float, late_left: int) -> Score:
        """The score so far.

        *late_left* late packages have not been collected yet, and have been late for
        *lateness_left* seconds by now, added up.
        """
        late = self.late_collected + late_left
        minutes = max(self._clock.now, self._clock.tick_length) / 60.0
        return Score(
            on_time_per_minute=self.on_time / minutes,
            due=self.judged,
            on_time=self.on_time_share or 0.0,
            lateness=(self.lateness + lateness_left) / late if late else 0.0,
            collected=self.collected,
            collected_per_minute=self.collected / minutes,
            distance=self._for_each(self.distance),
            turns=self._for_each(self.turns),
            energy=self._for_each(self.energy),
        )

    def _for_each(self, total: float) -> float:
        """*total*, shared out over the packages collected."""
        return total / self.collected if self.collected else 0.0
