"""Finding a way across the floor, with A* in eight directions."""

import heapq
import math
from collections.abc import Set
from dataclasses import dataclass

import numpy as np

from warehouse_sim.engine.floor import SURFACE_SPEED, Cell, Floor

_DIAGONAL = math.sqrt(2.0)
_LOOK_AGAIN = 1.0  # seconds after which the traffic is looked at again


class CostGrid:
    """What it costs to enter each cell: *times* the length of the step, plus *extra*.

    A cell that costs infinity is closed, except as the goal.
    """

    def __init__(self, times: np.ndarray, extra: np.ndarray | None = None):
        self._row = times.shape[1] + 2  # one closed cell around it saves checking for the edge
        self._times = np.pad(times, 1, constant_values=math.inf).ravel().tolist()
        extra = np.zeros(times.shape) if extra is None else extra
        self._extra = np.pad(extra, 1).ravel().tolist()
        self._cheapest = float(min(times.min(), 1.0))
        self._offsets = [
            (dy * self._row + dx, dx, dy, _DIAGONAL if dx and dy else 1.0)
            for dx, dy in ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))
        ]

    def _index(self, cell: Cell) -> int:
        return (cell[1] + 1) * self._row + cell[0] + 1

    def find(
        self,
        start: Cell,
        goal: Cell,
        turn: float,
        sharp_turn: float,
        others: Set[Cell] = frozenset(),
        occupied: float = 0.0,
    ) -> list[Cell]:
        """The cells from *start*, left out, to *goal*, or none if there is no way.

        Each change of direction costs *turn*, or *sharp_turn* when it is more than
        90 degrees, and each cell in *others* costs *occupied* on top.
        """
        if start == goal:
            return []
        times, extra, row, cheapest = self._times, self._extra, self._row, self._cheapest
        first, last = self._index(start), self._index(goal)
        goal_x, goal_y = goal[0] + 1, goal[1] + 1
        taken = {self._index(cell) for cell in others}

        best = [math.inf] * len(times)
        best[first] = 0.0
        came_from: dict[int, int] = {}
        arrived_by: dict[int, tuple[int, int]] = {first: (0, 0)}
        done = bytearray(len(times))
        order = 0  # settles equal costs the same way in every run
        queue = [(0.0, order, first)]
        while queue:
            _, _, here = heapq.heappop(queue)
            if here == last:
                return self._traced(came_from, here)
            if done[here]:
                continue
            done[here] = 1
            so_far = best[here]
            in_x, in_y = arrived_by[here]
            for offset, dx, dy, length in self._offsets:
                there = here + offset
                if done[there]:
                    continue
                factor = times[there]
                if factor == math.inf:
                    if there != last:
                        continue
                    factor = 1.0
                cost = so_far + length * factor + extra[there]
                if there in taken:
                    cost += occupied
                if (in_x or in_y) and (dx != in_x or dy != in_y):
                    cost += turn if in_x * dx + in_y * dy >= 0 else sharp_turn
                if cost >= best[there]:
                    continue
                best[there] = cost
                came_from[there] = here
                arrived_by[there] = (dx, dy)
                away_x, away_y = abs(there % row - goal_x), abs(there // row - goal_y)
                short, long = (away_x, away_y) if away_x < away_y else (away_y, away_x)
                order += 1
                estimate = (long + (_DIAGONAL - 1.0) * short) * cheapest
                heapq.heappush(queue, (cost + estimate, order, there))
        return []

    def _traced(self, came_from: dict[int, int], here: int) -> list[Cell]:
        route = []
        while here in came_from:
            route.append((here % self._row - 1, here // self._row - 1))
            here = came_from[here]
        route.reverse()
        return route


@dataclass(frozen=True)
class Costs:
    """What a robot's route is charged for, besides its length."""

    surface: tuple[float, ...]  # times the length, for each ``Surface``
    occupied: float  # for a cell with another robot on it
    traffic: float  # for the busiest cells, and less for quieter ones
    turn: float  # for a turn of up to 90 degrees
    sharp_turn: float  # for a sharper one


ROUTES: dict[str, Costs] = {
    # The quickest way: each cell costs the time it takes to drive through it
    "fastest": Costs(
        tuple(1.0 / speed for speed in SURFACE_SPEED),
        occupied=4.0,
        traffic=1.0,
        turn=0.5,
        sharp_turn=1.5,
    ),
    # Prefers roads, the more so the higher their tier, and stays out of heavy traffic
    "roads": Costs((1.6, 1.6, 1.1, 0.7, 0.6), occupied=4.0, traffic=1.5, turn=0.1, sharp_turn=0.25),
    # The shortest way around the other robots
    "shortest": Costs(
        (1.0, 1.0, 1.0, 1.0, 1.0), occupied=4.0, traffic=0.0, turn=0.1, sharp_turn=0.25
    ),
}


class RouteFinder:
    """Finds routes for robots over *floor*."""

    def __init__(self, floor: Floor, costs: Costs):
        self._floor = floor
        self._costs = costs
        self._grid: CostGrid | None = None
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
        made_for = self._floor.version, int(now / _LOOK_AGAIN), self._costs
        if self._grid is None or made_for != self._made_for:
            self._grid, self._made_for = self._priced(traffic), made_for
        costs = self._costs
        return self._grid.find(start, goal, costs.turn, costs.sharp_turn, others, costs.occupied)

    def _priced(self, traffic: np.ndarray) -> CostGrid:
        times = np.array(self._costs.surface)[self._floor.surfaces]
        times[self._floor.chargers] = math.inf
        if self._costs.traffic == 0 or traffic.max() <= 0:
            return CostGrid(times)
        most = np.percentile(traffic[traffic > 0], 95)
        return CostGrid(times, np.minimum(traffic / most, 1.0) * self._costs.traffic)
