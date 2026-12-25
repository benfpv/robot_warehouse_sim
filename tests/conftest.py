"""What the tests share.  They all run the real warehouse, from a seed."""

import pytest
from consistency import problems

from warehouse_sim.engine.catalogue import Address, Item
from warehouse_sim.engine.floor import Cell, Zone, cells_of
from warehouse_sim.engine.motion import DRIVING
from warehouse_sim.engine.packages import Package
from warehouse_sim.engine.robots import Robot
from warehouse_sim.engine.warehouse import Warehouse
from warehouse_sim.settings import Settings

# Without maps there are three bands, 57 cells wide from x = 11: import in rows 11 to 26,
# storage in rows 27 to 42 and export in rows 43 to 58.  Chargers and robots are at the edge.
PLAIN = {"zone_map": "none", "charger_map": "none", "robot_map": "none"}


def only(warehouse: Warehouse) -> Robot:
    (robot,) = warehouse.fleet
    return robot


def place(warehouse: Warehouse, robot: Robot, cell: Cell) -> None:
    """Lift *robot* to *cell*, from where it has to find its way again."""
    warehouse.fleet.move(robot, cell)
    robot.route, robot.route_goal, robot.velocity = [], None, 0.0


@pytest.fixture(params=list(DRIVING))
def driving(request) -> str:
    """For tests that have to pass in every way of driving."""
    return request.param


@pytest.fixture
def build():
    """Makes a warehouse; settings are given like ``robots={"count": 2}``."""

    def make(
        seed: int | None = 1, driving: str = Settings().methods.driving, **values
    ) -> Warehouse:
        settings = Settings(seed=seed).changed({"methods": {"driving": driving}})
        return Warehouse(settings.changed(values))

    return make


@pytest.fixture
def quiet(build):
    """Makes a warehouse with plain zones where no package comes by itself."""

    def make(robots: int = 1, **values) -> Warehouse:
        given = {
            "floor": PLAIN,
            "arrivals": {"per_minute": 1e-6},
            "robots": {"count": robots},
            "methods": {"arrivals": "steady", "zones": "fixed", "roads": "none"},
        }
        return build(**(given | values))

    return make


@pytest.fixture
def put():
    """Puts a package on a cell, with so many seconds until its deadline."""

    def add(warehouse: Warehouse, cell, seconds: float) -> Package:
        now, address = warehouse.clock.now, Address("1 Main St", "Town", "ON", "A1A 1A1")
        package = Package(
            number=1000 + warehouse.tally.entered,
            type="standard",
            item=Item("Box", "", "", "", "", ""),
            origin=address,
            destination=address,
            arrived_at=now,
            deadline=now + seconds,
        )
        warehouse.stock.add(package, cell)
        warehouse.tally.entered += 1
        return package

    return add


@pytest.fixture
def fill(put):
    """Puts packages in a zone, row by row, until no more fit."""

    def add(warehouse: Warehouse, zone: Zone, seconds: float = 80) -> None:
        while cells := cells_of(warehouse.stock.free_cells(zone)):
            put(warehouse, cells[0], seconds)

    return add


@pytest.fixture
def run():
    """Runs a warehouse for some seconds, and checks after each tick that it is in order.

    With *until*, it stops as soon as that is true, and fails if it never is.
    """

    def go(warehouse: Warehouse, seconds: float, until=None) -> None:
        for _ in range(warehouse.clock.ticks_in(seconds)):
            if until is not None and until():
                return
            warehouse.tick()
            assert problems(warehouse) == []
        assert until is None or until(), f"it did not happen within {seconds} seconds"

    return go
