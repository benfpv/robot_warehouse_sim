"""Moving the robots, in one of several ways.

Which way a robot goes is up to ``Navigator``, what is in its way to ``Obstacles``, how fast it
goes to ``Limits``, and who goes first where robots meet to ``RightOfWay``.  A way of driving
follows the route within those.
"""

from collections.abc import Callable
from typing import Protocol

from warehouse_sim.engine.by_cells import ByCells
from warehouse_sim.engine.by_curves import ByCurves
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Spot
from warehouse_sim.engine.limits import Limits
from warehouse_sim.engine.navigation import Navigator
from warehouse_sim.engine.obstacles import Obstacles
from warehouse_sim.engine.robots import Fleet, Robot
from warehouse_sim.engine.tally import Tally


class Driving(Protocol):
    def drive(self, robot: Robot) -> None:
        """Move *robot* on by one tick."""

    def ahead(self, robot: Robot) -> tuple[list[Spot], list[float]]:
        """The line *robot* is going to drive, from where it is, and the share of its top speed
        it can have on each stretch of it."""


Parts = tuple[Obstacles, Fleet, Navigator, Limits, Clock, Tally]

DRIVING: dict[str, Callable[..., Driving]] = {"cells": ByCells, "curves": ByCurves}


class Motion:
    """Moves every robot, in the way that is chosen."""

    def __init__(self, driving: Callable[..., Driving], *parts: Parts):
        self._parts = parts
        self._fleet = parts[1]
        self._driving = driving(*parts)

    def use(self, driving: Callable[..., Driving]) -> None:
        """Drive in another way from now on.  Every robot begins it from the middle of a cell."""
        self._driving = driving(*self._parts)
        for robot in self._fleet:
            self._fleet.let_go(robot)  # some cells are promised to others next
        for robot in self._fleet:
            self._fleet.move(robot, robot.cell)
            robot.velocity = 0.0
            robot.set_out(robot.goal)

    def update(self) -> None:
        for robot in self._fleet:
            if robot.pause > 0:
                robot.pause -= 1
            else:
                self._driving.drive(robot)

    def ahead(self, robot: Robot) -> tuple[list[Spot], list[float]]:
        """The line *robot* is going to drive, and how fast it can be there."""
        return self._driving.ahead(robot)
