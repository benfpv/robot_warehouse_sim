"""Driving along a path of straight lines and curves, anywhere on the floor.

A robot has the way it needs to stop promised to it before it drives there, and each cell on it
to itself before it is over any of it.  It brakes in time for that, for every curve, and for
every slower floor ahead.
"""

import math

from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Cell, Spot
from warehouse_sim.engine.limits import Limits
from warehouse_sim.engine.navigation import Navigator
from warehouse_sim.engine.obstacles import Obstacles
from warehouse_sim.engine.paths import Path, cells_under, direct
from warehouse_sim.engine.right_of_way import Aside, InTurn
from warehouse_sim.engine.robots import Fleet, Robot
from warehouse_sim.engine.tally import Tally


class ByCurves:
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
        self._right_of_way = InTurn(obstacles, fleet, clock)

    def ahead(self, robot: Robot) -> tuple[list[Spot], list[float]]:
        path = robot.path
        if path is None or path.finished:
            return [robot.position], []
        ahead = path.places[path.at :]
        way = [robot.position, *(place.spot for place in ahead[1:])]
        return way, self._limits.shares(robot, ahead[:-1])

    def drive(self, robot: Robot) -> None:
        if robot.path is None:
            robot.path = Path(robot.cell)
        self._look_up_way(robot)
        others = self._ask_for_way(robot)
        if others:
            self._wait_for(robot, others)
        else:
            robot.no_longer_blocked()
        self._move(robot)

    # ── Its path ────────────────────────────────────────────────────────

    def _look_up_way(self, robot: Robot) -> None:
        """Make sure that its path goes to its goal, if there is a way."""
        if self._navigator.has_new_goal(robot):
            self._forget_way(robot)
        if robot.goal is not None and robot.path.end.spot != robot.goal:
            self._find_way(robot)

    def _forget_way(self, robot: Robot) -> None:
        """It goes no further than it has been promised, and on from there by another way."""
        robot.path.cut()
        robot.route = robot.path.cells_after(robot.path.at)

    def _find_way(self, robot: Robot) -> None:
        """Look for a way on to its goal, from where it can stop."""
        start = robot.path.stop.cell
        if start == robot.goal:  # it only has to get to the middle
            self._follow(robot, [robot.goal])
        elif self._navigator.search(robot, start):
            self._follow(robot, robot.route)

    def _follow(self, robot: Robot, cells: list[Cell]) -> None:
        """Go on along *cells* from where it can stop."""
        robot.path.cut()
        if cells:
            robot.path.extend(self._navigator.line(robot, cells))
        robot.route = robot.path.cells_after(robot.path.at)

    # ── The space it needs ──────────────────────────────────────────────

    def _ask_for_way(self, robot: Robot) -> list[Robot]:
        """Have as much of its path promised as it needs to stop, if it speeds up.  Gives the
        robots that are in the way."""
        path, speed = robot.path, robot.velocity + self._limits.speeding_up(robot)
        far_enough = path.driven + self._limits.room_to_stop(robot, speed)
        while path.stop.along < far_enough and path.stop is not path.end:
            upto = path.next_rest(path.promised)
            while self._stops_in_passing(path, upto):
                upto = path.next_rest(upto)
            if self._obstacles.block_way(robot, path.places[path.promised : upto + 1]):
                self._forget_way(robot)
                return []
            others = self._promise(robot, upto)
            if others:
                return others
        return []

    def _stops_in_passing(self, path: Path, upto: int) -> bool:
        """True if a robot at place *upto* is over the corner of a cell that it only passes.  The
        one that is there could not leave then."""
        return not self._passed(path, upto).isdisjoint(cells_under(path.places[upto].spot))

    def _passed(self, path: Path, upto: int) -> set[Cell]:
        """The cells where it gets past another robot on its way to place *upto*."""
        entered = {place.cell for place in path.places[path.promised : upto + 1]}
        return self._right_of_way.passed(path.needed(upto), entered)

    def _promise(self, robot: Robot, upto: int) -> list[Robot]:
        """Promise its path up to place *upto*, unless other robots are in the way: those."""
        path, spans, passed = robot.path, robot.path.needed(upto), self._passed(robot.path, upto)
        others = self._right_of_way.holders(robot, [c for c in spans if c not in passed])
        if not others:
            for cell, span in spans.items():
                self._fleet.keep(robot, cell, *span, passing=cell in passed)
            path.promised, robot.berth = upto, set(cells_under(path.places[upto].spot))
            robot.no_longer_blocked()
        return others

    # ── Driving ─────────────────────────────────────────────────────────

    def _move(self, robot: Robot) -> None:
        """One tick along its path."""
        path, before = robot.path, robot.path.driven
        not_yet = (visit.after for visit in robot.visits if not self._fleet.has_turn(visit))
        room = min(path.stop.along, min(not_yet, default=math.inf)) - before
        robot.velocity = min(self._new_speed(robot, room), room)
        self._tally.turns += path.advance(robot.velocity)
        self._tally.distance += path.driven - before
        self._fleet.let_go(robot, before=path.places[path.at].along)
        robot.position, cell = path.spot, path.places[path.at].cell
        if cell != robot.cell:
            robot.cell = cell
            robot.route = robot.route[robot.route.index(cell) + 1 :]

    def _new_speed(self, robot: Robot, room: float) -> float:
        """The most it can drive, to be slow enough wherever it has to be, and to stop within
        *room* cells."""
        path, limits = robot.path, self._limits
        here, *ahead = path.places[path.at : path.promised + 1]
        speed = min(
            robot.velocity + limits.speeding_up(robot),
            limits.speed_from(robot, here),
            limits.stopping_in(robot, room),
        )
        braking_way = limits.room_to_stop(robot, speed)
        for place in ahead:
            gap = place.along - path.driven
            if gap > braking_way:
                break
            speed = min(speed, limits.slowing_to(robot, limits.speed_from(robot, place), gap))
        return max(speed, robot.velocity - limits.braking(robot))

    # ── Other robots ────────────────────────────────────────────────────

    def _wait_for(self, robot: Robot, others: list[Robot]) -> None:
        """*robot* cannot go on from where it can stop because of *others*: try to get past."""
        path = robot.path
        here, there = path.stop, path.places[path.promised + 1]
        length = there.along - here.along
        robot.heading = (
            (there.spot[0] - here.spot[0]) / length,
            (there.spot[1] - here.spot[1]) / length,
        )
        aside = self._right_of_way.settle(robot, others)
        if aside is not None:
            self._step_aside(robot, aside)
        elif self._navigator.should_look_around(robot):
            self._find_way(robot)

    def _step_aside(self, robot: Robot, aside: Aside) -> None:
        path = robot.path
        path.cut()
        path.extend(direct(path.end, path.heading, [aside.cell]))
        self._promise(robot, len(path.places) - 1)
        self._follow(robot, aside.route)
