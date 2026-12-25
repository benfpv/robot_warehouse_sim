"""Buttons, painting and keys, used like a person does: by mouse events on the window."""

import math
import random
from itertools import combinations

import cv2
import numpy as np
import pytest
from consistency import problems

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.dashboard import Dashboard
from warehouse_sim.engine.floor import Zone, cells_of
from warehouse_sim.floors import FLOORS

LEFT, RIGHT = cv2.EVENT_FLAG_LBUTTON, cv2.EVENT_FLAG_RBUTTON
PRESS = {LEFT: cv2.EVENT_LBUTTONDOWN, RIGHT: cv2.EVENT_RBUTTONDOWN}
RELEASE = {LEFT: cv2.EVENT_LBUTTONUP, RIGHT: cv2.EVENT_RBUTTONUP}


class Person:
    """Someone at the window."""

    def __init__(self, dashboard: Dashboard):
        self.dashboard, self.mouse = dashboard, dashboard.controls.on_mouse

    def button(self, label, panel=None):
        """The button called *label*, on *panel* if there are several."""
        place = self.dashboard.layout.panels.get(panel)
        found = [
            b
            for b in self.dashboard.controls.buttons()
            if b.label == label and (place is None or (b.place.x, b.place.y) in place)
        ]
        assert len(found) == 1, f"{len(found)} buttons are called {label}"
        return found[0]

    def click(self, label, panel=None, event=cv2.EVENT_LBUTTONDOWN):
        place = self.button(label, panel).place
        x, y = place.x + place.width // 2, place.y + place.height // 2
        self.mouse(event, x, y, LEFT)
        self.mouse(cv2.EVENT_LBUTTONUP, x, y, 0)

    def spot(self, cell):
        """The first pixel of *cell* on the zone map."""
        place, floor = self.dashboard.layout.panels["zone map"], self.dashboard.warehouse.floor
        return (
            place.x + math.ceil(cell[0] * place.width / floor.width),
            place.y + math.ceil(cell[1] * place.height / floor.height),
        )

    def drag(self, *cells, button=LEFT):
        self.mouse(PRESS[button], *self.spot(cells[0]), button)
        for cell in cells[1:]:
            self.mouse(cv2.EVENT_MOUSEMOVE, *self.spot(cell), button)
        self.mouse(RELEASE[button], *self.spot(cells[-1]), 0)


@pytest.fixture
def person(quiet):
    return Person(Dashboard(quiet()))


def clear(person):
    floor = person.dashboard.warehouse.floor
    floor.replace_zones(np.zeros_like(floor.zones))
    return floor


def painted(floor, zone):
    return set(cells_of(floor.zones == zone))


# ── Buttons ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("job", "panel", "labels"),
    [
        ("charging", "charger list", {"ECO": "eco", "BAL": "balanced", "PERF": "performance"}),
        ("flow", "statistics", {"STDY": "steady", "BAL": "balanced", "THRU": "throughput"}),
        ("placing", "package list", {"RND": "random", "NEAR": "nearest", "EDGE": "zone_edge"}),
    ],
)
def test_the_method_buttons(person, job, panel, labels):
    for label, name in [*labels.items(), *labels.items()]:
        person.click(label, panel)
        assert person.dashboard.warehouse.chosen[job] == name
        assert [other for other in labels if person.button(other, panel).on] == [label]


def test_a_method_from_the_settings_gets_a_button(quiet):
    warehouse = quiet(flow_policies={"flood": {"per_robot": 9.0}})
    person = Person(Dashboard(warehouse))
    person.click("FLOO", "statistics")
    assert warehouse.chosen["flow"] == "flood"
    assert warehouse.flow.policy.per_robot == 9.0


def test_the_robot_buttons(person):
    fleet = person.dashboard.warehouse.fleet
    person.click("+")
    person.click("+", event=cv2.EVENT_LBUTTONDBLCLK)  # what a fast second click arrives as
    assert fleet.wanted == 3
    assert person.button("3", "robot list")
    for _ in range(5):
        person.click("-")
    assert fleet.wanted == 1
    for _ in range(80):
        person.click("+")
    assert fleet.wanted == fleet.most


def test_the_overlay_buttons(person):
    view = person.dashboard.view
    for label, name in {"HM": "show_heat", "RD": "show_roads", "PLZ": "show_plazas"}.items():
        assert getattr(view, name)
        person.click(label)
        assert not getattr(view, name)
        assert not person.button(label).on
        person.click(label)
        assert getattr(view, name)


def test_the_overlays_can_be_seen(build):
    dashboard = Dashboard(build(roads={"first_interval": 1.0}))
    person = Person(dashboard)
    dashboard.warehouse.run(90)
    place = dashboard.layout.panels["traffic"]
    above_the_buttons = slice(0, place.height - 20)
    pictures = [place.of(dashboard.draw())[above_the_buttons]]
    for label in ("HM", "RD", "PLZ"):
        person.click(label)
        pictures.append(place.of(dashboard.draw())[above_the_buttons])
    for a, b in combinations(pictures, 2):
        assert not np.array_equal(a, b)


def test_the_redraw_buttons(quiet):
    person = Person(Dashboard(quiet(dashboard={"redraws": 24})))
    limits = [15, 24, 30, 60]
    assert person.dashboard.view.redraws == 24
    for limit in limits:
        person.click(str(limit), "warehouse")
        assert person.dashboard.view.redraws == limit
        assert [n for n in limits if person.button(str(n), "warehouse").on] == [limit]


def test_the_button_for_rebalancing_zones(person):
    chosen = person.dashboard.warehouse.chosen
    assert chosen["zones"] == "fixed"
    person.click("AUTO")
    assert chosen["zones"] == "rebalance"
    assert person.button("AUTO").on
    person.click("AUTO")
    assert chosen["zones"] == "fixed"


@pytest.mark.parametrize("size", [[320, 280], [401, 353], [960, 840]])
def test_buttons_are_in_the_window_and_apart(quiet, size):
    warehouse = quiet(
        dashboard={"main_view": size, "redraws": 20},
        flow_policies={"flood": {}, "trickle": {}, "tidal": {}},
    )
    dashboard = Dashboard(warehouse)
    width, height = dashboard.layout.size
    buttons = dashboard.controls.buttons()
    covered = np.zeros((height, width), dtype=int)
    for button in buttons:
        assert button.place.width >= 10
        assert button.place.right <= width
        assert button.place.bottom <= height
        button.place.of(covered)[:] += 1
    assert covered.max() == 1


def test_a_click_beside_everything_does_nothing(person):
    dashboard = person.dashboard
    before = dict(dashboard.warehouse.chosen), dashboard.warehouse.floor.zones.copy()
    for panel in ("warehouse", "chargers", "robots", "flow", "fleet chart"):
        place = dashboard.layout.panels[panel]
        for event in (cv2.EVENT_LBUTTONDOWN, cv2.EVENT_RBUTTONDOWN):
            person.mouse(event, place.x + 5, place.y + place.height // 2, LEFT)
    assert dashboard.warehouse.chosen == before[0]
    assert np.array_equal(dashboard.warehouse.floor.zones, before[1])


# ── Painting ────────────────────────────────────────────────────────────


def test_what_is_clicked_is_what_is_painted(person):
    """The cell under the mouse gets the colour, for every zone and on both sides of the map."""
    floor = clear(person)
    for label, zone in (("IMP", Zone.IMPORT), ("STO", Zone.STORAGE), ("EXP", Zone.EXPORT)):
        person.click(label)
        for cell in [(40, 20 + zone), (77, 30 + zone), (60, 60 + zone)]:
            person.drag(cell)
            assert floor.zones[cell[1], cell[0]] == zone
            x, y = person.spot(cell)
            assert tuple(person.dashboard.draw()[y, x]) == theme.ZONE_MAP[zone]
        assert len(painted(floor, zone)) == 3
    person.click("CLR")
    person.drag((40, 20 + Zone.IMPORT))
    assert len(painted(floor, Zone.IMPORT)) == 2


@pytest.mark.parametrize("brush", [1, 3, 5])
def test_the_brush_is_as_wide_as_it_says(quiet, brush):
    person = Person(Dashboard(quiet(robots=8)))  # so that no other button says 1, 3 or 5
    floor = clear(person)
    person.click(str(brush))
    person.drag((40, 35))
    reach = range(-(brush // 2), brush // 2 + 1)
    assert painted(floor, Zone.IMPORT) == {(40 + dx, 35 + dy) for dx in reach for dy in reach}


def test_a_fast_drag_leaves_no_gaps_and_the_right_button_erases(person):
    floor = clear(person)
    person.drag((10, 40), (60, 40), (60, 60))
    way = {(x, 40) for x in range(10, 61)} | {(60, y) for y in range(40, 61)}
    assert painted(floor, Zone.IMPORT) == way
    person.drag((10, 40), (60, 40), button=RIGHT)
    assert painted(floor, Zone.IMPORT) == {(60, y) for y in range(41, 61)}


def test_only_a_drag_that_began_on_the_map_paints(person):
    floor, inside = clear(person), person.spot((40, 40))
    person.mouse(cv2.EVENT_LBUTTONDOWN, 5, 300, LEFT)  # in another panel
    person.mouse(cv2.EVENT_MOUSEMOVE, *inside, LEFT)
    person.mouse(cv2.EVENT_LBUTTONUP, *inside, 0)
    person.mouse(cv2.EVENT_MOUSEMOVE, *inside, 0)
    assert not floor.zones.any()

    person.mouse(cv2.EVENT_LBUTTONDOWN, *person.spot((20, 50)), LEFT)
    person.mouse(cv2.EVENT_MOUSEMOVE, 5, 5, LEFT)  # out of the map ...
    person.mouse(cv2.EVENT_MOUSEMOVE, *person.spot((60, 50)), LEFT)  # ... and in elsewhere
    assert painted(floor, Zone.IMPORT) == {(20, 50), (60, 50)}
    person.mouse(cv2.EVENT_MOUSEMOVE, *person.spot((60, 55)), 0)  # let go of outside the window
    person.mouse(cv2.EVENT_MOUSEMOVE, *person.spot((60, 60)), LEFT)
    assert painted(floor, Zone.IMPORT) == {(20, 50), (60, 50)}


def test_one_mouse_button_does_not_end_the_stroke_of_the_other(person):
    floor, both = clear(person), LEFT | RIGHT
    person.mouse(PRESS[LEFT], *person.spot((10, 50)), LEFT)
    person.mouse(PRESS[RIGHT], 5, 300, both)  # in another panel
    person.mouse(RELEASE[RIGHT], 5, 300, LEFT)
    person.mouse(cv2.EVENT_MOUSEMOVE, *person.spot((50, 50)), LEFT)
    person.mouse(RELEASE[LEFT], *person.spot((50, 50)), 0)
    assert painted(floor, Zone.IMPORT) == {(x, 50) for x in range(10, 51)}

    clear(person)
    person.mouse(PRESS[LEFT], *person.spot((10, 60)), LEFT)
    person.mouse(cv2.EVENT_MOUSEMOVE, *person.spot((50, 60)), LEFT)
    person.mouse(PRESS[RIGHT], *person.spot((50, 60)), both)  # erases from here on
    person.mouse(RELEASE[LEFT], *person.spot((50, 60)), RIGHT)
    person.mouse(cv2.EVENT_MOUSEMOVE, *person.spot((30, 60)), RIGHT)
    assert painted(floor, Zone.IMPORT) == {(x, 60) for x in range(10, 30)}


# ── Keys ────────────────────────────────────────────────────────────────


def test_escape_closes_and_other_keys_do_not(person):
    controls = person.dashboard.controls
    for key in range(256):
        if key != 27:
            controls.on_key(key)
    assert not controls.closing
    controls.on_key(27)
    assert controls.closing


def test_l_loads_the_maps_again_unless_one_is_broken(quiet, tmp_path, caplog):
    path = tmp_path / "zones.png"
    person = Person(Dashboard(quiet(floor={"zone_map": str(path), "charger_map": "none"})))
    floor = person.dashboard.warehouse.floor
    green = cv2.imencode(".png", np.full((7, 8, 3), (0, 200, 0), dtype=np.uint8))[1]
    path.write_bytes(green.tobytes())
    person.dashboard.controls.on_key(ord("l"))
    assert (floor.zones == Zone.IMPORT).all()
    path.write_bytes(green.tobytes()[:5])  # as while it is being saved
    person.dashboard.controls.on_key(ord("l"))
    assert (floor.zones == Zone.IMPORT).all()
    assert "zones.png is not a picture" in caplog.text


# ── Everything at once ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("where", "seed"),
    [
        *(("supplied", seed) for seed in range(6)),
        *(pytest.param("small", seed, marks=pytest.mark.slow) for seed in range(6, 9)),
    ],
)
def test_nothing_a_person_does_breaks_it(build, where, seed):
    """Random clicks, drags and keys, with everything checked after every tick."""
    draw = random.Random(seed)
    dashboard = Dashboard(build(seed=seed, roads={"first_interval": 1.0}, **FLOORS[where]))
    person, floor = Person(dashboard), dashboard.warehouse.floor

    def cell():
        return draw.randrange(floor.width), draw.randrange(floor.height)

    for _ in range(40 * 50):
        dashboard.tick()
        assert problems(dashboard.warehouse) == []
        if draw.random() < 0.10:
            choice = draw.choice(dashboard.controls.buttons())
            person.mouse(cv2.EVENT_LBUTTONDOWN, choice.place.x + 2, choice.place.y + 2, LEFT)
        elif draw.random() < 0.05:
            ways = [cell() for _ in range(draw.randint(1, 4))]
            person.drag(*ways, button=draw.choice([LEFT, RIGHT]))
        elif draw.random() < 0.003:
            dashboard.controls.on_key(ord("l"))
        if draw.random() < 0.02:
            dashboard.draw()
