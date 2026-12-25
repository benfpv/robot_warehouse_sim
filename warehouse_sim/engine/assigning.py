"""Choosing which robot fetches which package.

A method only proposes: it gets the packages that need a robot, the most urgent
first, the robots that are free, a check of whether a robot can do a job, and the
settings for planning.  It returns pairs.  ``Dispatcher`` makes sure that each pair
is possible.
"""

from collections.abc import Callable, Iterable

from warehouse_sim.engine.floor import steps
from warehouse_sim.engine.packages import Package, State, Stock
from warehouse_sim.engine.power import Power
from warehouse_sim.engine.robots import Fleet, Robot
from warehouse_sim.settings import Planning

Check = Callable[[Robot, Package], bool]
Pairs = Iterable[tuple[Package, Robot]]
Assigning = Callable[[list[Package], list[Robot], Check, Planning], Pairs]


def _weighed(packages: list[Package], robots: list[Robot], can: Check, settings: Planning) -> Pairs:
    """The trip to a package is weighed against its deadline.

    This holds for late packages as well.  They keep getting ahead of those that come in
    later, so none is left behind for good.
    """
    return _cheapest(packages, robots, can, settings.detour_per_second)


def _shortest(
    packages: list[Package], robots: list[Robot], can: Check, settings: Planning
) -> Pairs:
    """The shortest way from a robot to a package first, however urgent the package is."""
    return _cheapest(packages, robots, can, 0.0)


def _cheapest(packages: list[Package], robots: list[Robot], can: Check, per_second: float) -> Pairs:
    """The pair with the lowest cost first: the cells to the package, and *per_second* cells for
    each second until its deadline.  Only differences count, so it does not matter from when."""
    pairs = sorted(
        (steps(robot.cell, package.cell) + per_second * package.deadline, i, j)
        for i, package in enumerate(packages)
        for j, robot in enumerate(robots)
        if can(robot, package)
    )
    given, sent = set(), set()
    for _, i, j in pairs:
        if i not in given and j not in sent:
            given.add(i)
            sent.add(j)
            yield packages[i], robots[j]


def _nearest(packages: list[Package], robots: list[Robot], can: Check, settings: Planning) -> Pairs:
    """The most urgent package gets the robot nearest to it, then the next one."""
    free = list(robots)
    for package in packages:
        able = [r for r in free if can(r, package)]
        if able:
            robot = min(able, key=lambda r: steps(r.cell, package.cell))
            free.remove(robot)
            yield package, robot


def _any(packages: list[Package], robots: list[Robot], can: Check, settings: Planning) -> Pairs:
    """The most urgent package gets the first robot that is free, wherever it is."""
    free = list(robots)
    for package in packages:
        robot = next((r for r in free if can(r, package)), None)
        if robot is not None:
            free.remove(robot)
            yield package, robot


ASSIGNING: dict[str, Assigning] = {
    "weighed": _weighed,
    "nearest": _nearest,
    "shortest": _shortest,
    "any": _any,
}


class Dispatcher:
    """Sends robots for planned packages, as the chosen method proposes."""

    def __init__(
        self, settings: Planning, method: Assigning, stock: Stock, fleet: Fleet, power: Power
    ):
        self._settings, self._method = settings, method
        self._stock, self._fleet, self._power = stock, fleet, power

    def use(self, method: Assigning) -> None:
        self._method = method

    def update(self) -> None:
        packages = [p for p in self._stock.by_deadline() if p.state is State.PLANNED]
        free = [r for r in self._fleet if r.unoccupied]
        for robot in free:
            robot.short_of_power = False
        if not packages or not free:
            return
        robots = [r for r in free if r.battery >= self._power.policy.slow_level]
        able = self._power.can_deliver(robots, packages)

        def can(robot: Robot, package: Package) -> bool:
            return package in able.get(robot, ())

        for package, robot in list(self._method(packages, robots, can, self._settings)):
            if package.state is State.PLANNED and robot.unoccupied and can(robot, package):
                self._stock.assign(package, robot)
                robot.parking = None
        left = {package for package in packages if package.state is State.PLANNED}
        for robot in free:
            if left and robot.package is None:
                robot.short_of_power = left.isdisjoint(able.get(robot, ()))
