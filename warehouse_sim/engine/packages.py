"""Packages, and the stock: every package in the building.

``Stock`` is the only place that changes what state a package is in, which cell
it stands on or is promised, and which robot has it, so those always agree.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

import numpy as np

from warehouse_sim.engine.catalogue import Address, Item
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Cell, Floor, Mask, Zone

if TYPE_CHECKING:
    from warehouse_sim.engine.robots import Robot


class State(Enum):
    WAITING = "waiting"  # on the floor, with no plan
    PLANNED = "planned"  # on the floor, with a cell promised to it
    ASSIGNED = "assigned"  # as above, and a robot is coming for it
    CARRIED = "carried"  # on a robot


@dataclass(eq=False)
class Package:
    number: int
    type: str
    item: Item
    origin: Address
    destination: Address
    arrived_at: float  # simulated seconds, as are all times here
    deadline: float  # when it is collected
    state: State = State.WAITING
    standing_on: Cell = (-1, -1)  # where it stands, or was picked up
    target: Cell | None = None  # the cell promised to it
    target_zone: Zone = Zone.NONE
    robot: Robot | None = None  # the robot that is coming for it, or has it
    settles_at: float = 0.0  # left alone until then
    planned_at: float = 0.0
    ready_at: float | None = None  # since when it waits where it can be collected
    on_time: bool | None = None  # known once its deadline has come

    @property
    def cell(self) -> Cell:
        """Where it is: with its robot when carried, else where it stands."""
        if self.state is State.CARRIED:
            return self.robot.cell
        return self.standing_on

    @property
    def late(self) -> bool:
        """True once its deadline has passed without it waiting to be collected."""
        return self.on_time is False


class Stock:
    def __init__(self, floor: Floor, clock: Clock, settle_time: float):
        self._floor = floor
        self._clock = clock
        self._settle_time = settle_time
        self._packages: dict[int, Package] = {}
        self._standing: dict[Cell, Package] = {}
        self._promised: dict[Cell, Package] = {}
        self._taken = np.zeros((floor.height, floor.width), dtype=bool)

    # ── Asking ──────────────────────────────────────────────────────────

    def __iter__(self) -> Iterator[Package]:
        """Every package, the oldest first."""
        return iter(list(self._packages.values()))

    def __len__(self) -> int:
        return len(self._packages)

    def __contains__(self, package: Package) -> bool:
        return self._packages.get(package.number) is package

    def by_deadline(self) -> list[Package]:
        """Every package, the most urgent first."""
        return sorted(self._packages.values(), key=lambda p: (p.deadline, p.number))

    def standing_at(self, cell: Cell) -> Package | None:
        return self._standing.get(cell)

    def zone_of(self, package: Package) -> Zone:
        """The zone *package* is in.  On a road that is none, except where it stands in export:
        there it only waits to be collected, and moving it would make it late."""
        x, y = package.cell
        exported = package.state is not State.CARRIED and self._floor.zones[y, x] == Zone.EXPORT
        if exported and not self._floor.chargers[y, x]:
            return Zone.EXPORT
        return self._floor.area(package.cell)

    def can_be_collected(self, package: Package) -> bool:
        """True where packages leave: in export, or anywhere if there is no export zone."""
        return self.zone_of(package) is Zone.EXPORT or self._floor.capacity(Zone.EXPORT) == 0

    def fullness(self, zone: Zone) -> float:
        """Share of the cells of *zone* that have a package on them or promised to one."""
        capacity = self._floor.capacity(zone)
        if capacity == 0:
            return 0.0
        return 1.0 - int(np.count_nonzero(self.free_cells(zone))) / capacity

    def free_cells(self, zone: Zone) -> Mask:
        """Cells of *zone* with no package on them and none on its way."""
        return (self._floor.areas == zone) & ~self._taken

    def untaken(self) -> Mask:
        """Cells anywhere with no package on them and none on its way."""
        return ~self._taken

    # ── Changing ────────────────────────────────────────────────────────

    def add(self, package: Package, cell: Cell) -> None:
        """A package comes in and is put on *cell*."""
        self._packages[package.number] = package
        self._stand(package, cell)

    def remove(self, package: Package) -> None:
        """A waiting package leaves the building."""
        self._expect(package, State.WAITING)
        del self._packages[package.number]
        del self._standing[package.standing_on]
        self._note(package.standing_on)

    def plan(self, package: Package, zone: Zone, cell: Cell) -> None:
        """Promise *cell* in *zone* to a waiting package."""
        self._expect(package, State.WAITING)
        package.state = State.PLANNED
        package.planned_at = self._clock.now
        self._promise(package, zone, cell)

    def cancel(self, package: Package) -> None:
        """Take a plan back, as long as no robot is on it."""
        self._expect(package, State.PLANNED)
        self._unpromise(package)
        package.state = State.WAITING

    def retarget(self, package: Package, zone: Zone, cell: Cell) -> None:
        """Promise another cell to a package a robot already has or is coming for."""
        self._expect(package, State.ASSIGNED, State.CARRIED)
        self._unpromise(package)
        self._promise(package, zone, cell)

    def assign(self, package: Package, robot: Robot) -> None:
        """Send *robot* for a planned package."""
        self._expect(package, State.PLANNED)
        if robot.package is not None:
            raise ValueError(f"robot {robot.number} already has package {robot.package.number}")
        package.state = State.ASSIGNED
        package.robot, robot.package = robot, package

    def release(self, package: Package) -> None:
        """The robot that was coming for *package* no longer is."""
        self._expect(package, State.ASSIGNED)
        self._part(package)
        package.state = State.PLANNED
        package.planned_at = self._clock.now

    def pick_up(self, package: Package) -> None:
        self._expect(package, State.ASSIGNED)
        package.state = State.CARRIED
        del self._standing[package.standing_on]
        self._note(package.standing_on)

    def put_down(self, package: Package, cell: Cell) -> None:
        """The robot carrying *package* puts it on *cell*: its target, or where it can."""
        self._expect(package, State.CARRIED)
        self._part(package)
        self._unpromise(package)
        package.state = State.WAITING
        self._stand(package, cell)

    # ── The details ─────────────────────────────────────────────────────

    @staticmethod
    def _expect(package: Package, *states: State) -> None:
        if package.state not in states:
            raise ValueError(f"package {package.number} is {package.state.value}")

    @staticmethod
    def _part(package: Package) -> None:
        package.robot.package = None
        package.robot = None

    def _stand(self, package: Package, cell: Cell) -> None:
        if cell in self._standing:
            raise ValueError(f"there already is a package at {cell}")
        self._standing[cell] = package
        package.standing_on = cell
        package.settles_at = self._clock.now + self._settle_time
        self._note(cell)

    def _promise(self, package: Package, zone: Zone, cell: Cell) -> None:
        if self._taken[cell[1], cell[0]]:
            raise ValueError(f"{cell} is already taken")
        self._promised[cell] = package
        package.target, package.target_zone = cell, zone
        self._note(cell)

    def _unpromise(self, package: Package) -> None:
        cell = package.target
        del self._promised[cell]
        package.target, package.target_zone = None, Zone.NONE
        self._note(cell)

    def _note(self, cell: Cell) -> None:
        self._taken[cell[1], cell[0]] = cell in self._standing or cell in self._promised
