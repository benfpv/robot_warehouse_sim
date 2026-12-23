"""What has to be true of a warehouse after every tick, whatever has been done to it."""

from collections import Counter

from warehouse_sim.engine.floor import cells_of
from warehouse_sim.engine.packages import State
from warehouse_sim.engine.warehouse import Warehouse


def problems(warehouse: Warehouse) -> list[str]:
    """Everything that is wrong with *warehouse*, in words."""
    return [
        *_robots(warehouse),
        *_packages(warehouse),
        *_chargers(warehouse),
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
        if fleet.at(robot.cell) is not robot:
            yield f"{name} shares the cell {robot.cell}, or the fleet has lost it"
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
    robots = set(warehouse.fleet)
    for charger in warehouse.chargers:
        if charger.robot is not None and charger.robot.charger is not charger:
            yield f"charger {charger.number} is kept for a robot that goes elsewhere"
        if charger.robot is not None and charger.robot not in robots:
            yield f"charger {charger.number} is kept for a robot that is gone"


def _counts(warehouse: Warehouse):
    tally, stock, fleet = warehouse.tally, warehouse.stock, warehouse.fleet
    if tally.entered != tally.collected + len(stock):
        yield f"{tally.entered} came in, {tally.collected} left, {len(stock)} are here"
    late_here = sum(p.late for p in stock) + sum(p.late for p in warehouse.receiving.waiting)
    if tally.late != tally.late_collected + late_here:
        yield f"{tally.late} are late, but {tally.late_collected} left and {late_here} are here"
    if len(fleet.staying) > fleet.wanted:
        yield f"{len(fleet.staying)} robots stay, {fleet.wanted} are wanted"
