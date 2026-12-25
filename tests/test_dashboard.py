"""The pictures: every figure agrees with the simulation, and drawing changes nothing."""

from itertools import combinations, product

import numpy as np
import pytest
from consistency import fingerprint

from warehouse_sim.dashboard import frame, history, theme, widgets, words
from warehouse_sim.dashboard.dashboard import Dashboard
from warehouse_sim.dashboard.layout import Layout, Rect
from warehouse_sim.dashboard.panels import PANELS
from warehouse_sim.dashboard.panels.deadlines import Band, band_of
from warehouse_sim.engine.floor import STORING_ZONES, Zone
from warehouse_sim.engine.packages import State
from warehouse_sim.engine.paths import REACH
from warehouse_sim.engine.robots import Activity, Group
from warehouse_sim.engine.warehouse import methods
from warehouse_sim.settings import Settings


def ticked(dashboard, seconds):
    for _ in range(dashboard.warehouse.clock.ticks_in(seconds)):
        dashboard.tick()
    return dashboard


# ── Figures ─────────────────────────────────────────────────────────────


def test_figures_agree_with_each_other(build):
    """Whatever two panels both show has to be the same in both."""
    warehouse = build(robots={"count": 24}, chargers={"count": 6}, arrivals={"per_minute": 200.0})
    seen = set()
    for moment in range(300):
        warehouse.run(0.3 if moment > 20 else 0.025)  # every tick at first, while robots come in
        now = frame.take(warehouse)
        figures = now.figures
        everywhere = (*now.packages, *now.outside)
        assert figures["inside"] == len(now.packages)
        assert figures["outside"] == len(now.outside)
        assert figures["entered"] == figures["collected"] + figures["inside"]
        assert sum(figures[g.value] for g in Group) == figures["robots"] == len(now.robots)
        assert figures["charging"] == sum(c.charging for c in now.chargers)
        assert figures["spare"] == warehouse.flow.spare <= figures["idle"]
        taken = sum(charger.robot is not None for charger in now.chargers)
        assert now.pressure_now == taken / len(now.chargers)
        assert figures["limit"] <= now.highest_limit
        assert figures["late now"] == sum(p.late for p in everywhere)
        overdue = [p for p in everywhere if band_of(p, now.urgent_time) is Band.OVERDUE]
        assert figures["late now"] == len(overdue)
        for zone in STORING_ZONES:
            standing = [p for p in now.packages if p.zone is zone and p.state is not State.CARRIED]
            assert figures[zone.name] == now.zone[zone].packages == len(standing)
            assert now.zone[zone].robots == sum(r.zone is zone for r in now.robots)
            assert now.zone[zone].cells == (now.areas == zone).sum()
        carried = [p for p in now.packages if p.state is State.CARRIED]
        assert len(carried) == sum(r.carrying for r in now.robots)
        assert sum(z.capacity for z in now.zone.values()) == now.capacity
        seen |= {g for g in Group if figures[g.value]}
    assert {Group.WORKING, Group.CHARGING, Group.TO_CHARGER} <= seen


def test_figures_are_those_of_the_simulation(build):
    """Worked out again here from what happened, with more packages than there is room for."""
    warehouse = build(
        seed=8,
        robots={"count": 24},
        methods={"arrivals": "steady", "charging": "eco", "flow": "steady"},
        arrivals={"per_minute": 900.0},
    )
    entered_at, made = {}, []
    maker = warehouse.receiving._method._maker
    make = maker.make
    maker.make = lambda: made.append(make()) or made[-1]  # every package, the refused ones too
    for _ in range(90 * 40):
        warehouse.tick()
        for robot in warehouse.fleet:
            entered_at.setdefault(robot.number, warehouse.clock.now)
    now, tally = frame.take(warehouse), warehouse.tally

    assert now.now == pytest.approx(90)
    assert (now.seed, now.figures["ticks"]) == (8, 90 * 40)
    assert (now.chosen["charging"], now.chosen["flow"]) == ("eco", "steady")
    assert now.turned_away == tally.turned_away > 100
    due = sum(package.deadline <= now.now - warehouse.clock.tick_length for package in made)
    assert now.on_time == tally.on_time / due
    assert 0 < now.on_time < 1
    assert now.figures["late"] == tally.due - tally.on_time

    assert now.per_robot == 3.0
    assert now.figures["limit"] == now.limit == warehouse.flow.limit
    assert 0 < now.limit <= now.highest_limit == warehouse.flow.highest

    power = warehouse.power
    assert now.slow_level == 25.0
    assert (now.threshold, now.threshold_target) == (power.threshold, power.threshold_target)
    assert 40 <= now.threshold <= 55
    assert (now.pressure, now.saving) == (power.pressure, power.saving)
    in_use = sum(charger.robot is not None for charger in now.chargers)
    assert now.pressure_now == in_use / len(now.chargers)

    arrived_at = {p.number: p.arrived_at for p in (*warehouse.stock, *warehouse.receiving.waiting)}
    assert len(arrived_at) == len(now.packages) + len(now.outside)
    for package in (*now.packages, *now.outside):
        assert package.age == pytest.approx(90 - arrived_at[package.number])
    for robot in now.robots:
        assert robot.age == pytest.approx(now.now - entered_at[robot.number], abs=0.03)

    before = {robot.number: robot.battery for robot in now.robots}
    drains = {robot.number: robot.drain for robot in now.robots if robot.group is Group.WORKING}
    warehouse.tick()
    after = {robot.number: robot.battery for robot in warehouse.fleet}
    same = [n for n in drains if (before[n] - after[n]) * 40 == pytest.approx(drains[n], rel=0.02)]
    assert len(same) > len(drains) / 2  # the others began something else in that tick


@pytest.mark.parametrize("rows", [1, 2, 6])
def test_a_zone_is_full_when_no_more_fit_and_never_more_than_that(quiet, fill, rows):
    """Then a road is laid under half of it, where the packages stay.  One cell in four of a row
    has to stay free, and in a wide zone some more."""
    warehouse = quiet()
    warehouse.floor.zones[:] = Zone.NONE
    warehouse.paint(product(range(20, 60), range(30, 30 + rows)), Zone.EXPORT)
    fill(warehouse, Zone.EXPORT)
    inside = len(warehouse.stock)
    assert inside == 30 * rows if rows < 3 else inside < 30 * rows
    roads = np.zeros_like(warehouse.floor.roads)
    for _ in range(2):
        export = frame.take(warehouse).zone[Zone.EXPORT]
        assert (export.packages, export.capacity, export.share) == (inside, inside, 1.0)
        roads[30:36, 20:40] = 1
        warehouse.floor.set_roads(roads, warehouse.floor.plazas)


def test_no_route_is_drawn_for_a_robot_that_stopped_on_the_way(quiet, run):
    """From cell to cell, its package can be sent to the very cell it is on.  Afterwards it finds a
    new route."""
    warehouse = quiet(driving="cells", chargers={"top_up_pressure": 0.0})
    run(warehouse, 0.5)
    (robot,) = warehouse.fleet
    robot.parking = (40, 30)
    run(warehouse, 5, lambda: len(robot.route) > 5)
    robot.halt(warehouse.clock.ticks_in(1))
    assert frame.take(warehouse).robots[0].way == (robot.cell,)
    run(warehouse, 20, lambda: robot.cell == (40, 30))


def test_a_charger_is_taken_until_the_robot_on_it_can_leave(quiet):
    """While it undocks as well, or the charger would look free with a robot standing on it."""
    warehouse = quiet()
    warehouse.run(1)
    (robot,) = warehouse.fleet
    robot.battery, seen = 25.0, []
    while Activity.UNDOCKING not in seen or robot.activity is Activity.UNDOCKING:
        warehouse.tick()
        seen.append(robot.activity)
        assert (robot.group is Group.CHARGING) == robot.docked
        assert warehouse.chargers.in_use == (robot.group in (Group.CHARGING, Group.TO_CHARGER))
        assert len(seen) < 40 * 40
    assert seen.count(Activity.UNDOCKING) == pytest.approx(40, abs=1)  # its handling time
    assert robot.battery >= 98.0
    assert (robot.charger, robot.pause) == (None, 0)


def test_the_most_urgent_package_comes_first(build):
    warehouse = build()
    warehouse.run(20)
    left = [p.time_left for p in frame.take(warehouse).packages]
    assert len(left) > 20
    assert left == sorted(left)


def test_the_speed_of_each_step_of_a_route_is_known(build, driving):
    warehouse = build(driving=driving)
    warehouse.run(20)
    robots = [r for r in frame.take(warehouse).robots if len(r.way) > 1]
    assert robots
    for robot in robots:
        assert len(robot.speeds) == len(robot.way) - 1
        assert all(0 < speed <= 1 for speed in robot.speeds)


# ── Drawing ─────────────────────────────────────────────────────────────


def test_drawing_changes_nothing(build):
    watched, alone = Dashboard(build(seed=4)), Dashboard(build(seed=4))
    for _ in range(40):
        ticked(watched, 0.5)
        watched.draw()
        ticked(alone, 0.5)
    assert np.array_equal(watched.draw(), watched.draw())
    assert fingerprint(watched.warehouse) == fingerprint(alone.warehouse)


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"dashboard": {"main_view": [401, 353]}},
        {"dashboard": {"main_view": [960, 840]}},
        {"floor": {"width": 160, "height": 140}, "chargers": {"count": 30}},
        {"floor": {"width": 30, "height": 100}, "zones": {"smallest": 10}},
        {"robots": {"count": 60}, "arrivals": {"per_minute": 900.0}},
        {"robots": {"count": 1}, "chargers": {"count": 1}},
        {"methods": {"zones": "fixed", "roads": "none", "arrivals": "steady"}},
    ],
)
def test_every_kind_of_warehouse_can_be_drawn(build, values):
    dashboard = Dashboard(build(**values))
    width, height = dashboard.layout.size
    first = dashboard.draw()  # before the first tick there is next to nothing to show
    assert first.shape == (height, width, 3)
    later = ticked(dashboard, 25).draw()
    assert later.shape == first.shape
    for name, place in dashboard.layout.panels.items():
        assert not np.array_equal(place.of(later), place.of(first)), name


def test_without_any_zone_there_is_still_a_picture(build):
    dashboard = Dashboard(build())
    ticked(dashboard, 5)
    floor = dashboard.warehouse.settings.floor
    everywhere = [(x, y) for x in range(floor.width) for y in range(floor.height)]
    dashboard.warehouse.paint(everywhere, Zone.NONE)
    ticked(dashboard, 5).draw()


@pytest.mark.parametrize("size", [(80, 70), (200, 175), (400, 350)])
def test_nothing_is_lost_on_a_large_floor(size):
    """Every cell has its place in a small view, however many share a pixel."""
    width, height = size
    for x, y in [(0, 0), (1, 1), (width // 2, 3), (width - 2, height - 2), (width - 1, height - 1)]:
        picture = np.zeros((140, 160, 3), dtype=np.uint8)
        widgets.FloorPicture(picture, width, height).dot((x, y), (255, 255, 255))
        ys, xs = np.nonzero(picture[..., 0])
        assert len(xs) >= 1
        assert abs(xs.mean() / 160 - (x + 0.5) / width) < 0.01
        assert abs(ys.mean() / 140 - (y + 0.5) / height) < 0.01


def test_a_dot_fills_the_same_pixels_as_its_cell():
    cells = np.arange(1, 7 * 9 + 1, dtype=np.uint8).reshape(7, 9)
    for shape in [(70, 90), (64, 100), (33, 47)]:
        whole = np.zeros((*shape, 3), dtype=np.uint8)
        widgets.FloorPicture(whole, 9, 7).show(np.repeat(cells[..., np.newaxis], 3, axis=2))
        dotted = np.zeros_like(whole)
        floor = widgets.FloorPicture(dotted, 9, 7)
        for x in range(9):
            for y in range(7):
                floor.dot((x, y), (int(cells[y, x]),) * 3)
        assert np.array_equal(whole, dotted)


@pytest.mark.parametrize("scale", [4, 12, 30])
def test_robots_and_things_are_drawn_as_large_as_they_are(scale):
    """So nothing is drawn on top of what it only drives past."""

    def light(draw):
        picture = np.zeros((9 * scale, 9 * scale, 3), dtype=np.uint8)
        draw(widgets.FloorPicture(picture, 9, 9))
        return picture.max(axis=2) / 255.0

    robot = light(lambda floor: floor.robot((4, 4))) * 255.0 / max(theme.ROBOT)
    thing = light(lambda floor: floor.thing((4, 4), (255, 255, 255)))
    for shape in (robot, thing):
        across = shape[int(4.5 * scale)].sum() / scale
        assert across == pytest.approx(2.0 * REACH, abs=1.0 / scale)
    beside = light(lambda floor: floor.thing((5, 5), (255, 255, 255)))  # at its corner
    assert (np.minimum(thing, beside) < 0.5).all()


def test_a_robot_that_drives_past_a_package_does_not_cover_it(build):
    """In the main view, enlarged, every package that no robot comes for or leaves is there."""
    dashboard = Dashboard(build(seed=2, dashboard={"main_view": [960, 840]}))
    seen = 0
    for _ in range(20):
        ticked(dashboard, 1)
        view = dashboard.layout.panels["warehouse"].of(dashboard.draw())
        warehouse = dashboard.warehouse
        visited = {cell for r in warehouse.fleet for cell in (r.goal, r.trip_from)}
        for package in warehouse.stock:
            x, y = package.cell
            if package.state is State.CARRIED or package.cell in visited or y < 6 or y > 56:
                continue  # with a robot, or behind the words
            middle = view[y * 12 + 4 : y * 12 + 8, x * 12 + 4 : x * 12 + 8]
            assert not (middle == theme.ROBOT).all(axis=2).any()
            seen += 1
    assert seen > 500


def test_a_fleet_too_large_for_the_batteries_says_so(build):
    dashboard = Dashboard(build(robots={"count": 60}))
    ticked(dashboard, 25)
    place = dashboard.layout.panels["batteries"]
    bars = place.of(dashboard.draw())[24:]
    robots = sorted(frame.take(dashboard.warehouse).robots, key=lambda r: r.battery)
    assert len(robots) > len(bars)
    for robot, row in zip(robots[:30], bars, strict=False):  # those below are behind the text
        length = round(robot.battery / 100 * (place.width - 22))
        colour = theme.battery_colour(robot.battery, 20.0)
        assert tuple(row[max(length // 4, 1)]) in {colour, (60, 60, 180)}  # however short


def test_the_charts_stay_readable_in_a_long_run(build):
    """Totals are drawn from the left edge on, and robots on the scale of the largest fleet."""
    dashboard = ticked(Dashboard(build()), 2)
    now = dict(frame.figures(dashboard.warehouse))
    for second in range(history.LENGTH + 10):
        many = {"entered": 1e7 + second, "robots": 40 if second < 1000 else 5, "working": 0}
        dashboard.history.add({**now, **many, "working": 20 if second < 1000 else 5})
    picture = dashboard.draw()

    def line(name, colour):
        ys, xs = np.nonzero((dashboard.layout.panels[name].of(picture) == colour).all(axis=2))
        return {x: ys[xs == x].min() for x in set(xs)}

    imported = line("packages chart", (60, 200, 60))
    assert imported[2] - imported[max(imported)] > 100
    working = line("fleet chart", (60, 180, 60))
    height = dashboard.layout.panels["fleet chart"].height
    assert working[2] == pytest.approx(height / 2, abs=4)
    assert working[max(working)] == pytest.approx(height * 7 / 8, abs=4)


def test_names_with_accents_are_readable(build, tmp_path):
    header = "street_address,city,province,zipcode\n"
    (tmp_path / "a.csv").write_text(header + "1 Rue X,Montréal,QC,H1H\n", encoding="utf-8")
    warehouse = build(packages={"addresses": str(tmp_path / "a.csv")})
    warehouse.run(3)
    assert {p.city for p in frame.take(warehouse).packages} == {"Montreal"}
    assert words.plain("Übung") == "Ubung"
    assert words.plain("Київ") == "????"


def test_added_methods_can_be_told_apart():
    labels = [
        theme.method_style("charging", name).label
        for name in ("night_eco", "night_fast", "nightly", "über")
    ]
    assert labels == ["NIEC", "NIFA", "NIGH", "UBER"]


@pytest.mark.parametrize("size", [widgets.TEXT, widgets.SMALL, widgets.LARGE])
def test_no_two_digits_look_the_same(size):
    pictures = []
    for digit in "0123456789":
        picture = np.zeros((12, 12), dtype=np.uint8)
        widgets.write(picture, digit, 2, 10, 255, size)
        pictures.append(picture)
    for a, b in combinations(pictures, 2):
        assert not np.array_equal(a, b)


@pytest.mark.parametrize("size", [(320, 280), (321, 281), (400, 300), (641, 563), (1280, 1120)])
def test_panels_fill_the_window_and_do_not_overlap(size):
    layout = Layout(size)
    assert set(layout.panels) == set(PANELS)
    places = [*layout.panels.values(), layout.zone_choices, layout.brushes]
    width, height = layout.size
    covered = np.zeros((height, width), dtype=int)
    for place in places:
        assert place.right <= width
        assert place.bottom <= height
        place.of(covered)[:] += 1
    assert covered.max() == 1
    missing = np.argwhere(covered == 0)
    assert len(missing) <= width + height  # an odd size may leave a line over


def test_every_activity_and_method_has_a_name():
    assert set(theme.ACTIVITY_SHORT) == set(Activity)
    assert set(theme.GROUP_COLOUR) == set(Group)
    for job, names in methods(Settings()).items():
        for name in names:
            assert theme.method_style(job, name).label
    for job in ("charging", "flow", "placing"):
        known = [theme.method_style(job, name) for name in methods(Settings())[job]]
        assert all(style.hint != "from the settings" for style in known)
        assert len({style.label for style in known}) == len(known)


# ── The pieces ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (0, "0s"),
        (59.9, "59s"),
        (60, "1min"),
        (125, "2mins 5s"),
        (3605, "1hr"),
        (7320, "2hrs 2mins"),
        (90_000, "1d 1hr"),
    ],
)
def test_durations(seconds, text):
    assert words.duration(seconds) == text


@pytest.mark.parametrize(
    ("seconds", "text"), [(-3, "0s"), (59, "59s"), (125, "2m5s"), (7320, "2h2m"), (90_000, "1d1h")]
)
def test_ages(seconds, text):
    assert words.age(seconds) == text


@pytest.mark.parametrize(
    ("value", "text"),
    [(0, "0"), (9999, "9999"), (12_345, "12.3K"), (999_949, "999.9K"), (1_500_000, "1.5M")],
)
def test_numbers(value, text):
    assert words.number(value) == text


@pytest.mark.parametrize(
    ("value", "text"), [(0.01, "0/s"), (-0.01, "0/s"), (1.5, "+1.5/s"), (-22.4, "-22/s")]
)
def test_rates(value, text):
    assert words.rate(value) == text


def test_text_that_is_too_long_is_cut_to_fit():
    text = "a rather long name for a small panel"
    for room in range(0, 250, 7):
        shown = widgets.fitted(text, room)
        assert shown == "" or widgets.size(shown)[0] <= room
        assert shown in (text, "") or shown.endswith("..")


def test_a_line_of_text_never_leaves_its_panel():
    picture = np.zeros((20, 60, 3), dtype=np.uint8)
    line = widgets.Line(picture, 2, 12)
    for _ in range(9):
        line.add("package", (255, 255, 255))
    assert picture.any()
    assert not picture[:, -2:].any()


def test_history_keeps_the_last_samples_and_no_more():
    kept = history.History()
    assert len(kept.of("a")) == 0
    assert kept.rate("a") == 0
    for i in range(history.LENGTH + 500):
        kept.add({"a": i, "b": 3 * i})
    assert kept.count == kept.span == len(kept.of("a")) == history.LENGTH
    assert kept.of("a")[0] == 500
    assert kept.of("b")[-1] == 3 * (history.LENGTH + 499)
    assert kept.rate("b") == pytest.approx(3)


def test_history_has_a_sample_for_each_simulated_second(build):
    dashboard = ticked(Dashboard(build(simulation={"tick_rate": 50})), 12)
    assert dashboard.history.count == 12
    assert list(np.diff(dashboard.history.of("ticks"))) == [50] * 11


def test_a_chart_draws_a_rising_line_from_left_to_right():
    picture = np.zeros((100, 200, 3), dtype=np.uint8)
    values = np.arange(50, dtype=float)
    line = widgets.Series(values, (0, 0, 255), "", "s")
    widgets.line_chart(picture, "", [line], span=50)
    ys, xs = np.nonzero(picture[..., 2] == 255)
    assert xs.min() <= 2
    assert xs.max() >= 197
    assert ys[xs == xs.min()].max() > 90
    assert ys[xs == xs.max()].min() < 10


def test_parts_of_a_split_have_no_gaps():
    whole = Rect(3, 5, 101, 47)
    across, down = whole.split_across(4), whole.split_down(6)
    assert sum(part.width for part in across) == whole.width
    assert sum(part.height for part in down) == whole.height
    for parts in (across, down):
        for a, b in combinations(parts, 2):
            assert not any((x, y) in b for x in (a.x, a.right - 1) for y in (a.y, a.bottom - 1))
