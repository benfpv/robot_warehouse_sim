"""Finding a way across the floor, with A* in eight directions."""

import heapq
import math
from collections.abc import Set
from dataclasses import dataclass

import numpy as np

from warehouse_sim.engine.floor import WAYS, Cell, Floor, Mask, cells_of
from warehouse_sim.engine.limits import SURFACE_SPEED
from warehouse_sim.engine.obstacles import Obstacles

_DIAGONAL = math.sqrt(2.0)
_LOOK_AGAIN = 1.0  # seconds after which the traffic is looked at again

_STANDING = len(WAYS)  # has not come to a cell in any of these ways
_STATES = len(WAYS) + 1


class CostGrid:
    """What it costs to enter each cell: *times* the length of the step, plus *extra*.

    A cell that costs infinity is closed, except as the goal.
    """

    def __init__(self, times: np.ndarray, extra: np.ndarray | None = None):
        self._row = times.shape[1] + 2  # one closed cell around it saves checking for the edge
        self._times = np.pad(times, 1, constant_values=math.inf).ravel().tolist()
        self._open_times = self._times.copy()  # as long as nothing is closed
        self._closed = np.zeros(times.shape, dtype=bool)
        extra = np.zeros(times.shape) if extra is None else extra
        self._extra = np.pad(extra, 1).ravel().tolist()
        self._cheapest = float(min(times.min(), 1.0))
        steps = [
            (dy * self._row + dx, way, _DIAGONAL if dx and dy else 1.0)
            for way, (dx, dy) in enumerate(WAYS)
        ]
        # Where a robot can go on to, by the way it came.  Never more than 90 degrees aside: that
        # would take it to a cell beside the one it came from, and it can go there directly.
        self._onward = [
            [steps[(way + aside) % 8] for aside in (0, 1, -1, 2, -2)] for way in range(8)
        ]
        self._onward.append(steps)  # from a standstill, any way

    def _index(self, cell: Cell) -> int:
        return (cell[1] + 1) * self._row + cell[0] + 1

    def close(self, cells: Mask) -> None:
        """Have these *cells* closed, and no others.  Only those that change take time."""
        for x, y in cells_of(cells != self._closed):
            here = self._index((x, y))
            self._times[here] = math.inf if cells[y, x] else self._open_times[here]
        self._closed = cells

    def find(
        self,
        start: Cell,
        goal: Cell,
        turn: float,
        others: Set[Cell] = frozenset(),
        occupied: float = 0.0,
    ) -> list[Cell]:
        """The cells from *start*, left out, to *goal*, or none if there is no way.

        Each change of direction costs *turn*, and each cell in *others* costs *occupied* on
        top.  It is the cheapest way there is.  For that, a cell is looked at once for each way
        of coming to it: the cheapest one can be the wrong one, if it needs a turn to go on.
        """
        if start == goal:
            return []
        times, extra, row, cheapest = self._times, self._extra, self._row, self._cheapest
        last, goal_x, goal_y = self._index(goal), goal[0] + 1, goal[1] + 1
        taken = {self._index(cell) for cell in others}

        # A state is a cell and the way a robot came to it
        first = self._index(start) * _STATES + _STANDING
        best = {first: 0.0}
        came_from: dict[int, int] = {}
        lowest = [math.inf] * len(times)  # of all states of a cell
        order = 0  # settles equal costs the same way in every run
        queue = [(0.0, order, 0.0, first)]
        while queue:
            _, _, so_far, state = heapq.heappop(queue)
            here, came_by = divmod(state, _STATES)
            if here == last:
                return self._traced(came_from, state)
            if so_far > best[state] or so_far > lowest[here] + turn:
                continue  # a cheaper way has been found since
            turned = 0.0 if came_by == _STANDING else turn
            for offset, way, length in self._onward[came_by]:
                there = here + offset
                factor = times[there]
                if factor == math.inf:
                    if there != last:
                        continue
                    factor = 1.0
                cost = so_far + length * factor + extra[there]
                if there in taken:
                    cost += occupied
                if way != came_by:
                    cost += turned
                low = lowest[there]
                if cost >= low + turn:
                    continue  # coming the cheapest way and turning there is as good
                onward = there * _STATES + way
                if cost >= best.get(onward, math.inf):
                    continue
                best[onward], came_from[onward] = cost, state
                if cost < low:
                    lowest[there] = cost
                away_x, away_y = abs(there % row - goal_x), abs(there // row - goal_y)
                short, long = (away_x, away_y) if away_x < away_y else (away_y, away_x)
                order += 1
                estimate = (long + (_DIAGONAL - 1.0) * short) * cheapest
                heapq.heappush(queue, (cost + estimate, order, cost, onward))
        return []

    def _traced(self, came_from: dict[int, int], state: int) -> list[Cell]:
        route = []
        while state in came_from:
            cell = state // _STATES
            route.append((cell % self._row - 1, cell // self._row - 1))
            state = came_from[state]
        route.reverse()
        return route


@dataclass(frozen=True)
class Costs:
    """What a robot's route is charged for, besides its length."""

    surface: tuple[float, ...]  # times the length, for each ``Surface``
    occupied: float  # for a cell with another robot on it
    traffic: float  # for the busiest cells, and less for quieter ones
    turn: float  # for each change of direction


_DRIVING_TIME = tuple(1.0 / speed for speed in SURFACE_SPEED)

ROUTES: dict[str, Costs] = {
    # The quickest way: each cell costs the time it takes to drive through it
    "fastest": Costs(_DRIVING_TIME, occupied=4.0, traffic=1.0, turn=0.5),
    # The quickest way with few turns.  With a higher price for them it begins to lose time
    "smooth": Costs(_DRIVING_TIME, occupied=4.0, traffic=1.0, turn=2.0),
    # Prefers roads, the more so the higher their tier, and stays out of heavy traffic
    "roads": Costs((1.6, 1.6, 1.1, 0.7, 0.6), occupied=4.0, traffic=1.5, turn=0.1),
    # The shortest way around the other robots
    "shortest": Costs((1.0, 1.0, 1.0, 1.0, 1.0), occupied=4.0, traffic=0.0, turn=0.1),
}


class RouteFinder:
    """Finds routes for robots over *floor*, around *obstacles*."""

    def __init__(self, floor: Floor, obstacles: Obstacles, costs: Costs):
        self._floor, self._obstacles = floor, obstacles
        self._costs = costs
        self._grid: CostGrid | None = None
        self._prices: np.ndarray | None = None  # of driving one cell, for each open cell
        self._made_for: tuple | None = None

    def use(self, costs: Costs) -> None:
        self._costs = costs

    def find(
        self, start: Cell, goal: Cell, others: Set[Cell], traffic: np.ndarray, now: float
    ) -> list[Cell]:
        """The cells from *start*, left out, to *goal*, or none if there is no way.

        *others* are the cells of the other robots, *traffic* is how busy each cell
        has been lately, *now* is the simulated time.
        """
        self._look_at(traffic, now)
        self._grid.close(self._obstacles.cells)
        return self._grid.find(start, goal, self._costs.turn, others, self._costs.occupied)

    def prices(
        self, start: Cell, goal: Cell, others: Set[Cell], traffic: np.ndarray, now: float
    ) -> tuple[np.ndarray, float]:
        """What a cell of driving costs in each cell for a robot on its way from *start* to
        *goal*, and what a turn costs.  Closed cells cost infinity, except for those two."""
        self._look_at(traffic, now)
        prices = self._prices.copy()
        prices[self._obstacles.cells] = math.inf
        for x, y in others:
            prices[y, x] += self._costs.occupied
        for x, y in (start, goal):
            if math.isinf(prices[y, x]):
                prices[y, x] = 1.0
        return prices, self._costs.turn

    def _look_at(self, traffic: np.ndarray, now: float) -> None:
        """Work out what each cell costs when nothing is in the way, if that may have changed."""
        made_for = self._floor.version, int(now / _LOOK_AGAIN), self._costs
        if made_for == self._made_for:
            return
        self._made_for = made_for
        times = np.array(self._costs.surface)[self._floor.surfaces]
        extra = np.zeros(times.shape)
        if self._costs.traffic > 0 and traffic.max() > 0:
            most = np.percentile(traffic[traffic > 0], 95)
            extra = np.minimum(traffic / most, 1.0) * self._costs.traffic
        self._grid, self._prices = CostGrid(times, extra), times + extra
