"""No more packages are let in than the robots and the chargers can handle."""

import pytest

from warehouse_sim import floors
from warehouse_sim.engine.floor import Zone
from warehouse_sim.engine.warehouse import Warehouse
from warehouse_sim.settings import Settings

IN_IMPORT = (30, 20)


@pytest.fixture
def limit(quiet):
    """The limit at the start, before any package has shown what it takes."""

    def of(robots: int, chargers: int) -> int:
        warehouse = quiet(robots=robots, chargers={"count": chargers})
        warehouse.run(3)
        return warehouse.flow.limit

    return of


def test_with_few_chargers_the_limit_goes_by_those(limit):
    few = limit(robots=60, chargers=10)
    assert few < 0.5 * 60 * Settings().flow_policies["throughput"].per_robot
    assert limit(robots=50, chargers=10) == few
    assert limit(robots=60, chargers=20) > 1.5 * few


def test_the_highest_limit_shown_is_one_that_it_reaches(quiet):
    """With every robot spare it rises that far, whichever the bound is."""
    for robots, chargers in ((60, 10), (5, 30)):
        warehouse = quiet(robots=robots, chargers={"count": chargers})
        warehouse.run(3)
        assert warehouse.flow.spare == robots
        assert warehouse.flow.limit == warehouse.flow.highest


def test_with_few_robots_for_the_distances_the_limit_goes_by_those(limit):
    few = limit(robots=8, chargers=30)
    assert few < 8 * Settings().flow_policies["throughput"].per_robot
    assert limit(robots=16, chargers=30) == pytest.approx(2 * few, abs=1)


@pytest.fixture
def after(run):
    """The limit, a second after many packages have each taken so much time of a robot."""

    def limit(warehouse: Warehouse, seconds_each: float) -> int:
        package = next(iter(warehouse.stock))
        package.robot_time = seconds_each
        for _ in range(500):
            warehouse.flow.note_ready(package)
        run(warehouse, 1)
        return warehouse.flow.limit

    return limit


def test_the_limit_follows_what_packages_turn_out_to_take(quiet, put, run, after):
    warehouse = quiet(robots=10)
    for x in range(14, 64, 2):
        put(warehouse, (x, 20), 80)
    run(warehouse, 5)
    assert warehouse.flow.spare == 0
    at_first = warehouse.flow.limit
    assert after(warehouse, 100.0) < 0.5 * at_first
    assert after(warehouse, 2.0) > 1.2 * at_first


def test_what_packages_take_while_robots_are_idle_says_nothing(quiet, put, run, after):
    """Or after a quiet time packages would wait outside while robots have nothing to do."""
    warehouse = quiet(robots=10)
    put(warehouse, IN_IMPORT, 80)
    run(warehouse, 3)
    assert warehouse.flow.spare == 9
    at_first = warehouse.flow.limit
    assert after(warehouse, 100.0) == at_first


def test_a_package_knows_how_long_robots_were_busy_with_it(quiet, put, run):
    """On both its trips: to storage, and on to export."""
    warehouse = quiet()
    package, ticks = put(warehouse, IN_IMPORT, 90), 0

    def ready():
        nonlocal ticks
        ticks += package.robot is not None
        return package.ready_at is not None

    run(warehouse, 90, ready)
    assert package.robot_time == pytest.approx(ticks * warehouse.clock.tick_length, abs=0.1)
    assert package.robot_time > 4 * warehouse.settings.robot_types["standard"].handling_time


def test_most_packages_are_on_time_with_more_robots_than_the_chargers_can_keep_going():
    warehouse = Warehouse(floors.on(Settings(seed=1), "overloaded"))
    warehouse.run(60)
    assert warehouse.tally.due > 30
    assert warehouse.score().on_time > 0.5


def test_it_recovers_when_the_load_eases(quiet):
    """Sixty packages come at once, far more than its four chargers allow."""
    warehouse = quiet(robots=24, chargers={"count": 4}, arrivals={"per_minute": 10.0})
    warehouse.run(20)
    outside, maker = warehouse.receiving.waiting, warehouse.receiving._method._maker
    outside.extend(maker.make() for _ in range(60))
    warehouse.run(60)
    assert outside
    warehouse.run(100)
    assert not outside
    due, on_time = warehouse.tally.due, warehouse.tally.on_time
    warehouse.run(120)
    assert warehouse.tally.on_time - on_time > 0.8 * (warehouse.tally.due - due) > 0


@pytest.mark.parametrize("missing", [Zone.IMPORT, Zone.EXPORT])
def test_it_works_without_a_zone(build, missing):
    warehouse = build()
    warehouse.floor.zones[warehouse.floor.zones == missing] = Zone.NONE
    warehouse.paint([], Zone.NONE)
    warehouse.run(5)
    assert len(warehouse.stock) > 20


def test_it_works_with_robots_that_use_no_power(build):
    warehouse = build(robot_types={"standard": {"drain_rate": [0.0, 0.0]}})
    warehouse.run(5)
    assert len(warehouse.stock) > 50
