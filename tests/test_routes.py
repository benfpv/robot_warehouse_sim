"""Which way robots go: routes from cell to cell, and the lines and curves made from them."""

import math
from itertools import pairwise, product
from random import Random

import numpy as np
import pytest
from consistency import touches

from warehouse_sim.engine import paths
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Floor
from warehouse_sim.engine.limits import SURFACE_SPEED
from warehouse_sim.engine.obstacles import Obstacles
from warehouse_sim.engine.packages import Stock
from warehouse_sim.engine.paths import REACH, Place
from warehouse_sim.engine.routes import ROUTES, CostGrid, RouteFinder
from warehouse_sim.settings import Packages

NO_TRAFFIC = np.zeros((70, 80))


def finder_for(floor, method, stock=None):
    """Finds routes over *floor*, with the packages of *stock* on it if there is one."""
    if stock is None:
        stock = Stock(Packages(settle_time=0.0), floor, Clock(40))
    return RouteFinder(floor, Obstacles(floor, stock), ROUTES[method])


# ── Routes ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("method", "avoids_it"),
    [("fastest", True), ("smooth", True), ("roads", True), ("shortest", False)],
)
def test_routes_stay_out_of_heavy_traffic(method, avoids_it):
    traffic = np.zeros((11, 21))
    traffic[5, 3:18] = 1.0
    finder = finder_for(Floor(21, 11), method)
    way = finder.find((0, 5), (20, 5), frozenset(), traffic, 0.0)
    busy = sum(traffic[y, x] > 0 for x, y in way)
    assert busy == (0 if avoids_it else 15)


@pytest.mark.parametrize("method", ["fastest", "smooth", "roads"])
def test_a_robot_takes_the_road_beside_its_way(method):
    """No single cell of it is worth a turn, but all of them together are."""
    floor = Floor(60, 11)
    roads = np.zeros((11, 60), dtype=np.uint8)
    roads[4, 2:58] = 3
    floor.set_roads(roads, np.zeros((11, 60), dtype=bool))
    finder = finder_for(floor, method)
    way = finder.find((0, 5), (59, 5), frozenset(), np.zeros((11, 60)), 0.0)
    assert sum(roads[y, x] > 0 for x, y in way) >= 54


def cheapest(times, extra, start, goal, turn, others, occupied):
    """What the best way costs, found by trying every way of coming to every cell."""
    height, width = times.shape
    costs, left = {(start, None): 0.0}, [(start, None)]
    while left:
        cell, came = left.pop()
        for way in set(product((-1, 0, 1), repeat=2)) - {(0, 0)}:
            x, y = there = cell[0] + way[0], cell[1] + way[1]
            if not (0 <= x < width and 0 <= y < height) or (
                math.isinf(times[y, x]) and there != goal
            ):
                continue
            factor = 1.0 if math.isinf(times[y, x]) else times[y, x]
            cost = costs[cell, came] + math.hypot(*way) * factor + extra[y, x]
            cost += occupied * (there in others)
            if came not in (None, way):  # a turn of more than 90 degrees counts as two
                cost += turn if came[0] * way[0] + came[1] * way[1] >= 0 else 2 * turn
            if cost < costs.get((there, way), math.inf) - 1e-12:
                costs[there, way] = cost
                left.append((there, way))
    return min((cost for (cell, _), cost in costs.items() if cell == goal), default=math.inf)


@pytest.mark.parametrize("turn", [0.1, 0.5, 2.0])
def test_a_route_is_the_cheapest_there_is(turn):
    """On small random floors with walls, traffic and other robots."""
    chance, found = np.random.default_rng(1), 0
    for _ in range(40):
        times = chance.choice([1.0, 1.18, 1.43, 2.86, math.inf], size=(6, 7))
        extra = chance.random((6, 7)) * chance.integers(2)
        cells = [(int(x), int(y)) for x, y in chance.permutation([*np.ndindex(7, 6)])]
        start, goal, *others = cells[:5]
        way = [start, *CostGrid(times, extra).find(start, goal, turn, set(others), 4.0)]
        best = cheapest(times, extra, start, goal, turn, others, 4.0)
        if len(way) == 1:
            assert math.isinf(best)
            continue
        found += 1
        cost = turn * turns_on(way) + 4.0 * sum(cell in others for cell in way[1:])
        for before, (x, y) in pairwise(way):
            factor = 1.0 if math.isinf(times[y, x]) else times[y, x]
            cost += math.dist(before, (x, y)) * factor + extra[y, x]
        assert way[-1] == goal
        assert cost == pytest.approx(best)
    assert found > 20


def test_routes_go_around_packages_for_as_long_as_they_stand_there(quiet, put):
    """Whatever comes and goes, they are the same as if they were looked for the first time."""
    warehouse, chance = quiet(), Random(1)
    floor, stock = warehouse.floor, warehouse.stock
    finder, seen = finder_for(floor, "fastest", stock), set()
    for _ in range(150):
        if len(stock) > 30 or (len(stock) and chance.random() < 0.4):
            stock.remove(chance.choice(list(stock)))
        else:
            free = [(40, y) for y in range(20, 60) if (40, y) not in seen]
            put(warehouse, chance.choice(free), 80)
        seen = {package.cell for package in stock}
        trip = (30, chance.randrange(20, 60)), (50, chance.randrange(20, 60)), frozenset()
        way = finder.find(*trip, NO_TRAFFIC, 0.0)
        assert not seen & set(way)
        assert way == finder_for(floor, "fastest", stock).find(*trip, NO_TRAFFIC, 0.0)
        prices, _ = finder.prices(*trip, NO_TRAFFIC, 0.0)
        assert {(int(x), int(y)) for y, x in np.argwhere(np.isinf(prices))} == seen


def test_smooth_routes_have_far_fewer_turns_and_are_hardly_slower(build):
    """On the real floor, with its roads and the traffic of a few minutes."""
    warehouse = build()
    warehouse.run(150)
    floor, traffic = warehouse.floor, warehouse.roads.recent
    assert floor.roads.any()
    open_cells = [(int(x), int(y)) for y, x in np.argwhere(~floor.chargers)]
    chance = Random(1)
    trips = [chance.sample(open_cells, 2) for _ in range(100)]
    turns, times = {}, {}
    for method in ("fastest", "smooth"):
        finder = finder_for(floor, method)
        ways = [[a, *finder.find(a, b, frozenset(), traffic, 0.0)] for a, b in trips]
        assert [way[-1] for way in ways] == [b for _, b in trips]
        turns[method] = sum(map(turns_on, ways))
        times[method] = sum(driving_time(way, floor) for way in ways)
    assert turns["smooth"] < 0.7 * turns["fastest"]
    assert times["smooth"] < 1.03 * times["fastest"]


def turns_on(way):
    """How often the direction changes along *way*."""
    directions = [(b[0] - a[0], b[1] - a[1]) for a, b in pairwise(way)]
    return sum(a != b for a, b in pairwise(directions))


def driving_time(way, floor):
    """Seconds at the speed the floor allows, without what turns cost."""
    return sum(
        math.dist(a, b) / (20.0 * SURFACE_SPEED[floor.surfaces[a[1], a[0]]])
        for a, b in pairwise(way)
    )


# ── Paths ───────────────────────────────────────────────────────────────


def line_from(floor, start, goal, method="fastest", traffic=NO_TRAFFIC):
    """The route over *floor*, with its start, and the path that is made from it, if any."""
    finder, others = finder_for(floor, method), frozenset()
    route = finder.find(start, goal, others, traffic, 0.0)
    if not route:
        return [start], []
    prices, turn = finder.prices(start, goal, others, traffic, 0.0)
    line = paths.shaped(Place(start, start), None, route, prices, turn, 5.0)
    return [start, *route], line


def bends(line):
    """How much the direction changes at each place on *line* but the first and last."""
    ways = [(b.spot[0] - a.spot[0], b.spot[1] - a.spot[1]) for a, b in pairwise(line)]
    return [
        abs(math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1]))
        for a, b in pairwise(ways)
    ]


@pytest.mark.parametrize("method", ["fastest", "smooth"])
def test_a_path_can_be_driven_and_is_no_slower_than_its_route(build, method):
    """On the real floor, with its roads and the traffic of a few minutes."""
    warehouse = build()
    warehouse.run(150)
    floor, traffic, chance = warehouse.floor, warehouse.roads.recent, Random(1)
    open_cells = [(int(x), int(y)) for y, x in np.argwhere(~floor.chargers)]
    slower = shorter = 0.0
    for start, goal in (chance.sample(open_cells, 2) for _ in range(100)):
        route, line = line_from(floor, start, goal, method, traffic)
        assert (line[0].spot, line[-1].spot) == (start, goal)
        for a, b in pairwise(line):
            assert 0.0 < b.along - a.along <= 0.2501
            assert math.dist(a.spot, b.spot) == pytest.approx(b.along - a.along)
            assert math.dist(b.spot, b.cell) <= math.sqrt(0.5) + 1e-5
            assert not floor.chargers[b.cell[::-1]]
        for (a, b), bend in zip(pairwise(line[:-1]), bends(line), strict=True):
            assert bend <= max(a.bend, b.bend) * 0.25 + 1e-3  # as slow there as it needs to be
        shorter += sum(math.dist(a, b) for a, b in pairwise(route)) - line[-1].along
        slower += sum(
            math.dist(a.spot, b.spot) / SURFACE_SPEED[floor.surfaces[b.cell[::-1]]]
            for a, b in pairwise(line)
        ) - sum(
            math.dist(a, b) / SURFACE_SPEED[floor.surfaces[b[::-1]]] for a, b in pairwise(route)
        )
    assert shorter > 0.0
    assert slower < 0.0


def test_a_path_stays_clear_of_closed_cells():
    """On random floors, through gaps of all shapes.  A robot may stand in any closed cell."""
    chance, found = Random(1), 0
    for _ in range(150):
        floor = Floor(14, 14)
        cells = list(product(range(14), repeat=2))
        start, goal, *closed = chance.sample(cells, 2 + chance.choice((10, 40, 70)))
        floor.set_chargers(closed)
        _, line = line_from(floor, start, goal, traffic=np.zeros((14, 14)))
        found += bool(line)
        assert not any(place.cell in closed for place in line)
        spots = [place.spot for place in line]
        spots += [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in pairwise(spots)]
        assert not any(touches(spot, cell) for spot in spots for cell in closed)
        assert not set(paths.cells_touched(line)) & set(closed)
    assert found > 75


@pytest.mark.parametrize(("away", "touched"), [(2.0 * REACH, True), (2.0 * REACH + 0.02, False)])
def test_what_a_path_touches_can_be_between_two_of_its_places(away, touched):
    places = [Place((x, 5.0 + away), (5, 6)) for x in (4.875, 5.125)]
    assert ((5, 5) in paths.cells_touched(places)) == touched


def around_a_corner(closed, widest):
    """From (0, 0) along the wall to (20, 0) and on to (20, 20)."""
    prices = np.ones((21, 21))
    prices[tuple(zip(*((y, x) for x, y in closed), strict=True))] = math.inf
    return paths.shaped(Place((0, 0), (0, 0)), None, [(20, 0), (20, 20)], prices, 0.5, widest)


@pytest.mark.parametrize("widest", [2.0, 5.0])
def test_a_curve_is_as_wide_as_is_of_use(widest):
    line = around_a_corner([(10, 10)], widest)  # which only keeps it from going straight there
    assert {place.bend for place in line if place.bend > 0} == {1.0 / widest}
    assert sum(place.turns for place in line) == 1


def test_a_curve_is_narrower_where_there_is_less_room():
    line = around_a_corner([(10, 10), (17, 3)], 10.0)
    (bend,) = {place.bend for place in line if place.bend > 0}
    assert 1.0 / 10.0 < bend < 1.0
    assert not any(touches(place.spot, (17, 3)) for place in line)


def test_turning_round_is_a_turn_on_the_spot():
    line = paths.shaped(Place((5, 0), (5, 0)), (-1, 0), [(9, 0)], np.ones((1, 10)), 0.5, 5.0)
    assert [place.turns for place in line] == [True] + [False] * (len(line) - 1)
    assert line[0].bend * 0.25 == pytest.approx(math.pi)
