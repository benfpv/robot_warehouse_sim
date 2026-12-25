"""Which way each robot goes: the route it follows, and when it looks for another one."""

from collections.abc import Iterable

from warehouse_sim.engine import paths
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Cell
from warehouse_sim.engine.limits import Limits
from warehouse_sim.engine.paths import Place
from warehouse_sim.engine.roads import RoadNetwork
from warehouse_sim.engine.robots import Fleet, Robot
from warehouse_sim.engine.routes import RouteFinder
from warehouse_sim.engine.tally import Tally

_BETWEEN_SEARCHES = 6  # ticks
_WHILE_BLOCKED = 8  # ticks a robot is blocked before each search for a way around


class Navigator:
    def __init__(
        self,
        fleet: Fleet,
        roads: RoadNetwork,
        routes: RouteFinder,
        limits: Limits,
        clock: Clock,
        tally: Tally,
    ):
        self._fleet, self._roads = fleet, roads
        self._routes, self._limits = routes, limits
        self._clock, self._tally = clock, tally

    def has_new_goal(self, robot: Robot) -> bool:
        """True if *robot* has been sent elsewhere.  Its old route is forgotten then."""
        if robot.goal == robot.route_goal:
            return False
        robot.set_out(robot.goal)
        return True

    def search(self, robot: Robot, start: Cell) -> bool:
        """Give *robot* a route from *start* to its goal, if there is a way.

        False, with the route it has, if it looked for one only just now.
        """
        if self._clock.ticks < robot.next_search:
            return False
        robot.route = self._routes.find(
            start, robot.route_goal, self._fleet.others(robot), self._roads.recent, self._clock.now
        )
        robot.next_search = self._clock.ticks + _BETWEEN_SEARCHES
        self._tally.searches += 1
        return True

    def should_look_around(self, robot: Robot) -> bool:
        """*robot* is blocked.  Now and then, another route may be better."""
        return robot.blocked % _WHILE_BLOCKED == 0

    def line(self, robot: Robot, cells: Iterable[Cell]) -> list[Place]:
        """How *robot* drives along *cells* from the end of its path: straight and in curves."""
        path, others = robot.path, self._fleet.others(robot)
        prices, turn = self._routes.prices(
            path.end.cell, robot.route_goal, others, self._roads.recent, self._clock.now
        )
        widest = self._limits.widest_curve(robot)
        return paths.shaped(path.end, path.heading, cells, prices, turn, widest)
