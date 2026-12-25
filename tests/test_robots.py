"""Robots: who does what, and how they park, charge, come and leave."""

from itertools import pairwise, product

import pytest
from conftest import only, place

from warehouse_sim.engine.floor import Zone, steps
from warehouse_sim.engine.packages import State
from warehouse_sim.engine.robots import Activity, Group

# ── Who does what ───────────────────────────────────────────────────────


def test_the_nearest_robot_is_sent(quiet, put, run):
    warehouse = quiet(robots=3)
    run(warehouse, 0.5)
    first, second, third = warehouse.fleet
    for robot, cell in ((first, (70, 65)), (second, (35, 9)), (third, (5, 5))):
        place(warehouse, robot, cell)
    package = put(warehouse, (30, 20), 80)
    run(warehouse, 3, lambda: package.robot is not None)
    assert package.robot is second


def test_a_robot_does_one_job_at_a_time(quiet, put, run):
    warehouse = quiet(robots=2)
    packages = [put(warehouse, (20 + i, 15), 80) for i in range(6)]
    # One of them charges first, and gets a job once it has undocked
    run(warehouse, 8, lambda: sum(p.robot is not None for p in packages) == 2)
    robots = [p.robot for p in packages if p.robot is not None]
    assert len(set(map(id, robots))) == 2


def test_a_robot_goes_from_one_job_straight_to_the_next(quiet, put, run, driving):
    """It would swerve if it set out for a place to wait first."""
    warehouse = quiet(driving=driving, chargers={"top_up_pressure": 0.0})
    for x in range(14, 60, 4):
        put(warehouse, (x, 20), 90)
    run(warehouse, 0.5)
    robot, seen = only(warehouse), []
    run(warehouse, 20, lambda: robot.carrying)

    def four_unloaded():
        seen.append(robot.activity)
        return sum(pair == (Activity.TO_TARGET, Activity.UNLOADING) for pair in pairwise(seen)) == 4

    run(warehouse, 90, four_unloaded)
    assert Activity.PARKING not in seen


def test_every_activity_counts_in_exactly_one_total(build):
    warehouse = build(robots={"count": 12})
    for _ in range(20):
        warehouse.run(3)
        assert sum(warehouse.fleet.count(group) for group in Group) == len(warehouse.fleet)


# ── Parking ─────────────────────────────────────────────────────────────


def test_idle_robots_wait_apart_and_out_of_the_way(quiet, run):
    warehouse = quiet(robots=8, chargers={"top_up_pressure": 0.0})
    run(warehouse, 1)
    for i, robot in enumerate(warehouse.fleet):
        place(warehouse, robot, (30 + i, 30))
    roads, plazas = warehouse.floor.roads.copy(), warehouse.floor.plazas.copy()
    roads[1:-1, 5:11] = 2
    warehouse.floor.set_roads(roads, plazas)
    run(warehouse, 0.1)
    assert all(r.activity is Activity.PARKING for r in warehouse.fleet)
    run(warehouse, 15, lambda: all(r.activity is Activity.IDLE for r in warehouse.fleet))
    places = warehouse.floor.open_floor()
    assert all(places[r.cell[1], r.cell[0]] for r in warehouse.fleet)


def test_idle_robots_make_way_on_a_floor_without_neutral_cells(quiet, run):
    warehouse = quiet(robots=2, chargers={"top_up_pressure": 0.0})
    run(warehouse, 0.5)
    warehouse.floor.zones[:] = Zone.STORAGE
    warehouse.paint([], Zone.NONE)
    walker, sleeper = warehouse.fleet
    charger = next(iter(warehouse.chargers)).cell
    place(warehouse, sleeper, charger)
    run(warehouse, 5, lambda: sleeper.cell != charger)
    run(warehouse, 5, lambda: sleeper.parking is None)
    place(warehouse, walker, (30, 30))
    place(warehouse, sleeper, (40, 30))
    walker.parking = (40, 30)
    run(warehouse, 10, lambda: walker.cell == (40, 30))


def test_an_idle_robot_does_not_stay_on_the_package_that_it_brought(quiet, put, run):
    """Not even if there is no neutral floor to wait on."""
    warehouse = quiet(chargers={"top_up_pressure": 0.0})
    warehouse.floor.zones[:] = Zone.EXPORT
    warehouse.paint([(30, 20)], Zone.IMPORT)
    package = put(warehouse, (30, 20), 25)
    run(warehouse, 20, lambda: package.state is State.CARRIED)
    robot = only(warehouse)
    run(warehouse, 10, lambda: package.state is State.WAITING)
    assert robot.cell == package.cell
    run(warehouse, 5, lambda: robot.cell != package.cell and robot.parking is None)


# ── More robots, fewer robots ───────────────────────────────────────────


def test_robots_come_and_go(quiet, run):
    warehouse = quiet(robots=4)
    run(warehouse, 1)
    assert len(warehouse.fleet) == 4
    warehouse.set_robots(9)
    run(warehouse, 1)
    assert len(warehouse.fleet) == 9
    warehouse.set_robots(2)
    run(warehouse, 20, lambda: len(warehouse.fleet) == 2)


def test_there_is_a_limit_to_the_number_of_robots(quiet):
    warehouse = quiet(robots=3)
    warehouse.set_robots(1000)
    assert warehouse.fleet.wanted == warehouse.settings.robots.most
    warehouse.set_robots(-3)
    assert warehouse.fleet.wanted == 1


def test_robots_on_their_way_out_are_kept_when_wanted_again(quiet, run):
    warehouse = quiet(robots=4)
    run(warehouse, 1)
    for i, robot in enumerate(warehouse.fleet):
        place(warehouse, robot, (30 + i, 35))
    numbers = {r.number for r in warehouse.fleet}
    warehouse.set_robots(1)
    run(warehouse, 0.2)
    warehouse.set_robots(4)
    run(warehouse, 5)
    assert {r.number for r in warehouse.fleet} == numbers


def test_a_leaving_robot_delivers_first(quiet, put, run):
    warehouse = quiet(robots=2)
    package = put(warehouse, (30, 20), 80)
    run(warehouse, 20, lambda: package.state is State.CARRIED)
    robot = package.robot
    warehouse.set_robots(1)
    robot.retiring = True  # whichever of the two was chosen
    run(warehouse, 20, lambda: package.state is State.WAITING)
    assert warehouse.stock.zone_of(package) is Zone.STORAGE
    run(warehouse, 20, lambda: robot not in list(warehouse.fleet))


@pytest.mark.parametrize("state", [State.ASSIGNED, State.CARRIED])
def test_a_leaving_robot_leaves_even_if_its_delivery_is_called_off(quiet, put, run, state):
    warehouse = quiet(robots=1)
    package = put(warehouse, (30, 20), 80)
    run(warehouse, 20, lambda: package.state is state)
    robot = package.robot
    robot.retiring = True
    zones = warehouse.floor.zones
    zones[(zones == Zone.STORAGE) | (zones == Zone.EXPORT)] = Zone.NONE
    warehouse.paint([], Zone.NONE)
    warehouse.fleet.wanted = 1
    run(warehouse, 30, lambda: robot not in list(warehouse.fleet))


def test_a_leaving_robot_is_not_taken_away_with_its_package(quiet, put, run):
    """It has to deliver to the very cell where it came in, and another robot stands there."""
    warehouse = quiet(robots=2)
    package = put(warehouse, (30, 20), 80)
    run(warehouse, 20, lambda: package.state is State.CARRIED)
    robot = package.robot
    (other,) = (r for r in warehouse.fleet if r is not robot)
    warehouse.floor.zones[:] = Zone.NONE
    warehouse.paint([robot.home], Zone.EXPORT)
    run(warehouse, 1, lambda: package.target == robot.home)
    beside = next(c for c in warehouse.fleet.entrances if steps(c, robot.home) == 1)
    place(warehouse, robot, beside)
    if other.cell != robot.home:
        place(warehouse, other, robot.home)
    robot.retiring, warehouse.fleet.wanted = True, 1
    run(warehouse, 20, lambda: robot not in list(warehouse.fleet))
    assert package.state is State.WAITING
    assert package.cell == robot.home


def test_robots_come_in_and_leave_beside_a_package_that_is_in_the_way(quiet, put, run):
    warehouse = quiet(robots=1)
    fleet = warehouse.fleet
    warehouse.paint(fleet.entrances, Zone.EXPORT)  # where packages are left alone
    blocked, free = fleet.entrances[:2]
    put(warehouse, blocked, 90)
    fleet.entrances = (blocked,)
    run(warehouse, 0.5)
    assert len(fleet) == 0
    fleet.entrances = (blocked, free)
    run(warehouse, 0.5)
    robot = only(warehouse)
    assert robot.home == free
    place(warehouse, robot, (30, 30))
    put(warehouse, free, 90)
    robot.retiring = True
    fleet.wanted = 0
    last = []

    def gone():
        last.append(robot.cell)
        return len(fleet) == 0

    run(warehouse, 20, gone)
    assert steps(last[-1], free) == 1


# ── Batteries ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("policy", ["eco", "balanced", "performance"])
def test_no_robot_runs_out_of_power(build, policy):
    warehouse = build(seed=4, methods={"charging": policy})
    lowest = 100.0
    for _ in range(40 * 180):
        warehouse.tick()
        lowest = min(lowest, *(r.battery for r in warehouse.fleet))
    assert lowest > warehouse.power.policy.critical_level / 2


def test_a_low_robot_charges_until_it_is_full(quiet, run):
    warehouse = quiet()
    run(warehouse, 0.5)
    robot = only(warehouse)
    robot.battery = 30.0
    run(warehouse, 20, lambda: robot.docked)
    assert robot.activity is Activity.CHARGING
    run(warehouse, 5, lambda: not robot.docked)
    assert robot.battery >= 98


def test_a_nearly_empty_robot_puts_its_package_down_close_by(quiet, put, run):
    warehouse = quiet(robots=1)
    package = put(warehouse, (15, 12), 25)
    run(warehouse, 20, lambda: package.state is State.CARRIED)
    robot = package.robot
    robot.battery = 7.0
    at = robot.cell
    run(warehouse, 5, lambda: package.state is State.WAITING)
    assert steps(package.cell, at) <= 2
    run(warehouse, 10, lambda: robot.charger is not None)


def test_a_robot_with_too_little_power_for_the_work_goes_and_charges(quiet, put, run):
    warehouse = quiet(robots=1, chargers={"top_up_pressure": 0.0})
    run(warehouse, 0.5)
    robot = only(warehouse)
    place(warehouse, robot, (2, 2))
    robot.battery, robot.drain_rate = 45.0, 8.0
    package = put(warehouse, (60, 20), 60)
    run(warehouse, 5, lambda: robot.charger is not None)
    assert package.robot is None


def test_a_robot_can_deliver_what_it_has_the_power_for(build):
    """To the package, from there to its cell and on to a charger, each worked out by itself."""
    warehouse = build(robots={"count": 20})
    power, seen = warehouse.power, set()
    for _ in range(20):
        warehouse.run(2)
        packages = [p for p in warehouse.stock if p.target is not None]
        robots = list(warehouse.fleet)
        able = power.can_deliver(robots, packages)
        for robot, package in product(robots, packages):
            there = power.needed(robot, steps(robot.cell, package.cell), loaded=False)
            across = power.needed(robot, steps(package.cell, package.target), loaded=True)
            enough = robot.battery >= there + across + power.reserve(robot, package.target)
            just_charged = robot.battery >= 0.9 * 98.0
            assert (package in able[robot]) == (enough or just_charged)
            seen.add((enough, just_charged))
    assert {(False, False), (True, False), (True, True)} <= seen
    assert power.can_deliver(robots, []) == {robot: set() for robot in robots}


def test_a_package_too_far_for_any_battery_is_delivered_all_the_same(quiet, put, run):
    """However often it is put down on the way, it has to get further each time."""
    warehouse = quiet(robots=2, robot_types={"standard": {"drain_rate": [40.0, 40.0]}})
    package = put(warehouse, (40, 20), 60)
    run(warehouse, 200, lambda: package not in warehouse.stock)


def test_robots_learn_what_a_trip_takes(quiet, run):
    warehouse = quiet()
    run(warehouse, 0.5)
    robot = only(warehouse)
    place(warehouse, robot, (10, 65))
    guess = warehouse.power.needed(robot, 30, loaded=False)
    for goal in ((40, 65), (10, 65)) * 5:
        robot.battery, robot.parking = 95.0, goal
        run(warehouse, 20, lambda: robot.parking is None)
    took = 95.0 - robot.battery
    assert took < warehouse.power.needed(robot, 30, loaded=False) < 0.8 * guess


def test_one_robot_to_a_charger(build, run):
    warehouse = build(robots={"count": 14}, chargers={"count": 3})
    run(warehouse, 40)
    kept = [c.robot for c in warehouse.chargers if c.robot is not None]
    assert len(kept) == len(set(map(id, kept)))


def test_the_emptiest_robot_gets_the_next_charger(quiet, run):
    warehouse = quiet(robots=4, chargers={"count": 1})
    run(warehouse, 1)
    for robot, battery in zip(warehouse.fleet, (30.0, 20.0, 5.0, 10.0), strict=True):
        robot.battery = battery
    (charger,) = warehouse.chargers
    order = []

    def everyone_has_had_it():
        if charger.robot is not None and charger.robot.number not in order:
            order.append(charger.robot.number)
        return len(order) == 4

    run(warehouse, 120, everyone_has_had_it)
    assert order == [2, 3, 1, 0]


@pytest.mark.parametrize(("battery", "goes_far"), [(15.0, False), (80.0, True)])
def test_a_low_robot_waits_for_the_charger_that_it_can_reach(quiet, run, battery, goes_far):
    """The free one is at the other end of the floor, and it would crawl there with nothing left."""
    warehouse = quiet(robots=2, chargers={"count": 2})
    run(warehouse, 1)
    robot, other = warehouse.fleet
    near, far = sorted(warehouse.chargers, key=lambda c: c.cell)
    assert steps(near.cell, far.cell) > 20
    place(warehouse, other, near.cell)
    warehouse.chargers.keep(near, other)
    other.battery = 5.0
    place(warehouse, robot, (near.cell[0] + 3, near.cell[1]))
    robot.battery, robot.short_of_power = battery, True
    warehouse.power.update()
    assert robot.charger is (far if goes_far else None)
    if not goes_far:
        run(warehouse, 10, lambda: robot.charger is near)


def test_only_one_robot_waits_for_a_charger(quiet, run):
    """Or after an overload most of the fleet would wait for the same one while others are free."""
    warehouse = quiet(robots=3, chargers={"count": 2})
    run(warehouse, 1)
    near, far = sorted(warehouse.chargers, key=lambda c: c.cell)
    user, emptiest, other = warehouse.fleet
    place(warehouse, user, near.cell)
    warehouse.chargers.keep(near, user)
    for robot, battery, away in ((emptiest, 5.0, 3), (other, 6.0, 4)):
        place(warehouse, robot, (near.cell[0] + away, near.cell[1]))
        robot.battery, robot.short_of_power = battery, True
    warehouse.power.update()
    assert emptiest.charger is None
    assert other.charger is far
    run(warehouse, 60, lambda: other.docked)


def test_a_leaving_robot_charges_first_if_it_would_not_get_home(quiet, run):
    warehouse = quiet(robots=2)
    run(warehouse, 1)
    robot = next(iter(warehouse.fleet))
    robot.home = (1, 1)
    place(warehouse, robot, (70, 60))
    robot.battery, robot.retiring, warehouse.fleet.wanted = 15.0, True, 1
    lowest = []

    def gone():
        lowest.append(robot.battery)
        return robot not in list(warehouse.fleet)

    run(warehouse, 60, gone)
    assert robot.has_charged
    assert min(lowest) > 0


# ── Kinds are data ──────────────────────────────────────────────────────


def test_a_new_type_of_robot_is_only_numbers(build):
    warehouse = build(
        robots={"count": 9, "mix": {"standard": 2, "heavy": 1}},
        robot_types={"heavy": {"max_speed": 8.0, "loaded_drain": 1.1}},
    )
    warehouse.run(20)
    names = [r.type_name for r in warehouse.fleet]
    assert (names.count("standard"), names.count("heavy")) == (6, 3)
    top = 8.0 * warehouse.clock.tick_length
    assert all(r.velocity <= top for r in warehouse.fleet if r.type_name == "heavy")


def test_a_stronger_charger_charges_faster(quiet, run):
    times = []
    for power in (1.0, 3.0):
        warehouse = quiet(charger_types={"standard": {"power": power}})
        run(warehouse, 0.5)
        robot = only(warehouse)
        robot.battery = 20.0
        run(warehouse, 20, lambda robot=robot: robot.docked)
        start = warehouse.clock.now
        run(warehouse, 10, lambda robot=robot: not robot.docked)
        times.append(warehouse.clock.now - start)
    assert times[1] < times[0]
