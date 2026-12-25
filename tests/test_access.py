"""Everything stays within reach: where things may be put, and that robots get to them all."""

from functools import partial
from random import Random

import cv2
import numpy as np
import pytest
from conftest import PLAIN
from consistency import problems

from warehouse_sim.engine.access import in_short_rows, still_free
from warehouse_sim.engine.floor import STORING_ZONES, Zone, cells_of, steps
from warehouse_sim.engine.obstacles import Obstacles
from warehouse_sim.engine.routes import ROUTES, RouteFinder


def all_in_reach(taken):
    """The plain meaning of it: the free cells are in one piece, and beside each taken one."""
    free = (~taken).astype(np.uint8)
    pieces, _ = cv2.connectedComponents(free, connectivity=8)
    return pieces == 2 and bool(cv2.dilate(free, np.ones((3, 3), np.uint8))[taken].all())


def test_a_cell_can_be_taken_exactly_if_all_stays_in_reach():
    """On random small floors, filled until no other cell can be."""
    chance, allowed, refused = Random(1), 0, 0
    for _ in range(40):
        taken = np.zeros((chance.randint(3, 8), chance.randint(3, 8)), dtype=bool)
        while cells := cells_of(found := still_free(taken)):
            for x, y in cells_of(~taken):
                also = taken.copy()
                also[y, x] = True
                assert found[y, x] == all_in_reach(also), (taken, (x, y))
                allowed, refused = allowed + found[y, x], refused + (not found[y, x])
            assert not (found & taken).any()
            x, y = chance.choice(cells)
            taken[y, x] = True
    assert min(allowed, refused) > 1000


@pytest.mark.parametrize("wall", [[(5, y) for y in range(10)], [(i, i) for i in range(10)]])
def test_a_wall_may_not_be_closed(wall):
    """Robots fit through between two things that only touch at a corner, so a diagonal row is
    no wall."""
    taken = np.zeros((10, 10), dtype=bool)
    *most, last = wall
    for x, y in most:
        assert still_free(taken)[y, x]
        taken[y, x] = True
    assert still_free(taken)[last[1], last[0]] == (wall[0][0] != wall[1][0])


@pytest.mark.parametrize("longest", [1, 3, 5])
def test_a_cell_can_be_taken_exactly_if_no_row_gets_too_long(longest):
    chance, allowed, refused = Random(3), 0, 0
    for _ in range(20):
        taken = np.zeros((chance.randint(1, 9), chance.randint(1, 9)), dtype=bool)
        while cells := cells_of(found := in_short_rows(taken, longest)):
            for x, y in cells_of(~taken):
                also = taken.copy()
                also[y, x] = True
                _, rows = cv2.connectedComponents(also.astype(np.uint8), connectivity=4)
                ys, xs = np.nonzero(rows == rows[y, x])
                assert found[y, x] == (max(np.ptp(xs), np.ptp(ys)) < longest), (taken, (x, y))
                allowed, refused = allowed + found[y, x], refused + (not found[y, x])
            assert not (found & taken).any()
            x, y = chance.choice(cells)
            taken[y, x] = True
    assert min(allowed, refused) > 300


@pytest.mark.parametrize("rule", [still_free, partial(in_short_rows, longest=3)])
def test_what_goes_only_makes_more_room(rule):
    """So a cell that was chosen stays a good one while others are given up."""
    chance = Random(2)
    taken = np.zeros((12, 12), dtype=bool)
    while cells := cells_of(rule(taken)):
        x, y = chance.choice(cells)
        taken[y, x] = True
    while cells := cells_of(taken):
        before = rule(taken)
        x, y = chance.choice(cells)
        taken[y, x] = False
        after = rule(taken)
        assert after[y, x]
        assert (after | ~before).all()


# ── In the building ─────────────────────────────────────────────────────


def test_a_wide_zone_is_full_before_all_its_cells_are_taken(quiet, fill):
    """Some have to stay free, as ways to the packages in the middle."""
    warehouse = quiet()
    stock, floor = warehouse.stock, warehouse.floor
    assert (stock.fullness(Zone.IMPORT), stock.most_in(Zone.IMPORT)) == (0.0, 57 * 16)
    fill(warehouse, Zone.IMPORT)
    assert problems(warehouse) == []
    assert stock.fullness(Zone.IMPORT) == 1.0
    assert 0.6 < len(stock) / floor.size(Zone.IMPORT) < 0.9
    assert stock.most_in(Zone.IMPORT) == len(stock)
    assert stock.fullness(Zone.STORAGE) == 0.0


def test_the_way_to_a_package_in_a_full_zone_is_short(quiet, fill):
    """In reach is not enough: behind long rows, a robot would go many times as far."""
    longest = {}
    for longest_row in (3, 100):
        warehouse = quiet(packages={"longest_row": longest_row})
        fill(warehouse, Zone.IMPORT)
        finder = RouteFinder(
            warehouse.floor, Obstacles(warehouse.floor, warehouse.stock), ROUTES["fastest"]
        )
        start, no_traffic = (40, 35), np.zeros((70, 80))
        ways = [
            len(finder.find(start, package.cell, set(), no_traffic, 0.0))
            / steps(start, package.cell)
            for package in list(warehouse.stock)[::5]
        ]
        longest[longest_row] = max(ways)
    assert longest[3] < 1.7 < 2.5 < longest[100]


def test_a_building_that_is_as_full_as_can_be_is_emptied(quiet, fill, run, driving):
    """No package is out of reach, and no robot gets stuck between them."""
    small = PLAIN | {"width": 24, "height": 22}
    warehouse = quiet(driving=driving, robots=8, floor=small, chargers={"count": 4})
    for zone in STORING_ZONES:
        fill(warehouse, zone, seconds=60)
    packages = len(warehouse.stock)
    assert packages > 70
    run(warehouse, 400, lambda: len(warehouse.stock) == 0)
    assert warehouse.tally.collected == packages


def test_a_charger_does_not_wall_in_a_package(quiet, put, tmp_path):
    """All around it are packages but on one side, and that is where chargers may stand."""
    path = tmp_path / "chargers.png"
    picture = np.zeros((70, 80, 3), dtype=np.uint8)
    picture[30, 31] = (0, 220, 220)
    cv2.imwrite(str(path), picture)
    warehouse = quiet(floor=PLAIN | {"charger_map": str(path)}, chargers={"count": 1})
    around = [(29, 29), (30, 29), (31, 29), (29, 30), (29, 31), (30, 31), (31, 31)]
    for cell in [(30, 30), *around]:
        put(warehouse, cell, 80)
    warehouse.chargers.update(warehouse.stock, warehouse.fleet)
    assert len(warehouse.chargers) == 0
    warehouse.stock.remove(warehouse.stock.standing_at((31, 31)))
    warehouse.chargers.update(warehouse.stock, warehouse.fleet)
    assert [charger.cell for charger in warehouse.chargers] == [(31, 30)]
    assert not warehouse.stock.room()[30, 31]
