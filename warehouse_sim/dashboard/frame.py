"""One moment of the simulation, as the panels show it.

Panels never read the simulation themselves: they draw what is in here, so a figure
that is in several panels means the same in each.
"""

from dataclasses import dataclass
from itertools import pairwise
from statistics import fmean

import numpy as np

from warehouse_sim.dashboard.words import plain
from warehouse_sim.engine.floor import STORING_ZONES, SURFACE_SPEED, Cell, Floor, Zone
from warehouse_sim.engine.motion import turn_share
from warehouse_sim.engine.packages import Package, State
from warehouse_sim.engine.robots import Activity, Group, Robot
from warehouse_sim.engine.warehouse import Warehouse


@dataclass(frozen=True)
class RobotView:
    number: int
    cell: Cell
    battery: float
    drain: float  # % of its battery used per second, right now
    activity: Activity
    group: Group
    zone: Zone
    on_road: bool
    bound_for: Zone  # the zone of the package it fetches, or of the place it takes it to
    package: int | None  # the one it carries or fetches
    carrying: bool
    age: float  # seconds since it came in
    way: tuple[Cell, ...]  # where it is, and the cells of its route
    speeds: tuple[float, ...]  # share of its top speed for each step of that


@dataclass(frozen=True)
class PackageView:
    number: int
    cell: Cell
    target: Cell | None
    state: State
    zone: Zone
    target_zone: Zone
    late: bool
    time_left: float  # seconds until its deadline
    age: float  # seconds since it arrived
    standing_for: float  # seconds since it was put down
    robot: int | None
    item: str
    weight: str
    city: str


@dataclass(frozen=True)
class ChargerView:
    number: int
    cell: Cell
    charging: bool
    robot: RobotView | None


@dataclass(frozen=True)
class ZoneView:
    packages: int  # standing in it
    capacity: int  # packages it has room for
    robots: int

    @property
    def share(self) -> float:
        """How full it is."""
        return self.packages / max(self.capacity, 1)


@dataclass(frozen=True)
class Frame:
    figures: dict[str, float]  # those that are also kept as history
    now: float
    seed: int
    chosen: dict[str, str]  # the method in use for each job

    # The floor; arrays are indexed [y, x]
    zones: np.ndarray  # as painted
    areas: np.ndarray  # what is left of them beside roads and chargers
    roads: np.ndarray
    plazas: np.ndarray
    recent_traffic: np.ndarray
    total_traffic: np.ndarray
    road_spots: tuple[tuple[Cell, float], ...]

    robots: tuple[RobotView, ...]
    chargers: tuple[ChargerView, ...]
    packages: tuple[PackageView, ...]  # in the building, the most urgent first
    outside: tuple[PackageView, ...]
    urgent_time: float  # seconds left from which a package goes straight to export
    zone: dict[Zone, ZoneView]
    capacity: int
    last_zone_change: str

    on_time: float | None  # share of all whose deadline has come, or None before the first
    turned_away: int  # packages there was no room for, not even outside
    limit: int  # most packages let in
    highest_limit: int
    per_robot: float  # packages for each robot the flow method aims for

    threshold: float  # battery level at which robots charge
    threshold_target: float
    pressure: float  # share of the chargers in use, smoothed
    pressure_now: float
    saving: float  # share of power saved
    slow_level: float  # battery level below which robots slow down

    @property
    def size(self) -> tuple[int, int]:
        """Width and height of the floor in cells."""
        return self.zones.shape[1], self.zones.shape[0]


def figures(warehouse: Warehouse) -> dict[str, float]:
    """The figures that are kept as history."""
    tally, fleet, flow = warehouse.tally, warehouse.fleet, warehouse.flow
    inside, outside = len(warehouse.stock), len(warehouse.receiving.waiting)
    late_now = len(warehouse.collection.late_now())
    batteries = [robot.battery for robot in fleet]
    standing = _standing_in(warehouse)
    return {
        "ticks": warehouse.clock.ticks,
        "entered": tally.entered,
        "collected": tally.collected,
        "late": tally.late,
        "late now": late_now,
        "late now share": late_now / max(inside + outside, 1),
        "inside": inside,
        "outside": outside,
        "per minute": tally.per_minute,
        "delivery time": flow.delivery_time,
        "limit": flow.limit,
        "robots": len(fleet),
        "battery": fmean(batteries) if batteries else 0.0,
        **{group.value: fleet.count(group) for group in Group},
        **{zone.name: standing[zone] for zone in STORING_ZONES},
    }


def take(warehouse: Warehouse) -> Frame:
    """The frame of this moment."""
    floor, roads, power = warehouse.floor, warehouse.roads, warehouse.power
    robots = {robot.number: _robot(warehouse, robot) for robot in warehouse.fleet}
    standing, room, tally = _standing_in(warehouse), _room_in(warehouse), warehouse.tally
    return Frame(
        figures=figures(warehouse),
        now=warehouse.clock.now,
        seed=warehouse.seed,
        chosen={job: plain(name) for job, name in warehouse.chosen.items()},
        zones=floor.zones,
        areas=floor.areas,
        roads=floor.roads,
        plazas=floor.plazas,
        recent_traffic=roads.recent,
        total_traffic=roads.total,
        road_spots=tuple(roads.spots),
        robots=tuple(robots.values()),
        chargers=tuple(
            ChargerView(c.number, c.cell, c.charging, robots[c.robot.number] if c.robot else None)
            for c in warehouse.chargers
        ),
        packages=tuple(_package(warehouse, p) for p in warehouse.stock.by_deadline()),
        outside=tuple(_package(warehouse, p) for p in warehouse.receiving.waiting),
        urgent_time=warehouse.settings.packages.urgent_time,
        zone={
            zone: ZoneView(
                packages=standing[zone],
                capacity=room[zone],
                robots=sum(robot.zone is zone for robot in robots.values()),
            )
            for zone in STORING_ZONES
        },
        capacity=sum(room.values()),
        last_zone_change=warehouse.zones.last_change,
        on_time=tally.on_time_share,
        turned_away=tally.turned_away,
        limit=warehouse.flow.limit,
        highest_limit=warehouse.flow.highest,
        per_robot=warehouse.flow.policy.per_robot,
        threshold=power.threshold,
        threshold_target=power.threshold_target,
        pressure=power.pressure,
        pressure_now=power.pressure_now,
        saving=power.saving,
        slow_level=power.policy.slow_level,
    )


# ── The parts ───────────────────────────────────────────────────────────


def _standing_in(warehouse: Warehouse) -> dict[Zone, int]:
    """How many packages stand in each zone.  Those on a robot are in none."""
    count = dict.fromkeys(Zone, 0)
    for package in warehouse.stock:
        if package.state is not State.CARRIED:
            count[warehouse.stock.zone_of(package)] += 1
    return count


def _room_in(warehouse: Warehouse) -> dict[Zone, int]:
    """How many packages each zone has room for.  A cell that went to a road still counts while
    a package stands on it, or a zone could be more than full."""
    floor, stock = warehouse.floor, warehouse.stock
    room = {zone: floor.capacity(zone) for zone in STORING_ZONES}
    for package in stock:
        zone = stock.zone_of(package)
        if package.state is not State.CARRIED and zone is not floor.area(package.cell):
            room[zone] += 1
    return room


def _robot(warehouse: Warehouse, robot: Robot) -> RobotView:
    floor, package = warehouse.floor, robot.package
    bound_for = Zone.NONE
    if package is not None:
        bound_for = package.target_zone if robot.carrying else floor.area(package.cell)
    x, y = robot.cell
    way = (robot.cell, *robot.route)
    return RobotView(
        number=robot.number,
        cell=robot.cell,
        battery=robot.battery,
        drain=warehouse.power.drain(robot),
        activity=robot.activity,
        group=robot.group,
        zone=floor.area(robot.cell),
        on_road=bool(floor.roads[y, x]),
        bound_for=bound_for,
        package=package.number if package is not None else None,
        carrying=robot.carrying,
        age=warehouse.clock.now - robot.entered_at,
        way=way,
        speeds=tuple(_speeds(way, floor)),
    )


def _speeds(way: tuple[Cell, ...], floor: Floor) -> list[float]:
    """Share of its top speed for each step of *way*, for the floor there and the turn after it."""
    speeds = [SURFACE_SPEED[floor.surfaces[y, x]] for x, y in way[:-1]]
    for i, (before, at) in enumerate(pairwise(way)):
        if i + 2 < len(way):
            speeds[i] = min(speeds[i], turn_share(before, at, way[i + 2]))
    return speeds


def _package(warehouse: Warehouse, package: Package) -> PackageView:
    now, settle_time = warehouse.clock.now, warehouse.settings.packages.settle_time
    inside = package in warehouse.stock
    return PackageView(
        number=package.number,
        cell=package.cell,
        target=package.target,
        state=package.state,
        zone=warehouse.stock.zone_of(package) if inside else Zone.NONE,
        target_zone=package.target_zone,
        late=package.late,
        time_left=package.deadline - now,
        age=now - package.arrived_at,
        standing_for=now - (package.settles_at - settle_time),
        robot=package.robot.number if package.robot is not None else None,
        item=plain(package.item.name),
        weight=plain(package.item.weight),
        city=plain(package.destination.city),
    )
