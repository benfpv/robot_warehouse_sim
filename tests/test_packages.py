"""Packages: coming in, being planned and moved, and leaving."""

import pytest

from warehouse_sim.engine.floor import Zone
from warehouse_sim.engine.packages import State

IN_IMPORT, IN_STORAGE, IN_EXPORT = (30, 20), (30, 30), (30, 50)


def hold_back(warehouse):
    """Leave every robot too low for work, so that plans stay plans."""
    for robot in warehouse.fleet:
        robot.battery = 10.0
        robot.drain_rate = robot.charge_rate = 1e-6


# ── Where they go ───────────────────────────────────────────────────────


def test_a_package_with_time_to_spare_goes_by_storage_to_export(quiet, put, run):
    warehouse = quiet()
    package = put(warehouse, IN_IMPORT, 90)
    zones = []

    def collected():
        zone = warehouse.stock.zone_of(package)
        if package.state is State.WAITING and zone not in zones:
            zones.append(zone)
        return warehouse.tally.collected == 1

    run(warehouse, 100, collected)
    assert zones == [Zone.IMPORT, Zone.STORAGE, Zone.EXPORT]
    assert package.on_time
    assert warehouse.clock.now == pytest.approx(90, abs=0.1)


def test_an_urgent_package_goes_straight_to_export(quiet, put, run):
    warehouse = quiet()
    package = put(warehouse, IN_IMPORT, 25)
    run(warehouse, 5, lambda: package.target is not None)
    assert package.target_zone is Zone.EXPORT


def test_a_stored_package_that_becomes_urgent_is_planned_for_export_instead(quiet, put, run):
    warehouse = quiet(planning={"replan_after": 1000.0})
    package = put(warehouse, IN_IMPORT, 33)
    run(warehouse, 1)
    hold_back(warehouse)
    run(warehouse, 1.5, lambda: package.target_zone is Zone.STORAGE)
    run(warehouse, 3, lambda: package.target_zone is Zone.EXPORT)


def test_the_most_urgent_package_goes_first(quiet, put, run):
    warehouse = quiet(robots=1)
    later = put(warehouse, (30, 20), 80)
    sooner = put(warehouse, (40, 20), 60)
    run(warehouse, 20, lambda: sooner.state is State.CARRIED)
    assert later.state is not State.CARRIED
    assert warehouse.stock.zone_of(later) is Zone.IMPORT


def test_a_plan_no_robot_comes_for_is_made_again(quiet, put, run):
    warehouse = quiet(planning={"replan_after": 2.0})
    run(warehouse, 1)
    hold_back(warehouse)
    package = put(warehouse, IN_IMPORT, 80)
    run(warehouse, 3, lambda: package.state is State.PLANNED)
    first = package.planned_at
    run(warehouse, 3, lambda: package.planned_at > first)
    assert package.planned_at - first >= 2.0


# ── Leaving ─────────────────────────────────────────────────────────────


def test_a_package_that_waits_in_export_is_collected_at_its_deadline(quiet, put, run):
    warehouse = quiet()
    package = put(warehouse, IN_EXPORT, 10)
    run(warehouse, 9.9)
    assert package in warehouse.stock
    run(warehouse, 0.2)
    assert package not in warehouse.stock
    assert warehouse.tally.on_time == warehouse.tally.collected == 1


def test_a_package_nobody_moved_leaves_once_its_cell_becomes_export(quiet, put, run):
    warehouse = quiet(planning={"moves_per_robot": 0.0, "least_moves": 1})
    package = put(warehouse, IN_IMPORT, 10)
    run(warehouse, 1)
    warehouse.paint([IN_IMPORT], Zone.EXPORT)
    run(warehouse, 9.5, lambda: package not in warehouse.stock)
    assert package.on_time


def test_a_late_package_counts_once_and_its_lateness_is_measured(quiet, put, run):
    warehouse = quiet()
    package = put(warehouse, IN_IMPORT, 3)
    run(warehouse, 20, lambda: package not in warehouse.stock)
    assert warehouse.tally.late == warehouse.tally.due == 1
    score = warehouse.score()
    assert score.on_time == 0
    assert score.lateness == pytest.approx(package.ready_at - package.deadline)
    assert 0 < score.lateness < 15


def test_lateness_grows_while_a_late_package_is_still_here(quiet, put, run):
    warehouse = quiet()
    run(warehouse, 1)
    hold_back(warehouse)
    put(warehouse, IN_IMPORT, 5)
    run(warehouse, 25)
    assert warehouse.score().lateness == pytest.approx(20, abs=0.1)


@pytest.mark.parametrize("before", [0.0, 2.5])
def test_without_export_packages_are_collected_from_where_they_are(quiet, put, run, before):
    """So there is no point in moving them, not even as planned while there still was one."""
    warehouse = quiet()
    package = put(warehouse, IN_IMPORT, 6)
    run(warehouse, before)
    assert (package.target is not None) == (before > 0)
    small_export(warehouse, [])
    run(warehouse, 7, lambda: package not in warehouse.stock)
    assert package.on_time
    assert package.cell == IN_IMPORT


# ── When export is full ─────────────────────────────────────────────────


def small_export(warehouse, cells):
    warehouse.floor.zones[warehouse.floor.zones == Zone.EXPORT] = Zone.NONE
    warehouse.paint(cells, Zone.EXPORT)


@pytest.mark.parametrize("state", [State.PLANNED, State.ASSIGNED, State.CARRIED])
def test_an_urgent_package_takes_the_place_of_one_with_more_time(quiet, put, run, state):
    warehouse = quiet(robots=2)
    small_export(warehouse, [(30, 55)])
    run(warehouse, 0.5)
    if state is State.PLANNED:
        hold_back(warehouse)
    patient = put(warehouse, IN_STORAGE, 90)
    run(warehouse, 40, lambda: patient.state is state and patient.target == (30, 55))
    if state is State.PLANNED:
        for robot in warehouse.fleet:
            robot.battery, robot.charge_rate = 100.0, 50.0
    urgent = put(warehouse, (40, 20), 20)
    run(warehouse, 4, lambda: urgent.target == (30, 55))
    assert patient.target != (30, 55)
    run(warehouse, 30, lambda: warehouse.tally.collected == 1)
    assert urgent.on_time
    assert patient in warehouse.stock


# ── The floor changes under them ────────────────────────────────────────


@pytest.mark.parametrize("state", [State.PLANNED, State.ASSIGNED, State.CARRIED])
def test_painting_over_a_target_sends_the_package_elsewhere(quiet, put, run, state):
    warehouse = quiet()
    package = put(warehouse, IN_IMPORT, 80)
    run(warehouse, 30, lambda: package.state is state)
    old = package.target
    warehouse.paint([old], Zone.NONE)
    run(warehouse, 1)
    assert package.target != old
    run(warehouse, 90, lambda: warehouse.tally.collected == 1)
    assert package.on_time


def test_a_carried_package_with_nowhere_to_go_is_put_down(quiet, put, run):
    warehouse = quiet()
    package = put(warehouse, IN_IMPORT, 80)
    run(warehouse, 30, lambda: package.state is State.CARRIED)
    zones = warehouse.floor.zones
    zones[(zones == Zone.STORAGE) | (zones == Zone.EXPORT)] = Zone.NONE
    warehouse.paint([], Zone.NONE)
    run(warehouse, 10, lambda: package.state is State.WAITING)
    assert next(iter(warehouse.fleet)).package is None


# ── Coming in ───────────────────────────────────────────────────────────


def test_packages_come_in_through_import(build):
    warehouse = build()
    seen = set()
    for _ in range(200):
        warehouse.tick()
        for package in warehouse.stock:
            if package.number not in seen:
                seen.add(package.number)
                assert warehouse.stock.zone_of(package) is Zone.IMPORT
    assert len(seen) > 50


def test_the_building_fills_up_to_the_limit_exactly(build):
    warehouse = build(robots={"count": 7})
    warehouse.run(10)
    most = 0
    for _ in range(40 * 60):
        warehouse.tick()
        most = max(most, len(warehouse.stock) - warehouse.flow.limit)
        if len(warehouse.stock) == warehouse.flow.limit:
            break
    assert len(warehouse.stock) == warehouse.flow.limit


def test_packages_turned_away_are_judged_when_their_deadline_comes_like_all_others(build):
    """Or methods that turn away more would be judged on other packages."""
    warehouses = [
        build(
            methods={"arrivals": "steady"},
            arrivals={"per_minute": 600.0, "most_waiting": most},
            robots={"count": robots},
        )
        for robots, most in ((1, 5), (18, 10_000))
    ]
    for warehouse in warehouses:
        warehouse.run(60)
    small, large = warehouses
    assert len(small.receiving.waiting) == 5
    assert small.tally.turned_away > 300
    assert large.tally.turned_away == 0
    assert small.score().due == large.score().due > 100
    assert small.score().on_time < 0.1


def test_a_package_goes_to_another_address_than_it_came_from(build):
    warehouse = build()
    warehouse.run(20)
    for package in warehouse.stock:
        assert package.destination.street_address
        assert package.destination != package.origin


def test_one_address_is_enough(build, tmp_path):
    header = "street_address,city,province,zipcode\n"
    one = tmp_path / "one.csv"
    one.write_text(header + "1 Main St,Town,ON,A1A 1A1\n", encoding="utf-8")
    warehouse = build(packages={"addresses": str(one)})
    warehouse.run(5)
    assert len(warehouse.stock) > 10


# ── Throughput ──────────────────────────────────────────────────────────


def test_throughput_is_what_was_collected_in_the_last_minute(build):
    warehouse = build()
    warehouse.run(90)
    earlier = warehouse.tally.collected
    warehouse.run(60)
    assert warehouse.tally.per_minute == pytest.approx(warehouse.tally.collected - earlier, abs=3)
    assert warehouse.tally.per_minute > 40


def test_throughput_falls_to_nothing_when_nothing_is_collected(quiet, put, run):
    warehouse = quiet()
    put(warehouse, IN_EXPORT, 3)
    run(warehouse, 5)
    assert warehouse.tally.per_minute > 0
    warehouse.run(61)
    assert warehouse.tally.per_minute == 0
