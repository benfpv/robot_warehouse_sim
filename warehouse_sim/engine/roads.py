"""Traffic, and the roads that grow where it is heaviest.

The way they grow is borrowed from *Physarum*, a slime mould: the busiest spots
are joined by routes, routes that share cells grow thicker, and what is no longer
used fades.  The work is spread over many ticks, so it never holds up the rest.
"""

import logging
import math
from collections.abc import Iterator
from itertools import pairwise

import cv2
import numpy as np

from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import STORING_ZONES, Cell, Floor, Mask, Zone, line
from warehouse_sim.engine.robots import Fleet
from warehouse_sim.engine.routes import CostGrid
from warehouse_sim.settings import Roads

_log = logging.getLogger(__name__)

METHODS = {"grow": True, "none": False}

# When to build
_LEAST_DRIVING = 7.5  # seconds of driving, by all robots together, before the first roads
_INTERVAL_GROWTH = 1.25  # times the interval before, as the traffic settles
_ROUTES_PER_TICK = 3

# Which traffic counts
_RECENT_SHARE = 0.35  # weight of recent traffic against the whole run's
_COLD_PERCENTILE = 60  # quieter cells than this do not count

# The spots that are joined
_SPOT_BLUR = 1.5
_SPOT_SPACING = 0.08  # share of the floor's side, so that roads reach across a large floor too
_LEAST_SPACING = 6  # cells
_SPOT_PERCENTILE = 40
_MOST_SPOTS = 10

# The routes between them
_COST_BLUR = 2.5  # how far, in cells, a busy cell attracts routes
_TRAFFIC_PULL = 4.0  # how strongly it does
_ZONE_COST = 1.8  # times the cost of a cell in a zone
_TURN_COST = 1.8  # a high price for turns makes roads straight
_STRAIGHTENING = 2.5  # cells a road may be moved to make it straighter
_SHORTEST_ROUTE = 5  # cells
_ROUNDS = (1.0, 1.5)  # weight of each round; the second follows the routes of the first
_THICKENING = 3.0  # how strongly it does

# From routes to roads
_MEMORY = 0.70  # share of the earlier flow that is kept
_FADED = 0.02  # flow below this share of the highest is gone
_TIER_PERCENTILES = (50, 70, 90)  # flow from which a cell is a branch, collector, arterial
_PRUNING_ROUNDS = 4

# Plazas
_PLAZA_PERCENTILE = 75
_SMALLEST_PLAZA = 16  # cells
_PLAZA_FILL = 0.45  # share of its bounding box a busy patch fills
_PLAZA_ASPECT = 2.5  # longest side against the shortest
_CHARGER_REACH = 2  # chargers this many cells apart form a group
_CHARGER_USE = 0.25  # share of the cells around a group that must be in use


class RoadNetwork:
    """Counts the traffic, and builds the roads on the floor from it."""

    def __init__(self, settings: Roads, building: bool, floor: Floor, fleet: Fleet, clock: Clock):
        self._settings = settings
        self._floor, self._fleet, self._clock = floor, fleet, clock
        shape = floor.height, floor.width
        self.total = np.zeros(shape)  # seconds of driving in each cell, over the whole run
        self.recent = np.zeros(shape)  # the same, but halved every recent_traffic seconds
        self.spots: list[tuple[Cell, float]] = []  # what the roads join, the busiest first
        self.building = building
        self._fading = 0.5 ** (clock.tick_length / settings.recent_traffic)
        self._flow = np.zeros(shape)
        self._interval = settings.first_interval
        self._next_build = 0.0
        self._work: Iterator[None] | None = None

    def use(self, building: bool) -> None:
        """Build roads from now on, or take them all away."""
        self.building = building
        self._work = None
        if not building:
            self._flow[:] = 0.0
            self.spots = []
            self._floor.set_roads(
                np.zeros_like(self._floor.roads), np.zeros_like(self._floor.plazas)
            )

    def update(self) -> None:
        self._count_traffic()
        if self._work is not None:
            if next(self._work, "done") == "done":
                self._work = None
        elif self.building and self._due():
            self._next_build = self._clock.now + self._interval
            longest = self._settings.longest_interval
            self._interval = min(self._interval * _INTERVAL_GROWTH, longest)
            self._work = self._build()

    def _count_traffic(self) -> None:
        """Robots that have not carried anything yet are only finding their place."""
        self.recent *= self._fading
        for robot in self._fleet:
            if robot.has_carried and not robot.stopped:
                x, y = robot.cell
                self.total[y, x] += self._clock.tick_length
                self.recent[y, x] += self._clock.tick_length

    def _due(self) -> bool:
        """Roads wait for robots that have not charged yet, as those trips are still to come."""
        return (
            self._clock.now >= self._next_build
            and all(robot.has_charged for robot in self._fleet)
            and float(self.total.sum()) >= _LEAST_DRIVING
        )

    # ── Building ────────────────────────────────────────────────────────

    def _build(self) -> Iterator[None]:
        """Build the roads again.  Stops after every few routes, for the next tick to go on."""
        heat = self._heat()
        spots = _busiest_spots(heat)
        links = _spanning_tree([cell for cell, _ in spots])
        costs = self._costs(heat)
        fresh = np.zeros_like(self._flow)
        for weight in _ROUNDS:
            grid = CostGrid(costs)
            for number, (a, b) in enumerate(links, start=1):
                (start, heat_a), (end, heat_b) = spots[a], spots[b]
                route = [start, *grid.find(start, end, _TURN_COST, _TURN_COST)]
                cells = _straightened(route)
                if len(cells) >= _SHORTEST_ROUTE:
                    for x, y in cells:
                        fresh[y, x] += weight * (heat_a + heat_b) / 2
                if number % _ROUTES_PER_TICK == 0:
                    yield
            if fresh.max() > 0:
                costs = costs / (1.0 + np.sqrt(fresh / fresh.max()) * _THICKENING)
            yield

        self._flow = _MEMORY * self._flow + (1.0 - _MEMORY) * fresh
        self._flow[self._flow < _FADED * self._flow.max()] = 0.0
        tiers = self._tiers([cell for cell, _ in spots] if links else [])
        plazas = self._plazas()
        self._leave_room(tiers, plazas)
        self.spots = spots
        self._floor.set_roads(tiers, plazas)
        _log.debug(
            "roads: %d cells, plazas: %d cells", np.count_nonzero(tiers), np.count_nonzero(plazas)
        )

    def _heat(self) -> np.ndarray:
        """How busy each cell is, from 0 to 1, with the quieter ones left out."""
        heat = (1.0 - _RECENT_SHARE) * self.total / self.total.max()
        if self.recent.max() > 0:
            heat += _RECENT_SHARE * self.recent / self.recent.max()
        heat[heat < np.percentile(heat[heat > 0], _COLD_PERCENTILE)] = 0.0
        return heat

    def _costs(self, heat: np.ndarray) -> np.ndarray:
        costs = 1.0 / (1.0 + _TRAFFIC_PULL * cv2.GaussianBlur(heat, (0, 0), _COST_BLUR))
        costs[self._floor.zones != Zone.NONE] *= _ZONE_COST
        costs[self._floor.chargers] = math.inf
        return costs

    def _tiers(self, spots: list[Cell]) -> np.ndarray:
        """The road tier of each cell, from the flow through it."""
        flow = self._flow
        tiers = np.zeros(flow.shape, dtype=np.uint8)
        if flow.max() <= 0:
            return tiers
        used = flow[flow > 0]
        for tier, percentile in enumerate(_TIER_PERCENTILES, start=1):
            tiers[flow >= np.percentile(used, percentile)] = tier
        _prune(tiers)
        _widen(tiers)
        _prune(tiers)
        for x, y in spots:
            tiers[y, x] = 3
        tiers[self._floor.chargers | _edge(tiers.shape)] = 0
        return tiers

    # ── Plazas ──────────────────────────────────────────────────────────

    def _plazas(self) -> Mask:
        plazas = self._busy_patches() | self._around_chargers()
        plazas[self._floor.chargers | _edge(plazas.shape)] = False
        return plazas

    def _busy_patches(self) -> Mask:
        """Compact patches of cells that all see a lot of traffic."""
        patches = np.zeros(self._flow.shape, dtype=np.uint8)
        if self._flow.max() <= 0:
            return patches.astype(bool)
        busiest = np.percentile(self._flow[self._flow > 0], _PLAZA_PERCENTILE)
        for patch, (_, _, width, height, size) in _patches(self._flow >= busiest):
            fills = size / (width * height) >= _PLAZA_FILL
            compact = max(width, height) / min(width, height) <= _PLAZA_ASPECT
            if size >= _SMALLEST_PLAZA and fills and compact:
                cells = np.argwhere(patch)[:, ::-1].astype(np.int32)
                cv2.fillConvexPoly(patches, cv2.convexHull(cells), 1)
        return patches.astype(bool)

    def _around_chargers(self) -> Mask:
        """The surroundings of chargers that stand together, once robots use them."""
        chargers = self._floor.chargers
        plazas = np.zeros(chargers.shape, dtype=bool)
        reach = np.ones((2 * _CHARGER_REACH + 1,) * 2, dtype=np.uint8)
        together = cv2.dilate(chargers.astype(np.uint8), reach).astype(bool)
        for patch, (left, top, width, height, _) in _patches(together):
            around = np.s_[max(top - 1, 0) : top + height + 1, max(left - 1, 0) : left + width + 1]
            in_use = np.count_nonzero(self.total[around]) / self.total[around].size
            if np.count_nonzero(chargers & patch) > 1 and in_use >= _CHARGER_USE:
                plazas[around] = True
        return plazas

    # ── Leaving room for packages ───────────────────────────────────────

    def _leave_room(self, tiers: np.ndarray, plazas: Mask) -> None:
        """Keep roads and plazas to their share of each zone, where they are used most."""
        used = cv2.GaussianBlur(self._flow, (0, 0), 1.0)
        for zone in STORING_ZONES:
            painted = self._floor.zones == zone
            covered = np.flatnonzero(painted & ((tiers > 0) | plazas))
            most = int(np.count_nonzero(painted) * self._settings.most_of_zone)
            if len(covered) > most:
                least_used_first = np.argsort(used.flat[covered], kind="stable")
                spare = covered[least_used_first[: len(covered) - most]]
                tiers.flat[spare] = 0
                plazas.flat[spare] = False


# ── The spots, and what joins them ──────────────────────────────────────


def _busiest_spots(heat: np.ndarray) -> list[tuple[Cell, float]]:
    """The busiest cells, well apart from each other, each with how busy it is around it."""
    blurred = cv2.GaussianBlur(heat, (0, 0), _SPOT_BLUR)
    lowest = np.percentile(blurred[blurred > 0], _SPOT_PERCENTILE)
    blurred[_edge(heat.shape)] = 0.0  # no roads along the walls
    spacing = max(round(_SPOT_SPACING * math.sqrt(heat.size)), _LEAST_SPACING)
    spots: list[tuple[Cell, float]] = []
    while len(spots) < _MOST_SPOTS:
        y, x = np.unravel_index(int(np.argmax(blurred)), blurred.shape)
        if blurred[y, x] < lowest:
            break
        spots.append(((int(x), int(y)), float(blurred[y, x])))
        blurred[
            max(y - spacing, 0) : y + spacing + 1,
            max(x - spacing, 0) : x + spacing + 1,
        ] = 0.0
    return spots


def _spanning_tree(cells: list[Cell]) -> list[tuple[int, int]]:
    """The shortest set of links that joins all *cells*, as pairs of positions in the list."""
    links = []
    joined, apart = [0], list(range(1, len(cells)))
    while apart:
        _, a, b = min(
            (abs(cells[a][0] - cells[b][0]) + abs(cells[a][1] - cells[b][1]), a, b)
            for a in joined
            for b in apart
        )
        links.append((a, b))
        joined.append(b)
        apart.remove(b)
    return links


def _straightened(route: list[Cell]) -> list[Cell]:
    """*route* with its small bends taken out."""
    points = cv2.approxPolyDP(np.array(route, dtype=np.int32), _STRAIGHTENING, closed=False)
    corners = [(int(x), int(y)) for x, y in points.reshape(-1, 2)]
    cells = [corners[0]]
    for start, end in pairwise(corners):
        cells.extend(line(start, end))
    return list(dict.fromkeys(cells))


# ── Shaping roads ───────────────────────────────────────────────────────


def _edge(shape: tuple[int, int]) -> Mask:
    edge = np.ones(shape, dtype=bool)
    edge[1:-1, 1:-1] = False
    return edge


def _patches(mask: Mask) -> Iterator[tuple[Mask, tuple[int, int, int, int, int]]]:
    """Each connected patch of *mask*, with its left, top, width, height and size."""
    count, labels, figures, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    for label in range(1, count):
        yield labels == label, tuple(int(n) for n in figures[label])


def _prune(tiers: np.ndarray) -> None:
    """Take away loose ends, except of arterials."""
    neighbours = np.ones((3, 3), dtype=np.uint8)
    neighbours[1, 1] = 0
    for _ in range(_PRUNING_ROUNDS):  # taking one away can leave another
        road = (tiers > 0).astype(np.uint8)
        beside = cv2.filter2D(road, cv2.CV_16S, neighbours, borderType=cv2.BORDER_CONSTANT)
        loose = (tiers > 0) & (tiers < 3) & (beside <= 1)
        if not loose.any():
            return
        tiers[loose] = 0


def _widen(tiers: np.ndarray) -> None:
    """Make roads that are one cell wide two cells wide."""
    road = np.pad(tiers > 0, 1)
    middle = road[1:-1, 1:-1]
    thin_across = middle & ~road[1:-1, :-2] & ~road[1:-1, 2:]
    thin_upright = middle & ~road[:-2, 1:-1] & ~road[2:, 1:-1] & ~thin_across
    wider = tiers.copy()
    wider[:, 1:] = np.maximum(wider[:, 1:], np.where(thin_across, tiers, 0)[:, :-1])
    wider[1:, :] = np.maximum(wider[1:, :], np.where(thin_upright, tiers, 0)[:-1, :])
    tiers[:] = wider
