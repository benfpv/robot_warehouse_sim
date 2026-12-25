"""Batteries: what driving takes, when a robot charges, and at which charger."""

from itertools import compress

import numpy as np

from warehouse_sim.engine.chargers import Charger, ChargerPark
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Cell, steps
from warehouse_sim.engine.packages import Package
from warehouse_sim.engine.robots import Activity, Fleet, Robot
from warehouse_sim.engine.tally import Tally
from warehouse_sim.settings import Chargers, ChargingPolicy, RobotType

_SHORTEST_LESSON = 5  # cells; shorter trips say little about what driving takes
_LESSONS_KEPT = 2000.0  # cells of trips the estimate is based on, so it follows new roads
_MARGIN = 1.25  # times what a trip takes on average, as many take more
_JUST_CHARGED = 0.9  # share of the full level from which a robot counts as just charged


def careful_time_per_cell(kind: RobotType) -> float:
    """Seconds for each cell of a trip, as long as no trips have been made to learn from: as if a
    robot of this type drove at a third of its top speed."""
    return 3.0 / kind.max_speed


class Effort:
    """How long the drain rate lasts for one cell towards a goal, learned from trips made.

    Counting in cells towards the goal means that detours, slow floor and waiting
    for others are all part of the figure.
    """

    def __init__(self, first_guess: float):
        self._cells = float(_SHORTEST_LESSON)
        self._seconds = first_guess * self._cells

    @property
    def per_cell(self) -> float:
        return self._seconds / self._cells

    def learn(self, seconds: float, cells: float) -> None:
        keep = min(1.0, _LESSONS_KEPT / (self._cells + cells))
        self._seconds = (self._seconds + seconds) * keep
        self._cells = (self._cells + cells) * keep


class Power:
    def __init__(
        self,
        settings: Chargers,
        policy: ChargingPolicy,
        types: dict[str, RobotType],
        fleet: Fleet,
        chargers: ChargerPark,
        clock: Clock,
        tally: Tally,
    ):
        self._settings = settings
        self.policy = policy
        self._fleet, self._chargers = fleet, chargers
        self._clock, self._tally = clock, tally
        self.pressure = 0.0  # share of the chargers in use, smoothed
        self.threshold = policy.threshold  # battery level at which robots go and charge
        self.saving = 0.0  # share of power saved, while many chargers are in use
        first_guess = max(careful_time_per_cell(kind) for kind in types.values())
        self._empty, self._loaded = Effort(first_guess), Effort(first_guess)

    @property
    def pressure_now(self) -> float:
        """Share of the chargers in use."""
        return self._chargers.in_use / max(len(self._chargers), 1)

    @property
    def threshold_target(self) -> float:
        """Where the threshold is heading, with as many chargers in use as now."""
        return self.policy.threshold + self.policy.threshold_rise * self.pressure_now

    def use(self, policy: ChargingPolicy) -> None:
        self.policy = policy
        low, high = policy.threshold, policy.threshold + policy.threshold_rise
        self.threshold = min(max(self.threshold, low), high)
        self.saving = min(self.saving, policy.saving)

    # ── Every tick ──────────────────────────────────────────────────────

    def update(self) -> None:
        self._follow_demand()
        for robot in self._fleet:
            if robot.docked:
                self._charge(robot)
            else:
                self._drain(robot)
        self._send_to_chargers()

    def _follow_demand(self) -> None:
        policy, share = self.policy, self._clock.share
        self.pressure += share(policy.pressure_time) * (self.pressure_now - self.pressure)
        self.threshold += share(policy.threshold_time) * (self.threshold_target - self.threshold)
        saving = policy.saving * max(0.0, self.pressure - 0.5) * 2.0
        self.saving += share(policy.saving_time) * (saving - self.saving)

    def drain(self, robot: Robot) -> float:
        """% of its battery *robot* uses in a second, doing what it does now."""
        if robot.docked:
            return 0.0
        if robot.stopped:
            share = robot.type.idle_drain
        else:
            share = robot.type.loaded_drain if robot.carrying else 1.0
        return robot.drain_rate * share * (1.0 - self.saving)

    def _drain(self, robot: Robot) -> None:
        used = min(self.drain(robot) * self._clock.tick_length, robot.battery)
        robot.battery -= used
        self._tally.energy += used

    # ── Charging ────────────────────────────────────────────────────────

    def dock(self, robot: Robot) -> None:
        """*robot* has reached the charger that is kept for it."""
        robot.docked = robot.has_charged = True

    def is_full(self, robot: Robot) -> bool:
        return robot.battery >= self._settings.full_level

    def undock(self, robot: Robot) -> None:
        """*robot* is ready to drive off, so its charger is free for another one."""
        self._chargers.let_go(robot)

    def _charge(self, robot: Robot) -> None:
        if robot.handling is Activity.UNDOCKING:
            return
        gained = robot.charge_rate * robot.charger.type.power * self._clock.tick_length
        robot.battery = min(100.0, robot.battery + gained)

    def _should_charge(self, robot: Robot) -> bool:
        if robot.leaving:
            there = steps(robot.cell, robot.home)
            return not self._just_charged(robot) and robot.battery < self._to_go(robot, there)
        if not robot.unoccupied:
            return False
        low = robot.battery <= max(self.threshold, self.reserve(robot, robot.cell))
        may_top_up = (
            robot.battery <= self._settings.top_up_below
            and self.pressure < self._settings.top_up_pressure
        )
        return low or may_top_up or robot.short_of_power

    def _send_to_chargers(self) -> None:
        """The emptiest first, or some would never get one while there are too few chargers."""
        waited_for: set[Charger] = set()
        for robot in sorted(self._fleet, key=lambda r: (r.battery, r.number)):
            charger = self._charger_for(robot, waited_for) if self._should_charge(robot) else None
            if charger is None:
                continue
            if self._is_free(charger, robot):
                self._chargers.keep(charger, robot)
            else:
                waited_for.add(charger)

    def _is_free(self, charger: Charger, robot: Robot) -> bool:
        """Whether *charger* is kept for no robot and has none on it other than *robot*."""
        return charger.robot is None and self._fleet.at(charger.cell) in (None, robot)

    def _charger_for(self, robot: Robot, waited_for: set[Charger]) -> Charger | None:
        """The nearest charger that is free, or a nearer one to wait for.

        It waits if its battery may not last until the free one, as that takes less time than
        crawling there.  But only one robot waits for each charger: behind others it takes more.
        """

        def far(charger: Charger) -> int:
            return steps(robot.cell, charger.cell)

        free = min((c for c in self._chargers if self._is_free(c, robot)), key=far, default=None)
        if free is None or robot.battery >= self._to_go(robot, far(free)):
            return free
        nearer = (c for c in self._chargers if far(c) < far(free) and c not in waited_for)
        return min(nearer, key=far, default=free)

    def _just_charged(self, robot: Robot) -> bool:
        return robot.battery >= _JUST_CHARGED * self._settings.full_level

    # ── What a trip takes ───────────────────────────────────────────────

    def learn(self, robot: Robot) -> None:
        """*robot* has reached its goal: remember what the trip took."""
        cells = steps(robot.trip_from, robot.cell)
        used = robot.trip_battery - robot.battery
        if cells >= _SHORTEST_LESSON and used > 0:
            effort = self._loaded if robot.carrying else self._empty
            effort.learn(used / robot.drain_rate, cells)

    def needed(self, robot: Robot, cells: int | np.ndarray, loaded: bool) -> float | np.ndarray:
        """% of its battery *robot* needs to be sure of a trip of *cells*, or of each of many."""
        kind, effort = robot.type, self._loaded if loaded else self._empty
        load = kind.loaded_drain if loaded else 1.0
        # The last cell and the handling at the end take the same on a trip of any length
        ending = load / kind.min_speed + kind.idle_drain * kind.handling_time
        return robot.drain_rate * (cells * effort.per_cell + ending) * _MARGIN

    def reserve(self, robot: Robot, cell: Cell) -> float:
        """The least charge *robot* needs at *cell* to reach a charger above the critical level."""
        return self._to_go(robot, self._chargers.steps_from(cell))

    def _to_go(self, robot: Robot, cells: int | np.ndarray) -> float | np.ndarray:
        """The same for a trip of *cells* without a package, or for each of many."""
        return self.policy.critical_level + self.needed(robot, cells, loaded=False)

    def can_deliver(
        self, robots: list[Robot], packages: list[Package]
    ) -> dict[Robot, set[Package]]:
        """Those of *packages* that each robot can fetch and deliver, and still reach a charger
        after.

        A robot that has just been charged can do them all: if it cannot, no robot can.
        """
        cells = np.array([package.cell for package in packages]).reshape(-1, 2)
        across = np.array([steps(package.cell, package.target) for package in packages])
        back = np.array([self._chargers.steps_from(package.target) for package in packages])
        able = {}
        for robot in robots:
            if self._just_charged(robot):
                able[robot] = set(packages)
                continue
            there = np.abs(cells - robot.cell).max(axis=1)
            fetching = self.needed(robot, there, loaded=False)
            delivering = self.needed(robot, across, loaded=True)
            needed = fetching + delivering + self._to_go(robot, back)
            able[robot] = set(compress(packages, robot.battery >= needed))
        return able
