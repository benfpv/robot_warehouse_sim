"""Batteries: what driving takes, when a robot charges, and at which charger."""

from warehouse_sim.engine.chargers import Charger, ChargerPark
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Cell, steps
from warehouse_sim.engine.packages import Package
from warehouse_sim.engine.robots import Fleet, Robot
from warehouse_sim.engine.tally import Tally
from warehouse_sim.settings import Chargers, ChargingPolicy, RobotType

_SHORTEST_LESSON = 5  # cells; shorter trips say little about what driving takes
_LESSONS_KEPT = 2000.0  # cells of trips the estimate is based on, so it follows new roads
_MARGIN = 1.25  # times what a trip takes on average, as many take more
_JUST_CHARGED = 0.9  # share of the full level from which a robot counts as just charged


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
        # Until robots have made trips: a careful guess, a third of the slowest type's top speed
        first_guess = 3.0 / min(kind.max_speed for kind in types.values())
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
        # The emptiest first, or some would never get one while there are too few chargers
        for robot in sorted(self._fleet, key=lambda r: (r.battery, r.number)):
            if robot.unoccupied:
                self._send_to_charger(robot)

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
        robot.halt(self._clock.ticks_in(robot.type.handling_time))

    def _charge(self, robot: Robot) -> None:
        gained = robot.charge_rate * robot.charger.type.power * self._clock.tick_length
        robot.battery = min(100.0, robot.battery + gained)
        if robot.battery >= self._settings.full_level and robot.pause == 0:
            self._chargers.let_go(robot)
            robot.halt(self._clock.ticks_in(robot.type.handling_time))

    def _send_to_charger(self, robot: Robot) -> None:
        """Send a robot without work to charge, if it should and a charger is free."""
        low = robot.battery <= max(self.threshold, self.reserve(robot, robot.cell))
        may_top_up = (
            robot.battery <= self._settings.top_up_below
            and self.pressure < self._settings.top_up_pressure
        )
        if low or may_top_up or robot.short_of_power:
            charger = self._free_charger(robot)
            if charger is not None:
                self._chargers.keep(charger, robot)

    def _free_charger(self, robot: Robot) -> Charger | None:
        """The nearest charger that is kept for no robot and has no other one on it."""
        free = [
            c for c in self._chargers if c.robot is None and self._fleet.at(c.cell) in (None, robot)
        ]
        return min(free, key=lambda c: steps(robot.cell, c.cell), default=None)

    # ── What a trip takes ───────────────────────────────────────────────

    def learn(self, robot: Robot) -> None:
        """*robot* has reached its goal: remember what the trip took."""
        cells = steps(robot.trip_from, robot.cell)
        used = robot.trip_battery - robot.battery
        if cells >= _SHORTEST_LESSON and used > 0:
            effort = self._loaded if robot.carrying else self._empty
            effort.learn(used / robot.drain_rate, cells)

    def needed(self, robot: Robot, cells: int, loaded: bool) -> float:
        """% of its battery *robot* needs to be sure of a trip of *cells*."""
        kind, effort = robot.type, self._loaded if loaded else self._empty
        load = kind.loaded_drain if loaded else 1.0
        # The last cell and the handling at the end take the same on a trip of any length
        ending = load / kind.min_speed + kind.idle_drain * kind.handling_time
        return robot.drain_rate * (cells * effort.per_cell + ending) * _MARGIN

    def reserve(self, robot: Robot, cell: Cell) -> float:
        """The least charge *robot* needs at *cell* to reach a charger above the critical level."""
        distance = min((steps(cell, c.cell) for c in self._chargers), default=0)
        return self.policy.critical_level + self.needed(robot, distance, loaded=False)

    def can_deliver(self, robot: Robot, package: Package) -> bool:
        """True if *robot* can fetch and deliver *package*, and still reach a charger after.

        A robot that has just been charged always may: if it cannot, no robot can.
        """
        if robot.battery >= _JUST_CHARGED * self._settings.full_level:
            return True
        there = self.needed(robot, steps(robot.cell, package.cell), loaded=False)
        across = self.needed(robot, steps(package.cell, package.target), loaded=True)
        return robot.battery >= there + across + self.reserve(robot, package.target)
