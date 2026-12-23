"""Deciding which packages move, and to which cell."""

from random import Random

from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Cell, Floor, Zone, nearest, steps
from warehouse_sim.engine.packages import Package, State, Stock
from warehouse_sim.engine.placing import Placing
from warehouse_sim.engine.power import Power
from warehouse_sim.engine.robots import Fleet
from warehouse_sim.settings import Planning


class Planner:
    """Packages with time to spare go to storage first, urgent ones straight to export.

    From storage they go on to export when there is room.  In every choice the most
    urgent package comes first.
    """

    def __init__(
        self,
        settings: Planning,
        urgent_time: float,
        placing: Placing,
        floor: Floor,
        stock: Stock,
        fleet: Fleet,
        power: Power,
        clock: Clock,
        draw: Random,
    ):
        self._settings = settings
        self._urgent_time = urgent_time
        self._placing = placing
        self._floor, self._stock, self._fleet = floor, stock, fleet
        self._power, self._clock, self._draw = power, clock, draw
        self._seen_version = -1

    def use(self, placing: Placing) -> None:
        self._placing = placing

    def update(self) -> None:
        if self._seen_version != self._floor.version:
            self._seen_version = self._floor.version
            self._repair()
        self._put_down_when_critical()
        self._reconsider()
        self._plan()

    def urgent(self, package: Package) -> bool:
        return package.deadline - self._clock.now <= self._urgent_time

    # ── Plans that no longer hold ───────────────────────────────────────

    def _repair(self) -> None:
        """The floor has changed: give every plan that no longer fits another cell, or drop it."""
        for package in self._stock:
            if package.target is None:
                continue
            on_floor = package.state is not State.CARRIED
            if on_floor and self._stock.can_be_collected(package):
                self._drop_plan(package)  # it is where it has to be
            elif self._floor.area(package.target) is not package.target_zone:
                self._replace_plan(package)

    def _replace_plan(self, package: Package) -> None:
        if package.state is State.PLANNED:
            self._stock.cancel(package)
            return
        zone, cell = self._destination(package)
        if cell is not None:
            self._stock.retarget(package, zone, cell)
        elif package.state is State.ASSIGNED:
            self._drop_plan(package)
        else:
            self._put_down_nearby(package)

    def _drop_plan(self, package: Package) -> None:
        if package.state is State.ASSIGNED:
            self._stock.release(package)
        self._stock.cancel(package)

    def _put_down_nearby(self, package: Package) -> None:
        """Have a carried package put on the nearest free cell, if that is closer."""
        free = self._stock.untaken() & ~self._floor.chargers
        cell = nearest(free, package.cell)
        if cell is not None and self._is_closer(package, cell):
            self._stock.retarget(package, self._floor.area(cell), cell)

    def _is_closer(self, package: Package, cell: Cell) -> bool:
        still_fits = self._floor.area(package.target) is package.target_zone
        return not still_fits or steps(package.cell, cell) < steps(package.cell, package.target)

    def _put_down_when_critical(self) -> None:
        """Robots that are nearly out of power put down what they carry, for others to take.

        One that was that low when it set out goes on, or a package far from every charger
        would be picked up and put down for ever.
        """
        critical = self._power.policy.critical_level
        for robot in self._fleet:
            if robot.carrying and robot.battery <= critical < robot.trip_battery:
                self._put_down_nearby(robot.package)

    def _reconsider(self) -> None:
        """Take back plans no robot has come for, and storage plans that have become urgent."""
        room_in_export = bool(self._stock.free_cells(Zone.EXPORT).any())
        for package in self._stock:
            if package.state is not State.PLANNED:
                continue
            waited = self._clock.now - package.planned_at
            to_storage = package.target_zone is Zone.STORAGE
            if waited > self._settings.replan_after or (
                to_storage and room_in_export and self.urgent(package)
            ):
                self._stock.cancel(package)

    # ── New plans ───────────────────────────────────────────────────────

    def _plan(self) -> None:
        packages = self._stock.by_deadline()
        moves = sum(1 for p in packages if p.state in (State.PLANNED, State.ASSIGNED))
        most = self._most_moves()
        for package in packages:
            if moves >= most:
                return
            if package.state is not State.WAITING or package.settles_at > self._clock.now:
                continue
            if self._stock.can_be_collected(package):
                continue
            zone, cell = self._destination(package)
            if zone is not Zone.EXPORT and self.urgent(package) and self._make_room(package):
                zone, cell = self._destination(package)
            if cell is not None:
                self._stock.plan(package, zone, cell)
                moves += 1

    def _most_moves(self) -> int:
        """A few moves for each robot that can work, so that the plans stay fresh."""
        slow_level = self._power.policy.slow_level
        able = sum(1 for r in self._fleet.staying if r.charger is None and r.battery >= slow_level)
        return max(int(able * self._settings.moves_per_robot), self._settings.least_moves)

    def _destination(self, package: Package) -> tuple[Zone, Cell | None]:
        """The zone and cell for *package*.  The cell is None if there is no room for it."""
        choices = [Zone.STORAGE, Zone.EXPORT]
        if self.urgent(package):
            choices.reverse()
        stands_in_storage = (
            package.state is not State.CARRIED and self._stock.zone_of(package) is Zone.STORAGE
        )
        if stands_in_storage:
            choices.remove(Zone.STORAGE)
        for zone in choices:
            free = self._stock.free_cells(zone)
            if free.any():
                cells = self._floor.areas == zone
                return zone, self._placing(free, cells, package.cell, self._draw)
        return Zone.NONE, None

    def _make_room(self, package: Package) -> bool:
        """Export is full: take the cell promised to the package with the most time left.

        That package goes to storage instead, even when a robot already has it.
        """
        holders = [
            p
            for p in self._stock
            if p.target_zone is Zone.EXPORT and p.deadline > package.deadline and not self.urgent(p)
        ]
        for holder in sorted(holders, key=lambda p: (p.deadline, p.number), reverse=True):
            if holder.state is State.PLANNED:
                self._stock.cancel(holder)
                return True
            stored = holder.state is State.ASSIGNED and (
                self._stock.zone_of(holder) is Zone.STORAGE
            )
            if stored:
                self._drop_plan(holder)
                return True
            free = self._stock.free_cells(Zone.STORAGE)
            if free.any():
                cells = self._floor.areas == Zone.STORAGE
                cell = self._placing(free, cells, holder.cell, self._draw)
                self._stock.retarget(holder, Zone.STORAGE, cell)
                return True
        return False
