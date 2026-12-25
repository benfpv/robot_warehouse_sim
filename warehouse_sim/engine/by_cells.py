"""Driving from cell to cell, at most one a tick."""

import math

from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Cell, Spot
from warehouse_sim.engine.limits import Limits
from warehouse_sim.engine.navigation import Navigator
from warehouse_sim.engine.obstacles import Obstacles
from warehouse_sim.engine.right_of_way import Aside, RightOfWay
from warehouse_sim.engine.robots import Fleet, Robot
from warehouse_sim.engine.tally import Tally


class ByCells:
    """A robot is always in the middle of a cell, and in the next one at the end of a step."""

    def __init__(
        self,
        obstacles: Obstacles,
        fleet: Fleet,
        navigator: Navigator,
        limits: Limits,
        clock: Clock,
        tally: Tally,
    ):
        self._obstacles, self._navigator, self._limits = obstacles, navigator, limits
        self._fleet, self._tally = fleet, tally
        self._right_of_way = RightOfWay(obstacles, fleet, clock)

    def ahead(self, robot: Robot) -> tuple[list[Spot], list[float]]:
        way = [robot.cell, *robot.route]
        return way, [self._limits.step_share(*way[i : i + 3]) for i in range(len(way) - 1)]

    def drive(self, robot: Robot) -> None:
        ahead = self._next_cell(robot)
        if ahead is None:
            self._come_to_rest(robot)
        else:
            self._drive_to(robot, ahead)

    def _next_cell(self, robot: Robot) -> Cell | None:
        """Where *robot* goes next.  None if it is where it should be, or there is no way now."""
        self._navigator.has_new_goal(robot)
        if robot.goal is None or robot.cell == robot.goal:
            return None
        if not robot.route:
            self._navigator.search(robot, robot.cell)
        return robot.route[0] if robot.route else None

    def _come_to_rest(self, robot: Robot) -> None:
        robot.progress = 0.0
        robot.no_longer_blocked()
        robot.velocity = max(0.0, robot.velocity - self._limits.braking(robot))
        if robot.velocity < 1e-9:
            robot.velocity = 0.0

    def _drive_to(self, robot: Robot, ahead: Cell) -> None:
        """One tick closer to *ahead*, and into it at the end of the step."""
        robot.velocity = self._new_speed(robot)
        self._head(robot, ahead)
        length = math.hypot(*robot.heading)
        robot.progress += robot.velocity
        if robot.progress < length:
            return
        others = self._right_of_way.holders(robot, (ahead,))
        if others:
            self._wait_for(robot, others, length)
        elif self._obstacles.block(robot, ahead):
            robot.route = []
        else:
            self._step(robot, ahead, length)
            robot.route.pop(0)

    def _new_speed(self, robot: Robot) -> float:
        """As close to the speed it should have as it can get in a tick."""
        speed, wanted, limits = robot.velocity, self._limits.speed(robot), self._limits
        if speed >= wanted:
            return max(wanted, speed - limits.braking(robot))
        return min(wanted, max(speed + limits.speeding_up(robot), limits.slowest(robot)))

    def _head(self, robot: Robot, cell: Cell) -> None:
        """Point *robot* to *cell*, beside its own.  The first way it faces is not a turn."""
        heading = cell[0] - robot.cell[0], cell[1] - robot.cell[1]
        if heading != robot.heading:
            self._tally.turns += robot.heading != (0, 0)
            robot.heading = heading

    def _step(self, robot: Robot, cell: Cell, length: float) -> None:
        self._fleet.move(robot, cell)
        self._tally.distance += length
        robot.progress = max(0.0, robot.progress - length)
        robot.no_longer_blocked()

    def _wait_for(self, robot: Robot, others: list[Robot], length: float) -> None:
        """Stand still in front of *others*, and try to get past."""
        robot.progress, robot.velocity = length, self._limits.slowest(robot)
        aside = self._right_of_way.settle(robot, others)
        if aside is not None:
            self._step_aside(robot, aside)
        elif self._navigator.should_look_around(robot):
            self._navigator.search(robot, robot.cell)

    def _step_aside(self, robot: Robot, aside: Aside) -> None:
        self._head(robot, aside.cell)
        self._step(robot, aside.cell, math.hypot(*robot.heading))
        robot.progress = 0.0
        robot.route = aside.route
