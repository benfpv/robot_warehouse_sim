"""The building: maps, zones, roads and chargers."""

from itertools import combinations

import cv2
import numpy as np
import pytest
from conftest import PLAIN

from warehouse_sim.engine import maps, roads
from warehouse_sim.engine.floor import STORING_ZONES, Floor, Zone, cells_of
from warehouse_sim.engine.packages import State
from warehouse_sim.engine.robots import Activity
from warehouse_sim.settings import Settings, SettingsError

# ── Maps ────────────────────────────────────────────────────────────────


def save(path, picture):
    ok, data = cv2.imencode(".png", np.array(picture, dtype=np.uint8))
    assert ok
    path.write_bytes(data.tobytes())


def picture_of(*colours):
    """A 10 by 10 picture for each colour, given as (blue, green, red), side by side."""
    return np.concatenate([np.full((10, 10, 3), colour) for colour in colours], axis=1)


@pytest.mark.parametrize(
    ("colour", "zone"),
    [
        ((0, 200, 0), Zone.IMPORT),
        ((200, 0, 0), Zone.STORAGE),
        ((200, 200, 0), Zone.STORAGE),
        ((0, 0, 200), Zone.EXPORT),
        ((60, 0, 220), Zone.EXPORT),
        ((255, 255, 255), Zone.NONE),
        ((128, 128, 128), Zone.NONE),
        ((0, 0, 0), Zone.NONE),
        ((0, 200, 200), Zone.NONE),
    ],
)
def test_the_colours_of_a_zone_map(tmp_path, colour, zone):
    save(tmp_path / "zones.png", picture_of(colour))
    settings = Settings().changed({"floor": {"zone_map": str(tmp_path / "zones.png")}})
    assert (maps.load(settings).zones == zone).all()


def test_a_map_of_any_size_is_stretched_over_the_floor(tmp_path):
    save(tmp_path / "zones.png", picture_of((0, 200, 0), (0, 0, 200)))
    values = {"zone_map": str(tmp_path / "zones.png"), "width": 60, "height": 40}
    zones = maps.load(Settings().changed({"floor": values})).zones
    assert zones.shape == (40, 60)
    assert (zones[:, :30] == Zone.IMPORT).all()
    assert (zones[:, 30:] == Zone.EXPORT).all()


def test_the_maps_that_come_with_it_have_every_zone():
    plan = maps.load(Settings())
    assert all((plan.zones == zone).sum() > 200 for zone in STORING_ZONES)
    assert len(plan.chargers) >= Settings().chargers.count
    assert len(plan.robots) >= Settings().robots.most


def test_without_a_map_there_is_a_default(tmp_path):
    missing = str(tmp_path / "zones.png")
    plan = maps.load(Settings().changed({"floor": {"zone_map": missing, "charger_map": missing}}))
    assert np.array_equal(plan.zones, maps.bands(80, 70))
    assert set(plan.chargers) == set(maps.ring(80, 70, inset=1))


@pytest.mark.parametrize("size", [(10, 10), (80, 11), (11, 80), (400, 350)])
def test_the_default_zones_are_there_on_every_floor(size):
    zones = maps.bands(*size)
    assert len({int((zones == zone).sum()) for zone in STORING_ZONES}) == 1
    assert (zones == Zone.EXPORT).any()


@pytest.mark.parametrize("content", [b"", b"this is not a picture"])
def test_a_map_that_is_not_a_picture_is_named(tmp_path, content):
    path = tmp_path / "zones.png"
    path.write_bytes(content)
    with pytest.raises(SettingsError, match=r"zones\.png is not a picture"):
        maps.load(Settings().changed({"floor": {"zone_map": str(path)}}))


def test_a_new_charger_map_moves_the_chargers(build, run, tmp_path):
    path = tmp_path / "chargers.png"
    left, right = np.zeros((70, 80, 3)), np.zeros((70, 80, 3))
    left[10:20, 5:10] = right[40:50, 70:75] = (0, 220, 220)
    save(path, left)
    warehouse = build(floor={"charger_map": str(path)}, robots={"count": 6})
    run(warehouse, 45, lambda: any(r.docked for r in warehouse.fleet))
    assert all(c.cell[0] < 10 for c in warehouse.chargers)
    save(path, right)
    warehouse.reload_maps()
    run(warehouse, 5)
    assert len(warehouse.chargers) == warehouse.settings.chargers.count
    assert all(c.cell[0] >= 70 for c in warehouse.chargers)
    run(warehouse, 40, lambda: any(r.docked for r in warehouse.fleet))


# ── Zones ───────────────────────────────────────────────────────────────


def test_a_zone_comes_back_when_the_road_over_it_goes():
    floor = Floor(20, 20)
    floor.paint(cells_of(np.ones((20, 20), dtype=bool)), Zone.STORAGE)
    roads, plazas = np.zeros((20, 20), dtype=np.uint8), np.zeros((20, 20), dtype=bool)
    roads[5, :] = 2
    plazas[10:12, 10:12] = True
    floor.set_roads(roads, plazas)
    assert floor.size(Zone.STORAGE) == 400 - 20 - 4
    floor.paint([(3, 5)], Zone.EXPORT)  # painting under a road is remembered as well
    assert floor.area((3, 5)) is Zone.NONE
    floor.set_roads(np.zeros_like(roads), np.zeros_like(plazas))
    assert floor.area((3, 5)) is Zone.EXPORT
    assert floor.size(Zone.STORAGE) == 399


def test_cells_outside_the_floor_cannot_be_painted():
    floor = Floor(20, 20)
    floor.paint([(-1, 3), (20, 3), (3, 20)], Zone.STORAGE)
    assert floor.size(Zone.STORAGE) == 0


def test_a_full_zone_grows_at_the_cost_of_an_empty_one(quiet, fill):
    warehouse = quiet(methods={"arrivals": "steady", "roads": "none"})
    before = {zone: warehouse.floor.size(zone) for zone in STORING_ZONES}
    fill(warehouse, Zone.STORAGE)
    warehouse.run(10)
    after = {zone: warehouse.floor.size(zone) for zone in STORING_ZONES}
    assert after[Zone.STORAGE] > before[Zone.STORAGE]
    assert sum(after.values()) == sum(before.values())
    assert warehouse.zones.last_change


def test_a_full_zone_grows_even_if_the_emptiest_one_is_not_beside_it(quiet, put, fill):
    """Export is full, and only touches storage, which has a few packages; import has none."""
    warehouse = quiet(methods={"arrivals": "steady", "roads": "none"})
    before = {zone: warehouse.floor.size(zone) for zone in STORING_ZONES}
    fill(warehouse, Zone.EXPORT, seconds=800)
    for x in range(20, 40):
        put(warehouse, (x, 30), 800)
    warehouse.run(20)
    after = {zone: warehouse.floor.size(zone) for zone in STORING_ZONES}
    assert after[Zone.EXPORT] > before[Zone.EXPORT]
    assert after[Zone.STORAGE] < before[Zone.STORAGE]
    assert after[Zone.IMPORT] == before[Zone.IMPORT]


def test_import_only_grows_while_packages_wait_outside(quiet, fill):
    """It is full of packages that come as soon as there is room, and would never stop growing."""
    warehouse = quiet(robots=1)
    warehouse.use("zones", "rebalance")
    fill(warehouse, Zone.IMPORT, seconds=800)
    before = warehouse.floor.size(Zone.IMPORT)
    warehouse.run(15)
    assert warehouse.stock.fullness(Zone.IMPORT) > 0.9
    assert warehouse.floor.size(Zone.IMPORT) == before
    warehouse.receiving.waiting.extend(list(warehouse.stock)[:1] * 40)
    warehouse.zones.update()  # looks at it twice a second, and this is such a moment
    assert warehouse.floor.size(Zone.IMPORT) > before


def test_an_empty_zone_never_shrinks_below_its_smallest_size(quiet, fill):
    smallest = 900
    warehouse = quiet(methods={"arrivals": "steady", "roads": "none"}, zones={"smallest": smallest})
    fill(warehouse, Zone.STORAGE, seconds=800)
    for _ in range(40 * 20):
        warehouse.tick()
        assert min(map(warehouse.floor.size, (Zone.IMPORT, Zone.EXPORT))) >= smallest
    sizes = {warehouse.floor.size(zone) for zone in (Zone.IMPORT, Zone.EXPORT)}
    assert smallest in sizes


# ── Roads ───────────────────────────────────────────────────────────────


def test_roads_keep_to_their_share_of_each_zone(build, run):
    share = 0.10
    warehouse = build(roads={"most_of_zone": share, "first_interval": 1.0}, robots={"count": 24})
    run(warehouse, 100)
    floor = warehouse.floor
    assert (floor.roads > 0).sum() > 30
    for zone in STORING_ZONES:
        painted = floor.zones == zone
        covered = painted & ((floor.roads > 0) | floor.plazas)
        assert covered.sum() <= share * painted.sum()


@pytest.mark.slow
def test_zones_keep_their_size_in_a_long_run(build):
    warehouse = build(seed=2)
    warehouse.run(5 * 60)
    sizes = [sum(map(warehouse.floor.size, STORING_ZONES))]
    for _ in range(15):
        warehouse.run(60)
        sizes.append(sum(map(warehouse.floor.size, STORING_ZONES)))
    assert min(sizes) > 0.9 * sizes[0]


def test_roads_are_built_where_robots_drive(build):
    warehouse = build(roads={"first_interval": 1.0})
    warehouse.run(110)
    roads = warehouse.floor.roads > 0
    traffic = warehouse.roads.total
    assert roads.sum() > 30
    assert traffic[roads].mean() > 3 * traffic[~roads].mean()


@pytest.mark.parametrize(
    ("width", "height", "spacing"), [(40, 35, 6), (80, 70, 6), (160, 140, 12), (240, 210, 18)]
)
def test_the_spots_that_roads_join_spread_out_with_the_floor(width, height, spacing):
    """Traffic that is heaviest in one place would otherwise keep them all close to it."""
    x, y = np.meshgrid(np.arange(width), np.arange(height))
    away = np.hypot(x - width // 2, y - height // 2)
    spots = [cell for cell, _ in roads._busiest_spots(np.exp(-((away / width) ** 2)))]
    apart = [max(abs(a[0] - b[0]), abs(a[1] - b[1])) for a, b in combinations(spots, 2)]
    assert min(apart) == spacing + 1


def test_packages_do_not_stay_on_a_new_road(quiet, put, run):
    warehouse = quiet()
    package = put(warehouse, (30, 30), 90)
    roads = np.zeros_like(warehouse.floor.roads)
    roads[30, 20:40] = 1
    warehouse.floor.set_roads(roads, warehouse.floor.plazas)
    run(warehouse, 25, lambda: package.state is State.WAITING and package.cell != (30, 30))
    assert warehouse.stock.zone_of(package) in (Zone.STORAGE, Zone.EXPORT)


def test_a_package_in_export_is_collected_from_under_a_new_road(quiet, put, run):
    """Moving it would make it late, with its deadline only seconds away."""
    warehouse = quiet()
    package = put(warehouse, (30, 50), 5)
    run(warehouse, 3)
    roads = np.zeros_like(warehouse.floor.roads)
    roads[50, 20:40] = 1
    warehouse.floor.set_roads(roads, warehouse.floor.plazas)
    run(warehouse, 3, lambda: package not in warehouse.stock)
    assert package.on_time
    assert package.cell == (30, 50)


def test_switching_roads_off_takes_them_away(build):
    warehouse = build(roads={"first_interval": 1.0})
    warehouse.run(100)
    assert warehouse.floor.roads.any()
    warehouse.use("roads", "none")
    warehouse.run(10)
    assert not warehouse.floor.roads.any()
    assert not warehouse.floor.plazas.any()


# ── Chargers ────────────────────────────────────────────────────────────


def test_every_charger_can_be_reached(build, tmp_path):
    """On a small patch, chargers would shut each other in if nobody looked."""
    path = tmp_path / "chargers.png"
    patch = np.zeros((70, 80, 3))
    patch[30:36, 30:36] = (0, 220, 220)
    save(path, patch)
    warehouse = build(floor={"charger_map": str(path)}, chargers={"count": 36}, robots={"count": 1})
    warehouse.run(0.5)
    chargers = [c.cell for c in warehouse.chargers]
    assert 15 < len(chargers) < 36
    (robot,) = warehouse.fleet
    for cell in chargers:
        no_traffic = np.zeros((70, 80))
        way = warehouse._routes.find(robot.cell, cell, frozenset(), no_traffic, 0.0)
        assert way
        assert way[-1] == cell
        assert not set(way[:-1]) & set(chargers)


def test_chargers_leave_the_floor_in_one_piece(build):
    """A closed ring of them would keep the robots at the edge away from the zones."""
    small = PLAIN | {"width": 20, "height": 20}
    warehouse = build(floor=small, chargers={"count": 68}, robots={"count": 3})
    warehouse.run(90)
    assert 50 < len(warehouse.chargers) < 68
    pieces, _ = cv2.connectedComponents((~warehouse.floor.chargers).astype(np.uint8))
    assert pieces == 2  # the chargers themselves count as one
    assert warehouse.tally.collected > 5


def test_the_threshold_rises_with_the_use_of_the_chargers(build):
    warehouse = build(robots={"count": 20}, chargers={"count": 3})
    policy = warehouse.power.policy
    assert warehouse.power.threshold == policy.threshold
    highest = 0.0
    for _ in range(60):
        warehouse.run(1)
        highest = max(highest, warehouse.power.threshold)
    assert policy.threshold + 0.8 * policy.threshold_rise < highest
    assert highest <= policy.threshold + policy.threshold_rise


def test_power_is_saved_only_while_most_chargers_are_in_use(quiet, run):
    warehouse = quiet(robots=4, chargers={"count": 2})
    run(warehouse, 1)
    assert warehouse.power.saving == 0
    for robot in warehouse.fleet:
        robot.battery = 25.0
    run(warehouse, 6)
    assert warehouse.power.saving > 0.05
    run(warehouse, 40, lambda: warehouse.chargers.in_use == 0)
    run(warehouse, 10)
    assert warehouse.power.saving < 0.01
    assert all(r.activity is not Activity.CHARGING for r in warehouse.fleet)
