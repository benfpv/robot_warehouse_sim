"""Robots: who does what, how they drive, park and leave."""

import math

import numpy as np
import pytest
from conftest import PLAIN

from warehouse_sim.engine.floor import Floor, Zone, steps
from warehouse_sim.engine.motion import turn_share
from warehouse_sim.engine.packages import State
from warehouse_sim.engine.robots import Activity, Group
from warehouse_sim.engine.routes import ROUTES, RouteFinder


def only(warehouse):
    (robot,) = warehouse.fleet
    return robot


def place(warehouse, robot, cell):
    """Lift *robot* to *cell*, from where it has to find its way again."""
    warehouse.fleet.move(robot, cell)
    robot.route, robot.route_goal = [], None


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
    run(warehouse, 4, lambda: sum(p.robot is not None for p in packages) == 2)
    robots = [p.robot for p in packages if p.robot is not None]
    assert len(set(map(id, robots))) == 2


def test_every_activity_counts_in_exactly_one_total(build):
    warehouse = build(robots={"count": 12})
    for _ in range(20):
        warehouse.run(3)
        assert sum(warehouse.fleet.count(group) for group in Group) == len(warehouse.fleet)


# ── Driving ─────────────────────────────────────────────────────────────


def test_a_robot_alone_looks_for_its_way_once(quiet, run):
    """Moving through a cell, however slowly, is not the same as being blocked."""
    warehouse = quiet()
    run(warehouse, 0.5)
    robot = only(warehouse)
    robot.parking = (40, 65)
    run(warehouse, 30, lambda: robot.cell == (40, 65))
    assert warehouse.tally.searches == 1


def test_robots_never_go_faster_than_they_can(build):
    warehouse = build()
    most = 0.0
    for _ in range(40 * 40):
        warehouse.tick()
        most = max(most, *(r.velocity for r in warehouse.fleet))
    limit = warehouse.settings.robot_types["standard"].max_speed * warehouse.clock.tick_length
    assert 0.8 * limit < most <= limit


@pytest.mark.parametrize(
    ("after", "share"),
    [((2, 0), 1.0), ((2, 1), 0.52), ((1, 1), 0.28), ((0, 1), 0.20), ((0, 0), 0.20)],
)
def test_robots_slow_down_more_for_sharper_turns(after, share):
    assert turn_share((0, 0), (1, 0), after) == share


def test_a_diagonal_step_is_longer(quiet, run):
    warehouse = quiet()
    run(warehouse, 0.5)
    robot = only(warehouse)
    place(warehouse, robot, (2, 2))
    before = warehouse.tally.distance
    robot.parking = (8, 8)
    run(warehouse, 10, lambda: robot.cell == (8, 8))
    assert warehouse.tally.distance - before == pytest.approx(6 * math.sqrt(2))


def test_two_robots_in_a_line_get_past_each_other(quiet, run):
    warehouse = quiet(robots=2)
    run(warehouse, 0.5)
    left, right = warehouse.fleet
    place(warehouse, left, (20, 5))
    place(warehouse, right, (40, 5))
    left.parking, right.parking = (40, 5), (20, 5)
    waits = []

    def both_there():
        waits.append(max(left.blocked, right.blocked))
        return left.cell == (40, 5) and right.cell == (20, 5)

    run(warehouse, 20, both_there)
    assert max(waits) < 8  # ticks: one steps aside before either looks for another way


def all_get_there(warehouse, places, goals, seconds=20):
    """Whether the robots, put on *places*, all come to their *goals*, however narrow the way."""
    robots = list(warehouse.fleet)
    for robot, cell, goal in zip(robots, places, goals, strict=True):
        place(warehouse, robot, cell)
        robot.parking = goal
    on_their_way = set(robots)
    for _ in range(warehouse.clock.ticks_in(seconds)):
        for robot in robots:
            robot.battery = 100.0  # none of them goes off to charge
        warehouse.tick()
        on_their_way = {robot for robot in on_their_way if robot.parking is not None}
    return not on_their_way


@pytest.mark.parametrize("length", [5, 20])
@pytest.mark.parametrize(("left", "right"), [(1, 1), (2, 1), (4, 4)])
def test_queues_get_past_each_other_in_a_passage_one_cell_wide(quiet, run, length, left, right):
    """One queue backs out of it.  If they took turns at that, neither would ever get through."""
    warehouse = quiet(robots=left + right, chargers={"top_up_pressure": 0.0})
    run(warehouse, 10, lambda: len(warehouse.fleet) == left + right)
    end = 20 + length
    wall = [(x, y) for x in range(20, end) for y in range(70) if y != 5]
    warehouse.floor.set_chargers(wall)
    places = [(19 - i, 5) for i in range(left)] + [(end + i, 5) for i in range(right)]
    goals = [(end + 6, 1 + 2 * i) for i in range(left)] + [(13, 1 + 2 * i) for i in range(right)]
    assert all_get_there(warehouse, places, goals)


def dead_end(warehouse, length):
    """Close the floor right of x = 20, but for a passage at y = 5.  The cells of that."""
    cells = [(20 + i, 5) for i in range(length)]
    behind = [(x, y) for x in range(20, 21 + length) for y in range(70) if (x, y) not in cells]
    warehouse.floor.set_chargers(behind)
    return cells


@pytest.mark.parametrize("length", [6, 14])
@pytest.mark.parametrize(("inside", "outside"), [(1, 1), (3, 1), (1, 3), (3, 3)])
@pytest.mark.parametrize("inside_first", [True, False])
def test_robots_get_out_of_a_dead_end_that_others_want_to_enter(
    quiet, run, length, inside, outside, inside_first
):
    """Those inside have nowhere to go, so the others back out, whatever their numbers."""
    robots = inside + outside
    warehouse = quiet(robots=robots, chargers={"top_up_pressure": 0.0})
    run(warehouse, 10, lambda: len(warehouse.fleet) == robots)
    passage = dead_end(warehouse, length)
    way_out = [(passage[-1 - i], (10, 1 + 2 * i)) for i in range(inside)]
    way_in = [((20 - i, 5), passage[-1 - i]) for i in range(outside)]
    trips = way_out + way_in if inside_first else way_in + way_out
    assert all_get_there(warehouse, *zip(*trips, strict=True), seconds=40)


@pytest.mark.parametrize("sleeper_first", [True, False])
def test_an_idle_robot_makes_way_in_a_dead_end(quiet, run, sleeper_first):
    """Further in or just behind the other it would be in its way again."""
    warehouse = quiet(robots=2, chargers={"top_up_pressure": 0.0})
    run(warehouse, 10, lambda: len(warehouse.fleet) == 2)
    passage = dead_end(warehouse, 8)
    trips = [(passage[4], None), ((15, 5), passage[-1])]
    assert all_get_there(warehouse, *zip(*trips[:: 1 if sleeper_first else -1], strict=True))


@pytest.mark.parametrize("robots", [3, 5])
def test_a_robot_between_two_others_gets_out_of_a_passage(quiet, run, robots):
    """A ring one cell wide along the wall.  Robot 0 has to give way to both of its neighbours.

    With five, one robot stays where another has to go back to, and has to be asked to move.
    """
    small = PLAIN | {"width": 20, "height": 20}
    warehouse = quiet(robots=robots, floor=small, chargers={"top_up_pressure": 0.0})
    run(warehouse, 10, lambda: len(warehouse.fleet) == robots)
    for robot in warehouse.fleet:
        place(warehouse, robot, (5 + robot.number, 9))
    inner = {(x, y) for x in range(2, 18) for y in range(2, 18)}
    ring = {(x, y) for x in range(1, 19) for y in range(1, 19)} - inner
    warehouse.floor.set_chargers(sorted(ring - {(1, 4), (1, 10)}))
    places = [(14, 0), (15, 0), (11, 0), (10, 0), (12, 0)]
    goals = [(2, 19), (9, 0), (18, 0), (19, 7), (19, 5)]
    assert all_get_there(warehouse, places[:robots], goals[:robots])


def test_a_robot_that_stays_blocked_steps_around_what_is_in_its_way(quiet, run):
    """Three robots stand side by side, and no other route is worth the way around them."""
    warehouse = quiet(robots=4, chargers={"top_up_pressure": 0.0})
    run(warehouse, 0.5)
    walker, *others = warehouse.fleet
    for y, other in enumerate(others, start=19):
        place(warehouse, other, (35, y))
        other.halt(warehouse.clock.ticks_in(60))
    place(warehouse, walker, (20, 20))
    walker.battery, walker.parking = 100.0, (50, 20)
    run(warehouse, 10, lambda: walker.cell == (50, 20))


@pytest.mark.parametrize(
    ("method", "avoids_it"), [("fastest", True), ("roads", True), ("shortest", False)]
)
def test_routes_stay_out_of_heavy_traffic(method, avoids_it):
    traffic = np.zeros((11, 21))
    traffic[5, 3:18] = 1.0
    finder = RouteFinder(Floor(21, 11), ROUTES[method])
    way = finder.find((0, 5), (20, 5), frozenset(), traffic, 0.0)
    busy = sum(traffic[y, x] > 0 for x, y in way)
    assert busy == (0 if avoids_it else 15)


def test_an_idle_robot_makes_way(quiet, run):
    """Two rows of chargers leave one way through, and a robot stands in it."""
    warehouse = quiet(robots=2, chargers={"top_up_pressure": 0.0})
    run(warehouse, 0.5)
    walker, sleeper = warehouse.fleet
    place(warehouse, walker, (20, 5))
    place(warehouse, sleeper, (30, 5))
    warehouse.floor.chargers[:] = False
    warehouse.floor.chargers[4, 21:40] = warehouse.floor.chargers[6, 21:40] = True
    warehouse.floor.chargers[0:4, 30] = warehouse.floor.chargers[7:70, 30] = True
    walker.battery, walker.parking = 100.0, (39, 5)
    for _ in range(40 * 20):
        warehouse.tick()
        if walker.cell == (39, 5):
            break
    assert walker.cell == (39, 5)
    assert sleeper.cell != (30, 5)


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
