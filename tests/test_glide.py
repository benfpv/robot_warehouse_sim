"""Robots are drawn gliding between cells, and never where they could not be."""

import math

import numpy as np
import pytest

from warehouse_sim.dashboard.dashboard import Dashboard
from warehouse_sim.dashboard.glide import Glides
from warehouse_sim.dashboard.widgets import FloorPicture


def follow(warehouse, seconds):
    """Run *warehouse*, and give the glides after each tick."""
    glides = Glides()
    for _ in range(warehouse.clock.ticks_in(seconds)):
        warehouse.tick()
        glides.update(warehouse.fleet, warehouse.clock.tick_length)
        yield glides


def test_a_robot_glides_all_the_way_and_arrives(quiet, driving):
    warehouse = quiet(driving=driving, chargers={"top_up_pressure": 0.0})
    warehouse.run(0.5)
    (robot,) = warehouse.fleet
    robot.parking = goal = (40, 5)  # outside the zones, where it may stay
    most = robot.type.max_speed * warehouse.clock.tick_length * math.sqrt(2.0)  # on a diagonal
    before, still = robot.cell, 0
    for glides in follow(warehouse, 20):
        spot = glides.spots(warehouse.fleet, 1.0)[robot.number]
        moved = math.dist(before, spot)
        assert moved <= most  # a step from cell to cell would be 1 or more
        still += moved == 0 and spot != goal
        before = spot
    assert robot.cell == before == goal
    assert still < 10  # ticks, all of them before its first step


@pytest.mark.parametrize("robots", [18, 60])
def test_from_cell_to_cell_a_robot_is_drawn_between_the_two(build, robots):
    warehouse = build(driving="cells", robots={"count": robots})
    left, cells, waited = {}, {}, 0
    for glides in follow(warehouse, 40):
        spots = glides.spots(warehouse.fleet, 1.0)
        assert set(spots) == {robot.number for robot in warehouse.fleet}
        for robot in warehouse.fleet:
            cell = cells.get(robot.number, robot.cell)
            if robot.cell != cell:
                left[robot.number] = cell
            cells[robot.number] = robot.cell
            start, spot = left.get(robot.number, robot.cell), spots[robot.number]
            way = math.dist(start, spot) + math.dist(spot, robot.cell)
            assert way == pytest.approx(math.dist(start, robot.cell), abs=1e-6)
            if robot.blocked:
                waited += 1
                assert spot == pytest.approx(robot.cell)  # not on top of the one ahead
    assert waited > 20


def test_in_curves_a_robot_is_drawn_where_it_is(build):
    warehouse = build(driving="curves")
    for glides in follow(warehouse, 20):
        spots = glides.spots(warehouse.fleet, 1.0)
        assert spots == {robot.number: pytest.approx(robot.position) for robot in warehouse.fleet}


def test_between_two_ticks_a_robot_is_drawn_part_of_the_way(build, driving):
    warehouse = build(driving=driving)
    earlier, moving = {}, 0
    for glides in follow(warehouse, 20):
        start, middle, end = (glides.spots(warehouse.fleet, share) for share in (0.0, 0.5, 1.0))
        for number, spot in earlier.items():
            assert start[number] == pytest.approx(spot)
            half = [(a + b) / 2 for a, b in zip(spot, end[number], strict=True)]
            assert middle[number] == pytest.approx(half)
            moving += end[number] != spot
        earlier = end
    assert moving > 1000


def test_between_two_ticks_only_robots_look_different(build):
    dashboard = Dashboard(build())
    for _ in range(20 * 40):
        dashboard.tick()
    earlier, later = dashboard.draw(0.0), dashboard.draw(1.0)
    places = dashboard.layout.panels.items()
    changed = {n for n, place in places if not np.array_equal(place.of(earlier), place.of(later))}
    assert changed == {"warehouse", "robots"}


def test_a_robot_that_was_moved_otherwise_is_drawn_in_its_cell(quiet):
    warehouse = quiet(robots=2)
    *_, glides = follow(warehouse, 2)
    robot, other = warehouse.fleet
    warehouse.fleet.move(robot, (40, 30))
    assert glides.spots(warehouse.fleet, 0.5)[robot.number] == (40, 30)
    assert set(glides.spots([other], 1.0)) == {other.number}


def test_a_robot_that_left_is_forgotten(build):
    warehouse = build()
    *_, glides = follow(warehouse, 10)
    spots = glides.spots(warehouse.fleet, 1.0)
    gone = next(r for r in warehouse.fleet if math.dist(spots[r.number], r.cell) > 0.1)
    others = [robot for robot in warehouse.fleet if robot is not gone]
    glides.update(others, warehouse.clock.tick_length)
    assert glides.spots([gone], 1.0) == {gone.number: gone.cell}  # as if never seen


def test_a_robot_is_drawn_where_it_is_to_a_fraction_of_a_pixel():
    for share in (0.0, 0.1, 0.35, 0.5, 0.85):
        picture = np.zeros((280, 320, 3), dtype=np.uint8)
        FloorPicture(picture, 80, 70).robot((20 + share, 30))
        light = picture[..., 0].astype(float)
        ys, xs = np.indices(light.shape)
        assert (xs * light).sum() / light.sum() == pytest.approx((20.5 + share) * 4 - 0.5, abs=0.15)
        assert (ys * light).sum() / light.sum() == pytest.approx(30.5 * 4 - 0.5, abs=0.15)
