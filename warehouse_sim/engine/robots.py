"""Robots, and the fleet: every robot on the floor.

What a robot is doing follows from what it has: a package, a charger, a place to
park, or notice to leave.  Only loading, unloading and undocking are noted, while they last.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence, Set
from dataclasses import dataclass, field
from enum import Enum
from itertools import takewhile
from typing import TYPE_CHECKING

from warehouse_sim.engine.chance import Chance
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Cell, Floor, Mask, Spot, mask_of, steps
from warehouse_sim.engine.packages import Package, State
from warehouse_sim.engine.paths import Path
from warehouse_sim.settings import Robots, RobotType

if TYPE_CHECKING:
    from warehouse_sim.engine.chargers import Charger
    from warehouse_sim.engine.obstacles import Obstacles


class Activity(Enum):
    IDLE = "idle"
    PARKING = "parking"
    TO_PACKAGE = "to package"
    LOADING = "loading"
    TO_TARGET = "to target"
    UNLOADING = "unloading"
    TO_CHARGER = "to charger"
    CHARGING = "charging"
    UNDOCKING = "undocking"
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
    Activity.UNDOCKING: Group.CHARGING,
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
    heading: Spot = (0, 0)  # the way it goes on, or wants to
    progress: float = 0.0  # cells it has driven of the step it is making, from cell to cell
    path: Path | None = None  # the line it drives, in curves

    # Which way it goes
    route: list[Cell] = field(default_factory=list)  # the cells it goes on to
    route_goal: Cell | None = None
    next_search: int = 0  # the tick from which it may look for another route

    # What holds it up
    blocked: int = 0  # ticks it has been waiting for the cell ahead
    held_up_by: list[Robot] = field(default_factory=list)  # the robots that it waits for
    hemmed_in: bool = False  # it has to give way, and has no free cell to go to
    cornered: bool = False  # nor will it get one
    cornered_at: float = -1.0  # when it was last cornered
    pause: int = 0  # ticks left of picking up, putting down, docking or undocking
    handling: Activity | None = None  # loading, unloading or undocking, if that pause is for one

    # Where and with what charge its present trip began
    trip_from: Cell = (0, 0)
    trip_battery: float = 0.0

    def __post_init__(self) -> None:
        self.home = self.cell
        self.position: Spot = self.cell  # where its middle is, within its cell
        self.visits: list[Visit] = []  # the cells that are kept for it
        self.berth: Set[Cell] = {self.cell}  # those it is over where it can stop
        self.begin_trip()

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
    def way(self) -> list[Cell]:
        """The cells where others are in its way."""
        return self.route if self.path is None else self.path.cells_over()

    @property
    def stop(self) -> Cell:
        """The cell where it can stop."""
        return self.cell if self.path is None else self.path.stop.cell

    @property
    def arrived(self) -> bool:
        """True when it is in the middle of the cell it was going to, and goes no further."""
        return self.position == self.goal and (self.path is None or self.path.finished)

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
        self.route = []
        self.no_longer_blocked()

    def set_out(self, goal: Cell | None) -> None:
        """Forget the old route, and begin a new trip to *goal*."""
        self.route_goal, self.route = goal, []
        self.progress, self.next_search = 0.0, 0
        self.no_longer_blocked()
        self.begin_trip()

    def begin_trip(self) -> None:
        """What a trip takes, and whether its battery was low before, is judged from here."""
        self.trip_from, self.trip_battery = self.cell, self.battery

    def no_longer_blocked(self) -> None:
        self.blocked, self.held_up_by = 0, []
        self.hemmed_in = self.cornered = False


@dataclass(eq=False)
class Visit:
    """A cell that is kept for a robot, on a stretch of its path."""

    robot: Robot
    cell: Cell
    after: float  # how far along it can drive before it needs the cell
    until: float  # and how far along it needs it
    passing: bool  # it only drives past the robot that is there, over a corner of the cell


def next_kind(mix: dict[str, float], present: list[str]) -> str:
    """The kind furthest below its share in *mix*, given the kinds *present*."""
    total = sum(mix.values())
    return max(mix, key=lambda kind: mix[kind] / total * (len(present) + 1) - present.count(kind))


class Fleet:
    """Every robot, the cells kept for each one, and how many there should be.

    Robots that are to visit the same cell take turns, in the order in which it was promised to
    them.  So each only ever waits for earlier promises, and never all of them for each other.
    """

    def __init__(
        self,
        settings: Robots,
        types: dict[str, RobotType],
        entrances: tuple[Cell, ...],
        floor: Floor,
        obstacles: Obstacles,
        clock: Clock,
        chance: Chance,
    ):
        self._settings, self._types = settings, types
        self._floor, self._obstacles, self._clock = floor, obstacles, clock
        self._draw = chance.stream("robots")
        self._draw_entrance = chance.stream("robot entrances")
        self.entrances = entrances
        self.wanted = settings.count
        self._robots: dict[int, Robot] = {}
        self._visits: dict[Cell, list[Visit]] = {}  # to each cell, the present one first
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
        """The robot that *cell* is kept for, the last one if there are several."""
        return next((v.robot for v in reversed(self.visits(cell)) if not v.passing), None)

    def visits(self, cell: Cell) -> Sequence[Visit]:
        """All that *cell* is kept for, the present visit first."""
        return self._visits.get(cell, ())

    def has_turn(self, visit: Visit) -> bool:
        """True if no other robot is still to leave that cell, or if that makes no difference."""
        earlier = takewhile(lambda v: v is not visit, self.visits(visit.cell))
        return visit.passing or all(v.robot is visit.robot for v in earlier)

    def others(self, robot: Robot) -> set[Cell]:
        """The cells the other robots are in."""
        return {r.cell for r in self._robots.values() if r is not robot}

    def where(self) -> Mask:
        """A mask of the cells that are kept for robots."""
        return mask_of(self._visits, (self._floor.height, self._floor.width))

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
        taken = self._visits
        free = [c for c in self.entrances if c not in taken and not self._obstacles.at(c)]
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
        self.keep(robot, robot.cell)

    def keep(
        self,
        robot: Robot,
        cell: Cell,
        after: float = 0.0,
        until: float = 0.0,
        passing: bool = False,
    ) -> None:
        """Keep *cell* for *robot*, once all it is kept for already have left it."""
        visits = self._visits.setdefault(cell, [])
        if visits and visits[-1].robot is robot and visits[-1].passing == passing:
            visits[-1].until = until
        else:
            visits.append(Visit(robot, cell, after, until, passing))
            robot.visits.append(visits[-1])

    def let_go(self, robot: Robot, before: float = math.inf) -> None:
        """*robot* does not need the cells any more that it needed *before* there on its path."""
        for visit in [v for v in robot.visits if v.until < before]:
            robot.visits.remove(visit)
            visits = self._visits[visit.cell]
            visits.remove(visit)
            if not visits:
                del self._visits[visit.cell]

    def move(self, robot: Robot, cell: Cell) -> None:
        """Put *robot* on *cell*, which must be free, with nothing else kept for it."""
        if self.at(cell) not in (None, robot):
            raise ValueError(f"{cell} is kept for robot {self.at(cell).number}")
        self.let_go(robot)
        self.keep(robot, cell)
        robot.cell = robot.position = cell
        robot.berth, robot.path = {cell}, None

    def leave_if_home(self, robot: Robot) -> None:
        """Take a leaving robot off the floor once it is home, or beside a home that is taken."""
        home = robot.home
        taken = self.at(home) not in (None, robot) or self._obstacles.at(home)
        if robot.cell == home or (taken and steps(robot.cell, home) == 1):
            del self._robots[robot.number]
            self.let_go(robot)
