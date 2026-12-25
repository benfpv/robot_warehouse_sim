"""The line a robot drives, made from the cells of its route.

The route is pulled straight, at any angle, where that costs no more than the cells it leaves
out.  The corners that remain become curves, as wide as is of use and as there is room for.
"""

import math
from collections.abc import Iterable, Iterator
from itertools import groupby, pairwise
from typing import NamedTuple

import numpy as np

from warehouse_sim.engine.floor import Cell, Spot

REACH = 0.35  # cells from the middle of a robot to its side

_SPACING = 0.25  # cells between two places on a path, at most
# Between two places a robot can come a little nearer to the corner of a cell than at either
_CORNER_REACH = math.hypot(REACH, _SPACING / 2.0)
# The same for the distance to another robot, looked at twice as often
_CLEAR = math.hypot(2.0 * REACH, _SPACING / 4.0)
_TIGHTEST = 0.2  # radius of a curve, in cells; for a tighter one it might as well turn on the spot
_NARROWER = 0.7  # times as far from its corner, when a curve does not fit
_LEAST_TURN = math.radians(5.0)  # less than this does not count as a turn
_NO_MORE = 1.0 + 1e-9  # times a cost, to allow for rounding


class Place(NamedTuple):
    """A point on a path, close enough to the next one to drive there in a straight line."""

    spot: Spot
    cell: Cell  # the one it is in
    along: float = 0.0  # cells from where the path began
    bend: float = 0.0  # radians it turns for each cell, from here to the next place
    turns: bool = False  # a turn is counted here
    rest: bool = True  # near enough to the middle of its cell for a robot to wait here


class Path:
    """A line to drive, how far along it a robot is, and how much of it has been promised to it."""

    def __init__(self, cell: Cell):
        self.places = [Place(cell, cell)]
        self.driven = 0.0  # cells, counted like ``Place.along``
        self.at = 0  # the last place it has passed
        self.promised = 0  # the last place it is sure to get to

    @property
    def end(self) -> Place:
        return self.places[-1]

    @property
    def stop(self) -> Place:
        """The end of what has been promised."""
        return self.places[self.promised]

    @property
    def finished(self) -> bool:
        """True if the robot is at the end of it, and not only on its way over the same spot."""
        return self.at == len(self.places) - 1

    @property
    def spot(self) -> Spot:
        """Where the robot is."""
        here = self.places[self.at]
        beyond = self.driven - here.along
        if beyond <= 0.0:
            return here.spot
        after = self.places[self.at + 1]
        return _between(here.spot, after.spot, beyond / (after.along - here.along))

    @property
    def heading(self) -> Spot | None:
        """The way a robot faces at the end of it.  None if it has not driven yet."""
        return _way(self.places[-2].spot, self.end.spot) if len(self.places) > 1 else None

    def cells_after(self, n: int) -> list[Cell]:
        """The cells it goes on to from place *n*, one after the other."""
        return [cell for cell, _ in groupby(place.cell for place in self.places[n:])][1:]

    def cells_over(self) -> list[Cell]:
        """The cells that the robot is still over on its way to the end, or as good as."""
        spots = np.array([place.spot for place in self.places[self.at :]])
        sides = np.array([(x, y) for x in (-REACH, REACH) for y in (-REACH, REACH)])
        cells = np.rint(spots[:, None] + sides).astype(int).reshape(-1, 2)
        return list(dict.fromkeys(map(tuple, cells.tolist())))

    # ── Changing where it goes ──────────────────────────────────────────

    def cut(self) -> None:
        """Forget what has not been promised."""
        del self.places[self.promised + 1 :]

    def extend(self, places: list[Place]) -> None:
        """Go on along *places*, the first of which is the end so far.

        What has been driven is forgotten, except for one place to tell which way it faces.
        """
        gone = max(self.at - 1, 0)
        self.places = self.places[gone:-1] + places
        self.at -= gone
        self.promised -= gone

    # ── Driving along it ────────────────────────────────────────────────

    def next_rest(self, after: int) -> int:
        """The first place after place *after* where it may wait."""
        last = len(self.places) - 1
        return next((n for n in range(after + 1, last) if self.places[n].rest), last)

    def needed(self, upto: int) -> dict[Cell, tuple[float, float]]:
        """The cells it is over from the end of what has been promised to place *upto*, and how
        far along it does not need each of them yet, and still does."""
        spans: dict[Cell, tuple[float, float]] = {}
        for before, place in pairwise(self.places[self.promised : upto + 1]):
            for cell in cells_under(place.spot):
                spans[cell] = spans.get(cell, (before.along,))[0], place.along
        return spans

    def advance(self, distance: float) -> int:
        """Drive on.  Gives how many turns it made."""
        self.driven = min(self.driven + distance, self.stop.along)
        before = self.at
        while self.at < self.promised and self.places[self.at + 1].along <= self.driven:
            self.at += 1
        return sum(place.turns for place in self.places[before : self.at])


# ── The cells under a robot ─────────────────────────────────────────────


def cells_under(spot: Spot) -> list[Cell]:
    """The cells that a robot is over while it passes *spot*, the one with its middle first."""
    x, y = round(spot[0]), round(spot[1])
    off_x, off_y = spot[0] - x, spot[1] - y
    over_x, over_y = abs(off_x) > 0.5 - REACH, abs(off_y) > 0.5 - REACH
    next_x, next_y = x + (1 if off_x > 0 else -1), y + (1 if off_y > 0 else -1)
    cells = [(x, y)]
    if over_x:
        cells.append((next_x, y))
    if over_y:
        cells.append((x, next_y))
    if over_x and over_y and math.hypot(0.5 - abs(off_x), 0.5 - abs(off_y)) < _CORNER_REACH:
        cells.append((next_x, next_y))
    return cells


def cells_between(start: Spot, end: Spot) -> set[Cell]:
    """The cells that a robot is over on the straight line from *start* to *end*."""
    count = _count(math.dist(start, end))
    spots = [_between(start, end, n / count) for n in range(count + 1)]
    return {cell for spot in spots for cell in cells_under(spot)}


def cells_touched(places: Iterable[Place]) -> Iterator[Cell]:
    """The cells that a robot comes so near to, on its way along *places*, that it could touch
    what stands in the middle of them."""
    for here, there in pairwise(places):
        for spot in (_between(here.spot, there.spot, 0.5), there.spot):
            for cell in cells_under(spot):
                if math.dist(spot, cell) < _CLEAR - 1e-6:  # allows for rounding
                    yield cell


# ── From cells to a path ────────────────────────────────────────────────

Points = list[tuple[Spot, float, bool]]  # the spot, bend and turns of each place


def direct(start: Place, heading: Spot | None, cells: Iterable[Cell]) -> list[Place]:
    """A path from *start*, reached facing *heading*, over the middle of each of *cells*."""
    points: Points = []
    for here, there in pairwise(_middles(start, cells)):
        points += _straight(here, there, _angle(heading, _way(here, there)))
        heading = _way(here, there)
    return _places(start, [*points, (there, 0.0, False)])


def _middles(start: Place, cells: Iterable[Cell]) -> list[Spot]:
    """*start*, the middle of its cell, and that of each of *cells*.

    From the middle of a cell to that of the next one, a robot is in no other cell.  From
    anywhere else it could be.
    """
    return [spot for spot, _ in groupby([start.spot, start.cell, *cells])]


def shaped(
    start: Place,
    heading: Spot | None,
    cells: Iterable[Cell],
    prices: np.ndarray,
    turn: float,
    widest: float,
) -> list[Place]:
    """A path from *start*, reached facing *heading*, along *cells*.

    *prices* says what a cell of driving costs in each cell, and *turn* what a turn costs.
    It stays clear of robots in cells that cost infinity.
    No curve gets a radius above *widest*, as it could not be driven any faster.
    """
    corners = _straightened(_corners(_middles(start, cells)), prices, turn)
    points = _rounded(corners, _angle(heading, _way(*corners[:2])), prices, widest)
    return _places(start, [*points, (corners[-1], 0.0, False)])


def _corners(spots: list[Spot]) -> list[Spot]:
    """The first and last of *spots*, and those where the direction changes."""
    ways = [_way(a, b) for a, b in pairwise(spots)]
    bends = zip(spots[1:-1], ways[:-1], ways[1:], strict=True)
    return [spots[0], *(spot for spot, a, b in bends if abs(_angle(a, b)) > 1e-9), spots[-1]]


def _straightened(corners: list[Spot], prices: np.ndarray, turn: float) -> list[Spot]:
    """*corners* without those that a straight line can leave out at no more cost."""
    legs = [_cost(prices, a, b) for a, b in pairwise(corners)]
    kept, at = [corners[0]], 0
    while at < len(legs):
        to = len(legs)
        while to > at + 1:
            around = sum(legs[at:to]) + turn * (to - at - 1)
            if _cost(prices, corners[at], corners[to]) <= around * _NO_MORE:
                count = 2 * _count(math.dist(corners[at], corners[to]))
                if _is_clear(prices, *np.linspace(corners[at], corners[to], count + 1).T):
                    break
            to -= 1
        kept.append(corners[to])
        at = to
    return kept


def _rounded(corners: list[Spot], angle: float, prices: np.ndarray, widest: float) -> Points:
    """The line through *corners*, without its end, and with curves where they fit.

    It begins with a turn of *angle*.
    """
    ways = [_way(a, b) for a, b in pairwise(corners)]
    lengths = [math.hypot(*way) for way in ways]
    angles = [_angle(before, after) for before, after in pairwise(ways)]
    # How far from its corner each curve should begin and end.  Two that want the same stretch
    # share it, and the turn at the start is made before any of them.
    wanted = [_SPACING, *(widest * math.tan(min(abs(a), 3.0) / 2.0) for a in angles), 0.0]
    both = [a + b for a, b in pairwise(wanted)]
    shares = [length / max(length, want) for length, want in zip(lengths, both, strict=True)]

    points, here = [], corners[0]
    for i, next_angle in enumerate(angles):
        corner = corners[i + 1]
        offset = wanted[i + 1] * min(shares[i], shares[i + 1])
        curve = _curve(corner, ways[i], ways[i + 1], next_angle, offset, prices)
        if curve is None:
            points += _straight(here, corner, angle)
            here, angle = corner, next_angle
        else:
            begin, bent, end = curve
            points += _straight(here, begin, angle) + bent
            here, angle = end, 0.0
    return points + _straight(here, corners[-1], angle)


def _curve(
    corner: Spot, before: Spot, after: Spot, angle: float, offset: float, prices: np.ndarray
) -> tuple[Spot, Points, Spot] | None:
    """The widest curve around *corner* that costs no more than the corner itself: where it
    begins, the line without its end, and where it ends.

    It begins no further than *offset* from the corner.  None if only a very tight one would do.
    """
    into, out = _unit(before), _unit(after)
    slope = max(math.tan(abs(angle) / 2.0), 1e-9)
    while (radius := offset / slope) >= _TIGHTEST:
        begin = corner[0] - into[0] * offset, corner[1] - into[1] * offset
        end = corner[0] + out[0] * offset, corner[1] + out[1] * offset
        length = radius * abs(angle)
        count = max(_count(length), 2)
        xs, ys = _on_curve(begin, into, radius, np.arange(count + 1) * (angle / count))
        xs, ys = _with_halves(xs), _with_halves(ys)
        cost = float(_prices_at(prices, xs, ys).mean()) * length
        most = (_cost(prices, begin, corner) + _cost(prices, corner, end)) * _NO_MORE
        if cost <= most and _is_clear(prices, xs, ys):
            spots = zip(xs[:-1:2].tolist(), ys[:-1:2].tolist(), strict=True)
            middle = count // 2 if abs(angle) >= _LEAST_TURN else None
            return begin, [(s, 1.0 / radius, n == middle) for n, s in enumerate(spots)], end
        offset *= _NARROWER
    return None


def _on_curve(
    begin: Spot, into: Spot, radius: float, turned: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Where a curve is after each of the angles *turned*, if it begins in the direction *into*."""
    forward = radius * np.sin(np.abs(turned))
    aside = radius * (1.0 - np.cos(turned)) * np.sign(turned)
    return begin[0] + into[0] * forward - into[1] * aside, (
        begin[1] + into[1] * forward + into[0] * aside
    )


def _with_halves(values: np.ndarray) -> np.ndarray:
    """*values*, and between each two of them the one halfway: from one place on a path to the
    next, a robot drives straight."""
    halves = np.empty(2 * len(values) - 1)
    halves[::2], halves[1::2] = values, (values[:-1] + values[1:]) / 2.0
    return halves


def _straight(start: Spot, end: Spot, angle: float) -> Points:
    """A straight line without its end, that begins with a turn of *angle*."""
    length = math.dist(start, end)
    if length < 1e-9:
        return []
    count = _count(length)
    first = start, abs(angle) / _SPACING, abs(angle) >= _LEAST_TURN
    return [first, *((_between(start, end, n / count), 0.0, False) for n in range(1, count))]


def _places(start: Place, points: Points) -> list[Place]:
    """*points* as places on a path that goes on from *start*."""
    spots = np.array([spot for spot, _, _ in points], dtype=float)
    ways = np.diff(spots, axis=0)
    along = (start.along + np.concatenate(([0.0], np.cumsum(np.hypot(*ways.T))))).tolist()
    # On the border of two cells, a place is in the one that the path goes on to
    cells = np.rint(spots + 1e-6 * np.concatenate((ways, ways[-1:]))).astype(int)
    off = np.abs(spots - cells)
    may_rest, away = (off.min(axis=1) <= 0.5 - REACH).tolist(), off.max(axis=1).tolist()
    cells = [start.cell, *map(tuple, cells[1:].tolist())]

    rests, n = {0, len(points) - 1}, 0
    for _, visit in groupby(cells):  # in each cell, the place nearest to its middle
        places = range(n, n := n + len(list(visit)))
        rests.add(min((p for p in places if may_rest[p]), key=away.__getitem__, default=0))
    return [
        Place(spot, cells[n], along[n], bend, turns, n in rests)
        for n, (spot, bend, turns) in enumerate(points)
    ]


# ── What a line costs ───────────────────────────────────────────────────


def _cost(prices: np.ndarray, start: Spot, end: Spot) -> float:
    """What it costs to drive from *start* to *end* in a straight line, for exactly the length
    that is in each cell."""
    borders = [np.array([0.0, 1.0])]  # where it goes from one cell to the next, as shares of it
    for a, b in zip(start, end, strict=True):
        if a != b:
            low, high = sorted((a, b))
            lines = np.arange(math.ceil(low - 0.5), math.floor(high - 0.5) + 1) + 0.5
            borders.append((lines - a) / (b - a))
    shares = np.sort(np.concatenate(borders))
    lengths = np.diff(shares) * math.dist(start, end)
    real = lengths > 1e-9  # just over the corner of a cell is not through it
    middles = (shares[:-1] + shares[1:])[real] / 2.0
    xs = start[0] + (end[0] - start[0]) * middles
    ys = start[1] + (end[1] - start[1]) * middles
    return float((_prices_at(prices, xs, ys) * lengths[real]).sum())


def _prices_at(prices: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    return prices[np.rint(ys).astype(int), np.rint(xs).astype(int)]


def _is_clear(prices: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> bool:
    """True if a robot does not touch one in the middle of any closed cell at these points."""
    left, top = max(round(xs.min()) - 1, 0), max(round(ys.min()) - 1, 0)
    near = prices[top : round(ys.max()) + 2, left : round(xs.max()) + 2]
    closed_y, closed_x = np.nonzero(near == math.inf)
    gaps = np.hypot(xs[:, None] - closed_x - left, ys[:, None] - closed_y - top)
    return gaps.min(initial=math.inf) >= _CLEAR


# ── Geometry ────────────────────────────────────────────────────────────


def _count(length: float) -> int:
    """How many steps to divide a stretch of path into."""
    return max(math.ceil(length / _SPACING - 1e-9), 1)


def _way(start: Spot, end: Spot) -> Spot:
    return end[0] - start[0], end[1] - start[1]


def _unit(way: Spot) -> Spot:
    length = math.hypot(*way)
    return way[0] / length, way[1] / length


def _angle(before: Spot | None, after: Spot) -> float:
    """The turn from one direction to another, in radians.  Whoever faces no way has none."""
    if before is None:
        return 0.0
    cross = before[0] * after[1] - before[1] * after[0]
    return math.atan2(cross, before[0] * after[0] + before[1] * after[1])


def _between(start: Spot, end: Spot, share: float) -> Spot:
    return start[0] + (end[0] - start[0]) * share, start[1] + (end[1] - start[1]) * share
