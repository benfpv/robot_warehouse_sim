"""How robots move: along their route, at most one cell a tick, never two in one cell."""

import math

from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import SURFACE_SPEED, Cell, Floor, steps
from warehouse_sim.engine.power import Power
from warehouse_sim.engine.roads import RoadNetwork
from warehouse_sim.engine.robots import Activity, Fleet, Robot
from warehouse_sim.engine.routes import RouteFinder
from warehouse_sim.engine.tally import Tally

# Share of its top speed for the cell where it turns, by how sharp the turn is
_TURNS = ((120.0, 0.20), (90.0, 0.28), (60.0, 0.40), (25.0, 0.52))

_SLOWEST_WHEN_EMPTY = 0.25  # share of its top speed left with an empty battery
_NEAR_GOAL = 3  # cells from its goal at which a robot goes at half speed

# Ticks a robot is blocked before it ...
_ASK_AFTER = 4  # ... asks an idle robot to move
_REROUTE_AFTER = 8  # ... looks for another route, and again every time as many have passed
_GO_AROUND_AFTER = 16  # ... steps around what blocks it
_CORNERED_AFTER = 16  # ... goes first from then on, if it had to give way and could not
_REROUTE_WAIT = 6  # ticks between two searches

_DIRECTIONS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))


def turn_share(before: Cell, at: Cell, after: Cell) -> float:
    """Share of its top speed a robot can have at *at*, on its way from *before* to *after*."""
    in_x, in_y = at[0] - before[0], at[1] - before[1]
    out_x, out_y = after[0] - at[0], after[1] - at[1]
    length = math.hypot(in_x, in_y) * math.hypot(out_x, out_y)
    if length == 0:
        return 1.0
    cosine = (in_x * out_x + in_y * out_y) / length
    angle = math.degrees(math.acos(max(-1.0, min(1.0, cosine))))
    return next((share for sharpest, share in _TURNS if angle >= sharpest - 1e-6), 1.0)


class Motion:
    def __init__(
        self,
        floor: Floor,
        fleet: Fleet,
        roads: RoadNetwork,
        routes: RouteFinder,
        power: Power,
        clock: Clock,
        tally: Tally,
    ):
        self._floor, self._fleet, self._roads = floor, fleet, roads
        self._routes, self._power = routes, power
        self._clock, self._tally = clock, tally

    def update(self) -> None:
        for robot in self._fleet:
            self._move(robot)

    def _move(self, robot: Robot) -> None:
        robot.reroute_wait = max(0, robot.reroute_wait - 1)
        if robot.pause > 0:
            robot.pause -= 1
            return
        goal = robot.goal
        if goal != robot.route_goal:
            self._set_out(robot, goal)
        if goal is None or robot.cell == goal:
            self._come_to_rest(robot)
            return
        if not robot.route and robot.reroute_wait == 0:
            self._reroute(robot)
        if not robot.route:
            self._come_to_rest(robot)  # no way there for now
            return
        self._drive(robot, robot.route[0])

    # ── Routes ──────────────────────────────────────────────────────────

    def _set_out(self, robot: Robot, goal: Cell | None) -> None:
        """A new goal: forget the old route, and begin a new trip."""
        robot.route_goal, robot.route = goal, []
        robot.trip_from, robot.trip_battery = robot.cell, robot.battery
        robot.blocked = robot.reroute_wait = 0
        robot.hemmed_in = False
        robot.progress = 0.0

    def _reroute(self, robot: Robot) -> None:
        others = self._fleet.cells() - {robot.cell}
        robot.route = self._routes.find(
            robot.cell, robot.route_goal, others, self._roads.recent, self._clock.now
        )
        robot.reroute_wait = _REROUTE_WAIT
        self._tally.searches += 1

    # ── Driving ─────────────────────────────────────────────────────────

    def _come_to_rest(self, robot: Robot) -> None:
        robot.progress = 0.0
        robot.blocked, robot.hemmed_in = 0, False
        robot.velocity = max(0.0, robot.velocity - self._change_of_speed(robot))
        if robot.velocity < 1e-9:
            robot.velocity = 0.0

    def _drive(self, robot: Robot, ahead: Cell) -> None:
        wanted, change = self._wanted_speed(robot), self._change_of_speed(robot)
        if robot.velocity < wanted:
            slowest = robot.type.min_speed * self._clock.tick_length
            robot.velocity = min(wanted, max(robot.velocity + change, min(slowest, wanted)))
        else:
            robot.velocity = max(wanted, robot.velocity - change)
        robot.heading = ahead[0] - robot.cell[0], ahead[1] - robot.cell[1]
        length = math.hypot(*robot.heading)
        robot.progress += robot.velocity
        if robot.progress < length:
            return
        other = self._fleet.at(ahead)
        if other is None and self._floor.chargers[ahead[1], ahead[0]] and ahead != robot.goal:
            robot.route = []  # a charger has been placed in its way
        elif other is None:
            self._step(robot, ahead, length)
            robot.route.pop(0)
        else:
            self._wait_for(robot, other, length)

    def _change_of_speed(self, robot: Robot) -> float:
        """Most a robot's speed changes in one tick, in cells per tick."""
        return robot.type.acceleration * self._clock.tick_length**2

    def _wanted_speed(self, robot: Robot) -> float:
        """The speed *robot* should have here, in cells per tick."""
        kind, (x, y) = robot.type, robot.cell
        share = SURFACE_SPEED[self._floor.surfaces[y, x]]
        if len(robot.route) > 1:
            share = min(share, turn_share(robot.cell, robot.route[0], robot.route[1]))
        if robot.carrying:
            share *= kind.loaded_speed
        slow_level = self._power.policy.slow_level
        if robot.battery < slow_level:
            left = robot.battery / slow_level
            share = min(share, _SLOWEST_WHEN_EMPTY + (1.0 - _SLOWEST_WHEN_EMPTY) * left)
        speed = kind.max_speed * share
        distance = steps(robot.cell, robot.route_goal)
        if distance <= 1:
            speed = min(speed, kind.min_speed)
        elif distance <= _NEAR_GOAL:
            speed = min(speed, kind.max_speed * 0.5)
        return speed * self._clock.tick_length

    def _step(self, robot: Robot, cell: Cell, length: float) -> None:
        self._fleet.move(robot, cell)
        self._tally.distance += length
        robot.progress = max(0.0, robot.progress - length)
        robot.blocked, robot.hemmed_in = 0, False

    # ── Other robots in the way ─────────────────────────────────────────

    def _wait_for(self, robot: Robot, other: Robot, length: float) -> None:
        """The cell ahead is taken: stand still in front of it, and try to get past."""
        robot.progress = length
        robot.velocity = robot.type.min_speed * self._clock.tick_length
        robot.blocked += 1
        if robot.blocked >= _ASK_AFTER:
            self._ask_to_move(other.cell)
        head_on = other.route and other.route[0] == robot.cell
        # Always the same one of two gives way, and a queue behind it with it, or nobody would
        # get through a passage one cell wide.  Only when it could not, as at the end of a dead
        # end, it goes first from then on.
        gives_way = self._rank(robot) < self._rank(other) if head_on else other.hemmed_in
        if gives_way and self._give_way(robot):
            return
        robot.hemmed_in = gives_way
        if gives_way and robot.blocked >= _CORNERED_AFTER:
            robot.cornered_at = self._clock.now
        if robot.blocked >= _GO_AROUND_AFTER and self._go_around(robot):
            return
        if robot.blocked % _REROUTE_AFTER == 0 and robot.reroute_wait == 0:
            self._reroute(robot)

    @staticmethod
    def _rank(robot: Robot) -> tuple[float, int]:
        """Of two robots that meet head-on, the one with the higher rank goes first."""
        return robot.cornered_at, robot.number

    def _ask_to_move(self, cell: Cell) -> None:
        """If an idle robot stands on *cell*, tell it that it is in the way."""
        robot = self._fleet.at(cell)
        if robot is not None and robot.activity is Activity.IDLE:
            robot.asked_to_move = True

    def _give_way(self, robot: Robot) -> bool:
        """Step to the side, or else back.  Going back, it keeps its route: with a new one it
        could turn round for ever between two others."""
        cell, route, (ahead_x, ahead_y) = robot.cell, robot.route, robot.heading

        def forward(direction: tuple[int, int]) -> int:
            return direction[0] * ahead_x + direction[1] * ahead_y

        away = sorted((d for d in _DIRECTIONS if forward(d) <= 0), key=forward, reverse=True)
        if not self._step_aside(robot, away):
            for dx, dy in away:
                self._ask_to_move((cell[0] + dx, cell[1] + dy))
            return False
        if forward(robot.heading) < 0:
            robot.route = [cell, *route]
        return True

    def _step_aside(self, robot: Robot, directions) -> bool:
        """Move to the first free cell in one of *directions*, and find a new route from there."""
        for dx, dy in directions:
            cell = robot.cell[0] + dx, robot.cell[1] + dy
            if self._is_open(cell):
                robot.heading = dx, dy
                self._step(robot, cell, math.hypot(dx, dy))
                robot.progress = 0.0
                robot.route = []
                return True
        return False

    def _go_around(self, robot: Robot) -> bool:
        """Step to a free cell beside the one after the next, or, blocked for long, any free one."""
        if len(robot.route) > 1:
            x, y = robot.cell
            beyond = robot.route[1]
            closer = [d for d in _DIRECTIONS if steps((x + d[0], y + d[1]), beyond) <= 1]
            if self._step_aside(robot, closer):
                return True
        if robot.blocked < 2 * _GO_AROUND_AFTER:
            return False
        first = robot.number % len(_DIRECTIONS)  # robots in a knot try different ways first
        return self._step_aside(robot, _DIRECTIONS[first:] + _DIRECTIONS[:first])

    def _is_open(self, cell: Cell) -> bool:
        return (
            cell in self._floor
            and not self._floor.chargers[cell[1], cell[0]]
            and self._fleet.at(cell) is None
        )
