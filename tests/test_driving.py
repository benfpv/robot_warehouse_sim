"""Driving, from cell to cell and in curves: how fast, who goes first, and that all get there."""

import math
from itertools import pairwise, permutations, product
from random import Random

import pytest
from conftest import PLAIN, only, place
from consistency import problems

from warehouse_sim.engine.floor import WAYS, Zone
from warehouse_sim.engine.limits import SURFACE_SPEED, turn_share
from warehouse_sim.engine.motion import DRIVING
from warehouse_sim.engine.obstacles import Obstacles
from warehouse_sim.floors import FLOORS

NO_TOP_UP = {"top_up_pressure": 0.0}  # idle robots do not go off to charge


# ── How fast ────────────────────────────────────────────────────────────


def test_a_robot_alone_looks_for_its_way_once(quiet, run, driving):
    """Moving through a cell, however slowly, is not the same as being blocked."""
    warehouse = quiet(driving=driving)
    run(warehouse, 0.5)
    robot = only(warehouse)
    robot.parking = (40, 65)
    run(warehouse, 30, lambda: robot.cell == (40, 65))
    assert warehouse.tally.searches == 1


def test_robots_never_go_faster_than_they_can(build, driving):
    warehouse = build(driving=driving)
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


def test_speeding_up_and_braking_are_set_apart(quiet, run, driving):
    numbers = {"acceleration": 40.0, "braking": 10.0}
    warehouse = quiet(driving=driving, robot_types={"standard": numbers}, chargers=NO_TOP_UP)
    run(warehouse, 0.5)
    robot = only(warehouse)
    place(warehouse, robot, (10, 65))
    robot.parking, speeds = (60, 65), [robot.velocity]

    def at_rest():
        speeds.append(robot.velocity)
        return robot.cell == (60, 65) and robot.stopped

    run(warehouse, 20, at_rest)
    changes = [after - before for before, after in pairwise(speeds) if before > 0]
    a_tick = warehouse.clock.tick_length**2
    assert max(changes) == pytest.approx(40.0 * a_tick)
    assert min(changes) == pytest.approx(-10.0 * a_tick)


def test_a_diagonal_step_is_longer(quiet, run, driving):
    warehouse = quiet(driving=driving)
    run(warehouse, 0.5)
    robot = only(warehouse)
    place(warehouse, robot, (2, 2))
    before = warehouse.tally.distance
    robot.parking = (8, 8)
    run(warehouse, 10, lambda: robot.arrived)
    assert warehouse.tally.distance - before == pytest.approx(6 * math.sqrt(2))


def test_every_turn_from_cell_to_cell_is_counted_once(quiet, run):
    """However slowly it is made, and also when a new trip begins with it."""
    warehouse = quiet(driving="cells", chargers=NO_TOP_UP)
    run(warehouse, 0.5)
    robot = only(warehouse)
    way = [robot.cell]
    for goal in ((40, 65), (10, 62), (12, 5), (12, 9), (12, 5)):
        robot.parking = goal
        for _ in range(40 * 20):
            robot.battery = 100.0  # it does not go off to charge
            warehouse.tick()
            if robot.cell != way[-1]:
                way.append(robot.cell)
        assert robot.cell == goal
    directions = [(b[0] - a[0], b[1] - a[1]) for a, b in pairwise(way)]
    assert warehouse.tally.turns == sum(a != b for a, b in pairwise(directions)) > 5


# ── What is in the way ──────────────────────────────────────────────────


def test_what_a_robot_is_going_to_is_not_in_its_way(quiet, run):
    warehouse = quiet(chargers=NO_TOP_UP)
    run(warehouse, 0.5)
    robot, obstacles = only(warehouse), Obstacles(warehouse.floor, warehouse.stock)
    place(warehouse, robot, (10, 60))
    robot.parking = (20, 60)
    warehouse.floor.set_chargers([(10, 60), (20, 60), (30, 60)])
    row = [(x, 60) for x in (-1, 10, 20, 30, 40, 80)]  # the first and last are outside the floor
    assert [obstacles.at(cell) for cell in row] == [True, True, True, True, False, True]
    assert [obstacles.block(robot, cell) for cell in row] == [True, False, False, True, False, True]


@pytest.mark.parametrize("of", ["chargers", "packages"])
def test_a_robot_goes_around_what_is_put_in_its_way(quiet, put, run, driving, of):
    """While it is on its way there, and on every way that it could take but one."""
    warehouse = quiet(driving=driving, chargers=NO_TOP_UP)
    warehouse.paint(product(range(80), range(70)), Zone.EXPORT)  # where packages are left alone
    run(warehouse, 0.5)
    robot = only(warehouse)
    place(warehouse, robot, (10, 40))
    robot.parking, wall = (60, 40), [(35, y) for y in range(70) if y != 5]
    run(warehouse, 20, lambda: robot.cell[0] >= 20)
    if of == "chargers":
        warehouse.floor.set_chargers(wall)
    else:
        for cell in wall:
            put(warehouse, cell, 90)
    way = []
    for _ in range(40 * 40):
        robot.battery = 100.0
        warehouse.tick()
        way.append(robot.cell)
    assert {(35, 5), (60, 40)} <= set(way)
    assert not set(way) & set(wall)


# ── In curves ───────────────────────────────────────────────────────────


def test_a_robot_drives_straight_at_any_angle(quiet, run):
    warehouse = quiet(driving="curves", chargers=NO_TOP_UP)
    run(warehouse, 0.5)
    robot, tally = only(warehouse), warehouse.tally
    place(warehouse, robot, (5, 60))
    distance, turns = tally.distance, tally.turns
    robot.parking = (50, 67)
    run(warehouse, 20, lambda: robot.arrived)
    assert tally.distance - distance == pytest.approx(math.dist((5, 60), (50, 67)))
    assert tally.turns == turns


def test_robots_brake_in_time_for_every_curve_and_every_slower_floor(build):
    """With weak brakes and little grip, one cell would not be nearly enough for that."""
    warehouse = build(
        driving="curves",
        methods={"roads": "none", "zones": "fixed"},  # so the floor stays as it is
        robot_types={"standard": {"braking": 10.0, "cornering": 20.0}},
    )
    kind, tick = warehouse.settings.robot_types["standard"], warehouse.clock.tick_length
    braking, speeds, curves = kind.braking * tick**2, {}, 0
    for _ in range(60 * 40):
        warehouse.tick()
        for robot in warehouse.fleet:
            assert robot.velocity >= speeds.get(robot.number, 0.0) - braking - 1e-9
            speeds[robot.number] = robot.velocity
            if robot.path is None or robot.path.finished:
                continue
            here = robot.path.places[robot.path.at]
            most = kind.max_speed * SURFACE_SPEED[warehouse.floor.surfaces[here.cell[::-1]]]
            if here.bend:
                in_curve = max(math.sqrt(kind.cornering / here.bend), kind.min_speed)
                curves += in_curve < most
                most = min(most, in_curve)
            assert robot.velocity <= most * tick + braking + 1e-9  # it came here in this tick
    assert curves > 1000


def test_with_less_grip_a_robot_is_slower_around_a_corner(quiet, run):
    times = []
    for grip in (80.0, 20.0):
        warehouse = quiet(
            driving="curves", chargers=NO_TOP_UP, robot_types={"standard": {"cornering": grip}}
        )
        run(warehouse, 0.5)
        corner = {(x, 5) for x in range(40, 73)} | {(72, y) for y in range(5, 31)}
        warehouse.floor.set_chargers([c for c in product(range(80), range(70)) if c not in corner])
        start = warehouse.clock.now
        assert all_get_there(warehouse, [(40, 5)], [(72, 30)])
        assert only(warehouse).cell == (72, 30)
        times.append(warehouse.clock.now - start)
    assert times[0] < times[1]


def test_a_robot_on_its_way_over_its_new_goal_does_not_stop_dead(quiet, run):
    """It brakes as usual, and comes back."""
    warehouse = quiet(driving="curves", chargers=NO_TOP_UP)
    run(warehouse, 0.5)
    robot = only(warehouse)
    place(warehouse, robot, (10, 65))
    robot.parking = (60, 65)
    run(warehouse, 5, lambda: robot.cell == (30, 65))
    speed = robot.velocity
    robot.position = robot.parking = robot.cell
    warehouse.tick()
    kind, tick = robot.type, warehouse.clock.tick_length
    assert robot.velocity >= speed - kind.braking * tick**2 - 1e-9 > 0.0
    run(warehouse, 10, lambda: robot.parking is None)
    assert robot.position == (30, 65)


# ── Getting past each other ─────────────────────────────────────────────


def test_two_robots_in_a_line_get_past_each_other(quiet, run, driving):
    warehouse = quiet(driving=driving, robots=2)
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


def all_get_there(warehouse, places, goals, seconds=60):
    """Whether the robots, put on *places*, all come to their *goals*, however narrow the way.

    The floor has to be closed off with chargers that are not in use, so it is not in order itself.
    """
    robots = list(warehouse.fleet)
    for robot in robots:
        warehouse.fleet.let_go(robot)  # another one may have to begin there
    for robot, cell, goal in zip(robots, places, goals, strict=True):
        place(warehouse, robot, cell)
        robot.parking = goal
    on_their_way = set(robots)
    for _ in range(warehouse.clock.ticks_in(seconds)):
        for robot in robots:
            robot.battery = 100.0  # none of them goes off to charge
        warehouse.tick()
        of_the_floor = ("the floor has other chargers", "what is at")
        assert not [text for text in problems(warehouse) if not text.startswith(of_the_floor)]
        on_their_way = {robot for robot in on_their_way if robot.parking is not None}
        if not on_their_way:
            return True
    return False


@pytest.mark.parametrize("length", [5, 20])
@pytest.mark.parametrize(("left", "right"), [(1, 1), (2, 1), (4, 4)])
def test_queues_get_past_each_other_in_a_passage_one_cell_wide(
    quiet, run, driving, length, left, right
):
    """One queue backs out of it.  If they took turns at that, neither would ever get through."""
    warehouse = quiet(driving=driving, robots=left + right, chargers=NO_TOP_UP)
    run(warehouse, 10, lambda: len(warehouse.fleet) == left + right)
    end = 20 + length
    wall = [(x, y) for x in range(20, end) for y in range(70) if y != 5]
    warehouse.floor.set_chargers(wall)
    places = [(19 - i, 5) for i in range(left)] + [(end + i, 5) for i in range(right)]
    goals = [(end + 6, 1 + 2 * i) for i in range(left)] + [(13, 1 + 2 * i) for i in range(right)]
    assert all_get_there(warehouse, places, goals)


def dead_end(warehouse, length):
    """Close the floor from x = 20 on, but for a passage at y = 5.  The cells of that."""
    cells, width = [(20 + i, 5) for i in range(length)], warehouse.floor.width
    behind = [(x, y) for x in range(20, width) for y in range(70) if (x, y) not in cells]
    warehouse.floor.set_chargers(behind)
    return cells


@pytest.mark.parametrize("length", [6, 14])
@pytest.mark.parametrize(("inside", "outside"), [(1, 1), (3, 1), (1, 3), (3, 3)])
@pytest.mark.parametrize("inside_first", [True, False])
def test_robots_get_out_of_a_dead_end_that_others_want_to_enter(
    quiet, run, driving, length, inside, outside, inside_first
):
    """Those inside have nowhere to go, so the others back out, whatever their numbers."""
    robots = inside + outside
    warehouse = quiet(driving=driving, robots=robots, chargers=NO_TOP_UP)
    run(warehouse, 10, lambda: len(warehouse.fleet) == robots)
    passage = dead_end(warehouse, length)
    way_out = [(passage[-1 - i], (10, 1 + 2 * i)) for i in range(inside)]
    way_in = [((20 - i, 5), passage[-1 - i]) for i in range(outside)]
    trips = way_out + way_in if inside_first else way_in + way_out
    assert all_get_there(warehouse, *zip(*trips, strict=True))


@pytest.mark.parametrize("sleeper_first", [True, False])
def test_an_idle_robot_makes_way_in_a_dead_end(quiet, run, driving, sleeper_first):
    """Further in or just behind the other it would be in its way again."""
    warehouse = quiet(driving=driving, robots=2, chargers=NO_TOP_UP)
    run(warehouse, 10, lambda: len(warehouse.fleet) == 2)
    passage = dead_end(warehouse, 8)
    trips = [(passage[4], None), ((15, 5), passage[-1])]
    assert all_get_there(warehouse, *zip(*trips[:: 1 if sleeper_first else -1], strict=True))


def test_an_idle_robot_makes_way(quiet, run, driving):
    """Two rows of chargers leave one way through, and a robot stands in it."""
    warehouse = quiet(driving=driving, robots=2, chargers=NO_TOP_UP)
    run(warehouse, 0.5)
    rows = {(x, y) for x in range(21, 40) for y in (4, 6)}
    warehouse.floor.set_chargers(rows | {(30, y) for y in range(70) if y != 5})
    assert all_get_there(warehouse, [(20, 5), (30, 5)], [(39, 5), None])
    walker, sleeper = warehouse.fleet
    assert walker.cell == (39, 5)
    assert sleeper.cell != (30, 5)


@pytest.mark.parametrize("robots", [3, 5])
def test_a_robot_between_two_others_gets_out_of_a_passage(quiet, run, driving, robots):
    """A ring one cell wide along the wall.  Robot 0 has to give way to both of its neighbours.

    With five, one robot stays where another has to go back to, and has to be asked to move.
    """
    small = PLAIN | {"width": 20, "height": 20}
    warehouse = quiet(driving=driving, robots=robots, floor=small, chargers=NO_TOP_UP)
    run(warehouse, 10, lambda: len(warehouse.fleet) == robots)
    inner = {(x, y) for x in range(2, 18) for y in range(2, 18)}
    ring = {(x, y) for x in range(1, 19) for y in range(1, 19)} - inner
    warehouse.floor.set_chargers(sorted(ring - {(1, 4), (1, 10)}))
    places = [(14, 0), (15, 0), (11, 0), (10, 0), (12, 0)]
    goals = [(2, 19), (9, 0), (18, 0), (19, 7), (19, 5)]
    assert all_get_there(warehouse, places[:robots], goals[:robots])


def test_a_robot_that_stays_blocked_steps_around_what_is_in_its_way(quiet, run, driving):
    """Three robots stand side by side, and no other route is worth the way around them."""
    warehouse = quiet(driving=driving, robots=4, chargers=NO_TOP_UP)
    run(warehouse, 0.5)
    walker, *others = warehouse.fleet
    for y, other in enumerate(others, start=19):
        place(warehouse, other, (35, y))
        other.halt(warehouse.clock.ticks_in(60))
    place(warehouse, walker, (20, 20))
    walker.battery, walker.parking = 100.0, (50, 20)
    run(warehouse, 10, lambda: walker.cell == (50, 20))


# ── On any floor ────────────────────────────────────────────────────────

SIZE = 24


def maze(chance):
    """Passages one cell wide, that cross and end anywhere."""
    cells = set(product(range(10, 14), repeat=2))
    for _ in range(12):
        x, y = chance.choice(sorted(cells))
        dx, dy = chance.choice(((1, 0), (0, 1), (-1, 0), (0, -1)))
        way = ((x + dx * i, y + dy * i) for i in range(chance.randint(3, 8)))
        cells |= {(x, y) for x, y in way if 1 <= x < SIZE - 1 and 1 <= y < SIZE - 1}
    return cells


def clutter(chance):
    """Closed blocks everywhere, with gaps of all shapes, also diagonal ones."""
    cells, share = set(product(range(SIZE), repeat=2)), chance.choice((0.6, 0.7, 0.85))
    while len(cells) > share * SIZE**2:
        x, y = chance.randrange(SIZE), chance.randrange(SIZE)
        width, height = chance.choice(((1, 1), (1, 1), (1, 4), (4, 1), (2, 3)))
        cells -= set(product(range(x, x + width), range(y, y + height)))
    return largest_part(cells)


def largest_part(cells):
    """The most of *cells* that one can get to from each other."""
    parts = []
    while cells:
        part, edge = set(), [cells.pop()]
        while edge:
            x, y = edge.pop()
            part.add((x, y))
            beside = cells & {(x + dx, y + dy) for dx, dy in WAYS}
            cells -= beside
            edge += beside
        parts.append(part)
    return max(parts, key=len)


@pytest.mark.parametrize("seed", range(25))
@pytest.mark.parametrize("draw", [maze, clutter])
def test_nobody_gets_stuck_on_a_random_floor(quiet, run, driving, draw, seed):
    chance = Random(seed)
    cells, robots = sorted(draw(chance)), chance.choice((4, 8, 12))
    size = PLAIN | {"width": SIZE, "height": SIZE}
    warehouse = quiet(driving=driving, robots=robots, floor=size, chargers=NO_TOP_UP)
    run(warehouse, 10, lambda: len(warehouse.fleet) == robots)
    warehouse.floor.set_chargers(sorted(set(product(range(SIZE), repeat=2)) - set(cells)))
    assert all_get_there(warehouse, chance.sample(cells, robots), chance.sample(cells, robots))


def test_a_robot_leaves_its_charger(quiet, run, driving):
    warehouse = quiet(driving=driving, chargers=NO_TOP_UP)
    run(warehouse, 0.5)
    robot = only(warehouse)
    robot.battery = 30.0
    run(warehouse, 20, lambda: robot.docked)
    run(warehouse, 10, lambda: not robot.docked)
    robot.parking = (40, 65)
    run(warehouse, 20, lambda: robot.cell == (40, 65))


SMALL, TINY = {"width": 40, "height": 36}, {"width": 24, "height": 22}


@pytest.mark.parametrize(
    ("floor", "robots", "chargers", "seconds", "seed"),
    [
        (SMALL, 30, 10, 45, 4),
        (SMALL, 30, 10, 45, 7),
        (SMALL | PLAIN, 40, 10, 45, 1),
        (TINY | PLAIN, 12, 4, 65, 5),
    ],
)
def test_everybody_keeps_moving_on_a_crowded_floor(
    build, driving, floor, robots, chargers, seconds, seed
):
    """Past others at their chargers, side by side or along the wall, and at their packages, on
    narrow ways between other packages."""
    counts = {"robots": {"count": robots}, "chargers": {"count": chargers}}
    everybody_keeps_moving(build(seed=seed, driving=driving, floor=floor, **counts), seconds)


@pytest.mark.slow
@pytest.mark.parametrize(
    ("floor", "placing"), [*((floor, "nearest") for floor in FLOORS), ("small", "random")]
)
def test_nobody_stands_still_for_good_on_any_floor_that_is_measured(build, driving, floor, placing):
    """Also where import is often full, and when packages stand anywhere."""
    warehouse = build(seed=11, driving=driving, **FLOORS[floor])
    warehouse.use("placing", placing)
    everybody_keeps_moving(warehouse, 45)


def everybody_keeps_moving(warehouse, seconds):
    """Runs it, and fails if a robot with somewhere to go stands still for 5 seconds."""
    moved = {}
    for tick in range(warehouse.clock.ticks_in(seconds)):
        warehouse.tick()
        assert tick % 10 or problems(warehouse) == []
        for robot in warehouse.fleet:
            stays = robot.goal is None or robot.arrived or robot.docked or robot.pause > 0
            spot, since = moved.get(robot.number, (None, tick))
            if stays or robot.position != spot:
                moved[robot.number] = robot.position, tick
            else:
                assert tick - since < warehouse.clock.ticks_in(5), robot


@pytest.mark.parametrize(("first", "second"), list(permutations(DRIVING, 2)))
def test_the_way_of_driving_can_change_during_a_run(build, run, first, second):
    warehouse = build(driving=first)
    warehouse.run(30)
    before = warehouse.tally.collected
    warehouse.use("driving", second)
    run(warehouse, 30)
    assert warehouse.tally.collected > before + 10
