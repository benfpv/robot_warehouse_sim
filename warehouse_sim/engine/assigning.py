"""Choosing which robot fetches which package.

A method only proposes: it gets the packages that need a robot, the most urgent
first, the robots that are free, and a check of whether a robot can do a job.  It
returns pairs.  ``Dispatcher`` makes sure that each pair is possible.
"""

from collections.abc import Callable, Iterable

from warehouse_sim.engine.floor import steps
from warehouse_sim.engine.packages import Package, State, Stock
from warehouse_sim.engine.power import Power
from warehouse_sim.engine.robots import Fleet, Robot

Check = Callable[[Robot, Package], bool]
Pairs = Iterable[tuple[Package, Robot]]
Assigning = Callable[[list[Package], list[Robot], Check], Pairs]


def _nearest(packages: list[Package], robots: list[Robot], can: Check) -> Pairs:
    """The most urgent package gets the robot nearest to it, then the next one."""
    free = list(robots)
    for package in packages:
        able = [r for r in free if can(r, package)]
        if able:
            robot = min(able, key=lambda r: steps(r.cell, package.cell))
            free.remove(robot)
            yield package, robot


def _shortest(packages: list[Package], robots: list[Robot], can: Check) -> Pairs:
    """The shortest way from a robot to a package first, however urgent the package is."""
    free, open_packages = list(robots), list(packages)
    while free and open_packages:
        pairs = [(p, r) for p in open_packages for r in free if can(r, p)]
        if not pairs:
            return
        package, robot = min(pairs, key=lambda pair: steps(pair[0].cell, pair[1].cell))
        open_packages.remove(package)
        free.remove(robot)
        yield package, robot


def _any(packages: list[Package], robots: list[Robot], can: Check) -> Pairs:
    """The most urgent package gets the first robot that is free, wherever it is."""
    free = list(robots)
    for package in packages:
        robot = next((r for r in free if can(r, package)), None)
        if robot is not None:
            free.remove(robot)
            yield package, robot


ASSIGNING: dict[str, Assigning] = {"nearest": _nearest, "shortest": _shortest, "any": _any}


class Dispatcher:
    """Sends robots for planned packages, as the chosen method proposes."""

    def __init__(self, method: Assigning, stock: Stock, fleet: Fleet, power: Power):
        self._method = method
        self._stock, self._fleet, self._power = stock, fleet, power

    def use(self, method: Assigning) -> None:
        self._method = method

    def update(self) -> None:
        packages = [p for p in self._stock.by_deadline() if p.state is State.PLANNED]
        robots = [r for r in self._fleet if self._free(r)]
        for robot in robots:
            robot.short_of_power = False
        if not packages or not robots:
            return
        for package, robot in list(self._method(packages, robots, self._power.can_deliver)):
            if self._possible(package, robot):
                self._stock.assign(package, robot)
                robot.parking = None
        left = [p for p in packages if p.state is State.PLANNED]
        for robot in robots:
            if left and robot.package is None:
                robot.short_of_power = not any(self._power.can_deliver(robot, p) for p in left)

    def _free(self, robot: Robot) -> bool:
        return robot.unoccupied and robot.battery >= self._power.policy.slow_level

    def _possible(self, package: Package, robot: Robot) -> bool:
        return (
            package.state is State.PLANNED
            and self._free(robot)
            and self._power.can_deliver(robot, package)
        )
