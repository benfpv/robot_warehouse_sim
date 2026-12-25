"""What has to be true of a warehouse after every tick, whatever has been done to it."""

import math
from collections import Counter
from itertools import product
from weakref import WeakKeyDictionary

import cv2
import numpy as np

from warehouse_sim.engine.floor import Cell, Spot, cells_of, steps
from warehouse_sim.engine.packages import State
from warehouse_sim.engine.paths import REACH
from warehouse_sim.engine.robots import Robot
from warehouse_sim.engine.warehouse import Warehouse

# When each robot was last on its way to a cell, or still at the package there
_sent_to: WeakKeyDictionary[Robot, dict[Cell | None, float]] = WeakKeyDictionary()
_TO_GET_AWAY = 1.0  # seconds to get to a package and on, for a robot that cannot stop before it


def touches(spot: Spot, other: Spot) -> bool:
    """True if a robot at *spot* clearly touches a robot or a package at *other*."""
    return math.dist(spot, other) < 2.0 * REACH - 0.01


def problems(warehouse: Warehouse) -> list[str]:
    """Everything that is wrong with *warehouse*, in words."""
    return [
        *_robots(warehouse),
        *_packages(warehouse),
        *_chargers(warehouse),
        *_ways(warehouse),
        *_counts(warehouse),
    ]


def fingerprint(warehouse: Warehouse) -> tuple:
    """Equal for two warehouses only if they have had the same run."""
    robots = [(r.number, r.cell, r.battery, r.velocity) for r in warehouse.fleet]
    packages = [(p.number, p.cell, p.state, p.deadline) for p in warehouse.stock]
    return robots, packages, warehouse.score(), warehouse.tally.energy


def _robots(warehouse: Warehouse):
    fleet, floor = warehouse.fleet, warehouse.floor
    for robot in fleet:
        name = f"robot {robot.number}"
        if robot.cell not in floor:
            yield f"{name} is outside the floor, at {robot.cell}"
        for cell in _cells_under(robot):
            if not any(v.robot is robot and fleet.has_turn(v) for v in fleet.visits(cell)):
                yield f"{name} is over {cell}, which is not kept for it"
        for visit in robot.visits:
            line = fleet.visits(visit.cell)
            for earlier in line[: line.index(visit)]:
                stays = earlier.robot.path is None or earlier.until >= earlier.robot.path.stop.along
                if stays and earlier.robot is not robot and not visit.passing:
                    yield f"{name} waits for robot {earlier.robot.number}, which stays"
        for cell in _packages_run_over(warehouse, robot):
            yield f"{name} drives over the package at {cell}"
        if math.dist(robot.position, robot.cell) > 1.0:
            yield f"{name} is at {robot.position}, but counted in {robot.cell}"
        for other in fleet:
            if other.number < robot.number and touches(robot.position, other.position):
                yield f"{name} touches robot {other.number}"
        if not 0 <= robot.battery <= 100:
            yield f"{name} has a battery of {robot.battery}"
        if not 0 <= robot.velocity <= 1:
            yield f"{name} drives {robot.velocity} cells a tick"
        if robot.package is not None and robot.package.robot is not robot:
            yield f"{name} has a package that is not its own"
        if robot.charger is not None and robot.charger.robot is not robot:
            yield f"{name} has a charger that is not kept for it"
        if robot.docked and (robot.charger is None or robot.cell != robot.charger.cell):
            yield f"{name} is charging away from its charger"
        if robot.retiring and robot.parking is not None:
            yield f"{name} is leaving and parking at once"


def _cells_under(robot: Robot) -> list[Cell]:
    """The cells that *robot* is clearly over."""
    x, y = robot.position
    near = product(*(range(round(at) - 1, round(at) + 2) for at in (x, y)))

    def off(cell: Cell) -> float:
        return math.hypot(max(abs(x - cell[0]) - 0.5, 0.0), max(abs(y - cell[1]) - 0.5, 0.0))

    return [cell for cell in near if off(cell) < REACH - 0.01]


def _packages_run_over(warehouse: Warehouse, robot: Robot):
    """Where *robot* touches a package that it neither goes to nor comes from.

    One that is sent elsewhere may be too close to its package by then to stop before it.
    """
    now, lately = warehouse.clock.now, _sent_to.setdefault(robot, {})
    unseen = now - max(lately.values(), default=-math.inf) > _TO_GET_AWAY
    lately[robot.goal] = now
    for cell in _cells_under(robot):
        if warehouse.stock.standing_at(cell) is None or not touches(robot.position, cell):
            continue
        if unseen or now - lately.get(cell, -math.inf) <= _TO_GET_AWAY:
            lately[cell] = now
        else:
            yield cell


def _packages(warehouse: Warehouse):
    stock, floor, robots = warehouse.stock, warehouse.floor, set(warehouse.fleet)
    standing, promised = [], []
    for package in stock:
        name = f"package {package.number}, {package.state.value},"
        with_robot = package.state in (State.ASSIGNED, State.CARRIED)
        with_target = with_robot or package.state is State.PLANNED
        if (package.robot is not None) != with_robot:
            yield f"{name} has robot {package.robot}"
        if (package.target is not None) != with_target:
            yield f"{name} has target {package.target}"
        if package.robot is not None and package.robot.package is not package:
            yield f"{name} is with a robot that has another one"
        if package.robot is not None and package.robot not in robots:
            yield f"{name} is with a robot that is gone"
        if package.target is not None:
            promised.append(package.target)
            zone = package.target_zone
            if floor.area(package.target) is not zone:
                yield f"{name} is meant for {zone.name}, which {package.target} is not"
        if package.state is not State.CARRIED:
            standing.append(package.cell)
            if stock.standing_at(package.cell) is not package:
                yield f"{name} is not where it stands, at {package.cell}"
    for cell, count in Counter(standing + promised).items():
        if count > 1:
            yield f"{count} packages stand on or are meant for {cell}"
    if set(cells_of(~stock.untaken())) != {*standing, *promised}:
        yield "the cells noted as taken are not those that are"


def _chargers(warehouse: Warehouse):
    cells = [charger.cell for charger in warehouse.chargers]
    if len(set(cells)) != len(cells):
        yield "two chargers share a cell"
    if set(cells_of(warehouse.floor.chargers)) != set(cells):
        yield "the floor has other chargers than there are"
    for cell in (robot.cell for robot in warehouse.fleet):
        if warehouse.chargers.steps_from(cell) != min((steps(cell, c) for c in cells), default=0):
            yield f"the nearest charger is not as far from {cell} as noted"
    robots = set(warehouse.fleet)
    for charger in warehouse.chargers:
        if charger.robot is not None and charger.robot.charger is not charger:
            yield f"charger {charger.number} is kept for a robot that goes elsewhere"
        if charger.robot is not None and charger.robot not in robots:
            yield f"charger {charger.number} is kept for a robot that is gone"


def _ways(warehouse: Warehouse):
    """Everything can be reached from everywhere, also once the packages on their way are there."""
    stock, floor = warehouse.stock, warehouse.floor
    free = (stock.untaken() & ~floor.fixtures).astype(np.uint8)
    pieces, _ = cv2.connectedComponents(free, connectivity=8)
    if pieces > 2:  # what is not free counts as one
        yield f"the floor is cut into {pieces - 1} pieces"
    beside_free = cv2.dilate(free, np.ones((3, 3), np.uint8))
    chargers = [charger.cell for charger in warehouse.chargers]
    for x, y in (*cells_of(~stock.untaken()), *chargers):
        if not beside_free[y, x]:
            yield f"what is at {(x, y)} is walled in"


def _counts(warehouse: Warehouse):
    tally, stock, fleet = warehouse.tally, warehouse.stock, warehouse.fleet
    if tally.entered != tally.collected + len(stock):
        yield f"{tally.entered} came in, {tally.collected} left, {len(stock)} are here"
    late_here = sum(p.late for p in stock) + sum(p.late for p in warehouse.receiving.waiting)
    if tally.late != tally.late_collected + late_here:
        yield f"{tally.late} are late, but {tally.late_collected} left and {late_here} are here"
    if len(fleet.staying) > fleet.wanted:
        yield f"{len(fleet.staying)} robots stay, {fleet.wanted} are wanted"
