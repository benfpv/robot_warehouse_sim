"""Where each robot is drawn between two ticks.

A robot that drives in curves is drawn where it is.  One that drives from cell to cell moves a
whole cell at once, when it has driven the length of the step.  Here the same driving takes it
across the cell it is in, so it has just arrived when it leaves for the next one, and one that
waits is drawn in its own cell.  Only the drawing uses this: every figure goes by the cell a
robot is in.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass

from warehouse_sim.engine.floor import Cell, Spot
from warehouse_sim.engine.robots import Robot


@dataclass
class _Glide:
    left: Cell  # the cell it came from
    cell: Cell  # the one it is in
    share: float  # of the way between them
    spot: Spot  # where it is
    before: Spot  # where it was a tick earlier


class Glides:
    """Follows every robot, a tick at a time."""

    def __init__(self) -> None:
        self._glides: dict[int, _Glide] = {}

    def update(self, robots: Iterable[Robot], tick_length: float) -> None:
        """To be called after each tick."""
        earlier, self._glides = self._glides, {}
        for robot in robots:
            cell = robot.cell
            glide = earlier.get(robot.number) or _Glide(cell, cell, 1.0, cell, cell)
            glide.before = glide.spot
            if cell != glide.cell:
                glide.left, glide.cell, glide.share = glide.cell, cell, 0.0
            glide.share = min(max(glide.share, _driven(robot, glide, tick_length)), 1.0)
            in_curves = robot.path is not None
            glide.spot = robot.position if in_curves else _between(glide.left, cell, glide.share)
            self._glides[robot.number] = glide

    def spots(self, robots: Iterable[Robot], since_tick: float) -> dict[int, Spot]:
        """Where to draw each robot, by its number, *since_tick* of a tick after the last one.

        A robot that was moved without a tick is drawn in its cell.
        """
        spots: dict[int, Spot] = {}
        for robot in robots:
            glide = self._glides.get(robot.number)
            known = glide is not None and glide.cell == robot.cell
            spots[robot.number] = (
                _between(glide.before, glide.spot, since_tick) if known else robot.cell
            )
        return spots


def _driven(robot: Robot, glide: _Glide, tick_length: float) -> float:
    """The share of the way it should have made by now."""
    if robot.route:
        return robot.progress / math.dist(robot.cell, robot.route[0])
    # It has nowhere to go on to, so it finishes the way as slowly as it drives before a stop
    step = math.dist(glide.left, glide.cell) or 1.0
    return glide.share + robot.type.min_speed * tick_length / step


def _between(start: Spot, end: Spot, share: float) -> Spot:
    return start[0] + (end[0] - start[0]) * share, start[1] + (end[1] - start[1]) * share
