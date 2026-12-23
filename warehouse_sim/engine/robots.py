"""Robots, and the fleet: every robot on the floor.

What a robot is doing follows from what it has: a package, a charger, a place to
park, or notice to leave.  Only loading and unloading are noted, while they last.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

from warehouse_sim.engine.chance import Chance
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Cell, Floor, Mask, mask_of, steps
from warehouse_sim.engine.packages import Package, State
from warehouse_sim.settings import Robots, RobotType

if TYPE_CHECKING:
    from warehouse_sim.engine.chargers import Charger


class Activity(Enum):
    IDLE = "idle"
    PARKING = "parking"
    TO_PACKAGE = "to package"
    LOADING = "loading"
    TO_TARGET = "to target"
    UNLOADING = "unloading"
    TO_CHARGER = "to charger"
    CHARGING = "charging"
    LEAVING = "leaving"


class Group(Enum):
    """What an activity counts as in every total."""

    WORKING = "working"
    TO_CHARGER = "to charger"
    CHARGING = "charging"
    IDLE = "idle"
    LEAVING = "leaving"


GROUPS = {
    Activity.IDLE: Group.IDLE,
    Activity.PARKING: Group.IDLE,
    Activity.TO_PACKAGE: Group.WORKING,
    Activity.LOADING: Group.WORKING,
    Activity.TO_TARGET: Group.WORKING,
    Activity.UNLOADING: Group.WORKING,
    Activity.TO_CHARGER: Group.TO_CHARGER,
    Activity.CHARGING: Group.CHARGING,
    Activity.LEAVING: Group.LEAVING,
}


@dataclass(eq=False)
class Robot:
    number: int
    type_name: str
    type: RobotType
    cell: Cell
    battery: float
    charge_rate: float
    drain_rate: float
    entered_at: float

    # What it has to do
    package: Package | None = None
    charger: Charger | None = None
    parking: Cell | None = None
    retiring: bool = False
    docked: bool = False
    short_of_power: bool = False  # there was work, but not enough battery for it
    asked_to_move: bool = False  # it has nothing to do, and is in the way of another robot

    # What it has done
    has_carried: bool = False
    has_charged: bool = False

    # How it moves; speeds are in cells per tick
    velocity: float = 0.0
    progress: float = 0.0  # share of the next step already made
    heading: tuple[int, int] = (0, 0)
    route: list[Cell] = field(default_factory=list)
    route_goal: Cell | None = None
    reroute_wait: int = 0  # ticks before it may look for another route
    blocked: int = 0  # ticks it has been waiting for the cell ahead
    hemmed_in: bool = False  # it has to give way, and has no free cell to go to
    cornered_at: float = -1.0  # when it was last hemmed in for long
    pause: int = 0  # ticks left of picking up, putting down, docking or undocking
    handling: Activity | None = None  # loading or unloading, if that pause is for one of them

    # Where and with what charge its present trip began
    trip_from: Cell = (0, 0)
    trip_battery: float = 0.0

    def __post_init__(self) -> None:
        self.home = self.cell
        self.trip_from, self.trip_battery = self.cell, self.battery

    @property
    def carrying(self) -> bool:
        return self.package is not None and self.package.state is State.CARRIED

    @property
    def goal(self) -> Cell | None:
        """Where it is going, or None when it has nowhere to be."""
        if self.carrying:
            return self.package.target
        if self.charger is not None:
            return self.charger.cell
        if self.package is not None:
            return self.package.cell
        return self.home if self.retiring else self.parking

    @property
    def activity(self) -> Activity:
        if self.handling is not None:
            return self.handling
        if self.docked:
            return Activity.CHARGING
        if self.carrying:
            return Activity.TO_TARGET
        if self.charger is not None:
            return Activity.TO_CHARGER
        if self.package is not None:
            return Activity.TO_PACKAGE
        if self.retiring:
            return Activity.LEAVING
        return Activity.IDLE if self.parking is None else Activity.PARKING

    @property
    def group(self) -> Group:
        return GROUPS[self.activity]

    @property
    def unoccupied(self) -> bool:
        """True when it has no work and may be given some."""
        return self.package is None and self.charger is None and not self.retiring

    @property
    def leaving(self) -> bool:
        """True when it is on its way out, with nothing left to finish."""
        return self.package is None and self.charger is None and self.retiring

    @property
    def stopped(self) -> bool:
        return self.velocity == 0.0

    def halt(self, ticks: int, handling: Activity | None = None) -> None:
        """Stand still for a while, to dock or undock, or to handle a package."""
        self.pause, self.handling = ticks, handling
        self.velocity = self.progress = 0.0
        self.route, self.blocked, self.hemmed_in = [], 0, False


def next_kind(mix: dict[str, float], present: list[str]) -> str:
    """The kind furthest below its share in *mix*, given the kinds *present*."""
    total = sum(mix.values())
    return max(mix, key=lambda kind: mix[kind] / total * (len(present) + 1) - present.count(kind))


class Fleet:
    """Every robot, where each one is, and how many there should be."""

    def __init__(
        self,
        settings: Robots,
        types: dict[str, RobotType],
        entrances: tuple[Cell, ...],
        floor: Floor,
        clock: Clock,
        chance: Chance,
    ):
        self._settings, self._types = settings, types
        self._floor, self._clock = floor, clock
        self._draw = chance.stream("robots")
        self._draw_entrance = chance.stream("robot entrances")
        self.entrances = entrances
        self.wanted = settings.count
        self._robots: dict[int, Robot] = {}
        self._at: dict[Cell, Robot] = {}
        self._made = 0

    # ── Asking ──────────────────────────────────────────────────────────

    def __iter__(self) -> Iterator[Robot]:
        return iter(list(self._robots.values()))

    def __len__(self) -> int:
        return len(self._robots)

    @property
    def staying(self) -> list[Robot]:
        """The robots that have not been told to leave."""
        return [r for r in self._robots.values() if not r.retiring]

    @property
    def most(self) -> int:
        return self._settings.most

    def at(self, cell: Cell) -> Robot | None:
        return self._at.get(cell)

    def cells(self) -> set[Cell]:
        return set(self._at)

    def where(self) -> Mask:
        """A mask of the cells with a robot on them."""
        return mask_of(self._at, (self._floor.height, self._floor.width))

    def count(self, group: Group) -> int:
        return sum(1 for r in self._robots.values() if r.group is group)

    # ── Changing ────────────────────────────────────────────────────────

    def set_wanted(self, count: int) -> None:
        """Ask for *count* robots.  They come one at a time, and leave when they are done."""
        self.wanted = max(1, min(count, self.most))
        surplus = len(self.staying) - self.wanted
        if surplus > 0:
            for robot in sorted(self.staying, key=self._how_busy)[:surplus]:
                robot.retiring, robot.parking = True, None
        for robot in self._robots.values():
            if surplus < 0 and robot.retiring:
                robot.retiring = False
                surplus += 1

    @staticmethod
    def _how_busy(robot: Robot) -> int:
        return 2 * robot.carrying + 2 * (robot.package is not None) + (robot.charger is not None)

    def update(self) -> None:
        """Let one more robot in, if there should be more and there is a free entrance."""
        if len(self._robots) >= self.wanted:
            return
        chargers = self._floor.chargers
        free = [(x, y) for x, y in self.entrances if (x, y) not in self._at and not chargers[y, x]]
        if not free:
            return
        name = next_kind(self._settings.mix, [r.type_name for r in self._robots.values()])
        kind, draw = self._types[name], self._draw
        robot = Robot(
            number=self._made,
            type_name=name,
            type=kind,
            cell=self._draw_entrance.choice(free),
            battery=draw.uniform(*kind.start_battery),
            charge_rate=draw.uniform(*kind.charge_rate),
            drain_rate=draw.uniform(*kind.drain_rate),
            entered_at=self._clock.now,
        )
        self._made += 1
        self._robots[robot.number] = robot
        self._at[robot.cell] = robot

    def move(self, robot: Robot, cell: Cell) -> None:
        """Put *robot* on *cell*, which must be free."""
        if cell in self._at:
            raise ValueError(f"robot {self._at[cell].number} is already at {cell}")
        del self._at[robot.cell]
        self._at[cell] = robot
        robot.cell = cell

    def leave_if_home(self, robot: Robot) -> None:
        """Take a leaving robot off the floor once it is home, or beside a home that is taken."""
        beside_taken = steps(robot.cell, robot.home) == 1 and robot.home in self._at
        if robot.cell == robot.home or beside_taken:
            del self._robots[robot.number]
            del self._at[robot.cell]
