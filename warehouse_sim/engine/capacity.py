"""How many packages the robots and the chargers can handle without being late.

Each package takes some time of a robot, and some time of a charger, for the power that the robot
uses.  Whichever there is less of sets the pace.  Both times are learned from the packages that
are delivered while every robot is busy; until there are enough of those, they are worked out from
the distances.
"""

import math
from collections.abc import Callable

import numpy as np

from warehouse_sim.engine.chargers import ChargerPark
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Floor, Mask, Zone, steps_to
from warehouse_sim.engine.packages import Package
from warehouse_sim.engine.power import careful_time_per_cell
from warehouse_sim.engine.robots import Fleet
from warehouse_sim.settings import RobotType, Settings

_GUESS_COUNTS_FOR = 33  # packages that the first guess is worth

# Robots with time to spare take packages to storage first, so that each takes them longer than it
# would if there were more to do
_ROBOTS_COULD_DO = 1.15  # times what they show


class Average:
    """An average in which each new value counts for one part in *memory*."""

    def __init__(self, first_guess: float = 0.0, counts_for: int = 0) -> None:
        self.value = first_guess
        self._count = counts_for

    def add(self, value: float, memory: float) -> None:
        self._count += 1
        self.value += (value - self.value) / min(self._count, memory)


class Capacity:
    def __init__(
        self, settings: Settings, floor: Floor, fleet: Fleet, chargers: ChargerPark, clock: Clock
    ):
        self._settings, self._floor = settings, floor
        self._fleet, self._chargers, self._clock = fleet, chargers, clock
        self._time_given = _mixed(
            settings.packages.mix, settings.package_types, lambda kind: _middle(kind.deadline)
        )
        # Seconds that a package takes of a robot, without charging, and of a charger.  They are
        # known from the first tick on, when the chargers are placed
        self._robot_time: Average | None = None
        self._charger_time: Average | None = None
        self._charging = 0.0  # seconds that chargers were in use since the last package counted
        self._busy = False  # whether no robot is spare

    @property
    def packages(self) -> float:
        """How many can be in the building and all be ready by their deadlines: as many as are
        delivered in the time that a package has."""
        if self._robot_time is None:
            return math.inf
        robots, chargers = max(self._fleet.wanted, 1), max(len(self._chargers), 1)
        charging = self._charger_time.value
        by_robots = (self._robot_time.value + charging) / (robots * _ROBOTS_COULD_DO)
        between = max(by_robots, charging / chargers)  # seconds from one delivery to the next
        return self._time_given / between if between > 0 else math.inf

    def update(self, spare: int) -> None:
        """Every tick, with how many robots are *spare*."""
        if self._robot_time is None:
            robot_time, charger_time = self._first_guess()
            self._robot_time = Average(robot_time, _GUESS_COUNTS_FOR)
            self._charger_time = Average(charger_time, _GUESS_COUNTS_FOR)
        self._busy = spare == 0
        if self._busy:
            self._charging += self._chargers.in_use * self._clock.tick_length

    def learn(self, package: Package, memory: float) -> None:
        """*package* has been delivered: remember what it took, if every robot is busy.  When some
        are not, they charge for want of work, and packages make detours that they need not."""
        if not self._busy:
            return
        self._robot_time.add(package.robot_time, memory)
        self._charger_time.add(self._charging, memory)
        self._charging = 0.0

    def _first_guess(self) -> tuple[float, float]:
        """What a package should take of a robot and of a charger, if it is fetched from as far
        away as it is carried: from import to the nearest cell of export."""
        s, zones = self._settings, self._floor.zones
        carried = _mean(steps_to(zones == Zone.EXPORT), zones == Zone.IMPORT)
        to_charger = _mean(steps_to(self._floor.chargers), zones == Zone.EXPORT)
        gained = s.chargers.full_level - s.charging_policies[s.methods.charging].threshold
        power = _mixed(s.chargers.mix, s.charger_types, lambda kind: kind.power)

        def robot_time(kind: RobotType) -> float:
            return 2 * (kind.handling_time + carried * careful_time_per_cell(kind))

        def charger_time(kind: RobotType) -> float:
            trip = carried * careful_time_per_cell(kind)
            driving = trip * (1 + kind.loaded_drain)
            used = _middle(kind.drain_rate) * (driving + 2 * kind.handling_time * kind.idle_drain)
            visit = to_charger * careful_time_per_cell(kind) + 2 * kind.handling_time
            visit += gained / (_middle(kind.charge_rate) * power)
            return visit * used / gained

        return tuple(
            _mixed(s.robots.mix, s.robot_types, time) for time in (robot_time, charger_time)
        )


def _mixed(mix: dict[str, float], kinds: dict, figure: Callable[..., float]) -> float:
    """The average of *figure* over *kinds*, each counted by its share in *mix*."""
    return sum(share * figure(kinds[name]) for name, share in mix.items()) / sum(mix.values())


def _middle(pair: tuple[float, float]) -> float:
    return sum(pair) / 2


def _mean(distances: np.ndarray, cells: Mask) -> float:
    """The average of *distances* over *cells*, or 0 if there are none."""
    return float(distances[cells].mean()) if cells.any() else 0.0
