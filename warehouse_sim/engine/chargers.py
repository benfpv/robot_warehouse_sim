"""Charging stations: where they stand and which robot has each one."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from warehouse_sim.engine.access import still_free
from warehouse_sim.engine.chance import Chance
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Cell, Floor, steps_to
from warehouse_sim.engine.packages import Stock
from warehouse_sim.engine.robots import Fleet, Robot, next_kind
from warehouse_sim.settings import Chargers, ChargerType

_RETRY_EVERY = 1.0  # seconds between attempts while there is no room for a charger


@dataclass(eq=False)
class Charger:
    number: int
    type_name: str
    type: ChargerType
    cell: Cell
    robot: Robot | None = None  # the one it is kept for, on its way or charging

    @property
    def charging(self) -> bool:
        return self.robot is not None and self.robot.docked


class ChargerPark:
    """Every charger.  Each is kept for one robot at a time."""

    def __init__(
        self,
        settings: Chargers,
        types: dict[str, ChargerType],
        places: tuple[Cell, ...],
        floor: Floor,
        clock: Clock,
        chance: Chance,
    ):
        self._settings, self._types = settings, types
        self._floor, self._clock = floor, clock
        self._draw = chance.stream("chargers")
        self._places = places
        self._chargers: list[Charger] = []
        self._made = 0
        self._steps = steps_to(floor.chargers).tolist()  # from each cell to the nearest charger

    def __iter__(self) -> Iterator[Charger]:
        return iter(self._chargers)

    def __len__(self) -> int:
        return len(self._chargers)

    @property
    def in_use(self) -> int:
        return sum(1 for c in self._chargers if c.robot is not None)

    def steps_from(self, cell: Cell) -> int:
        """How many moves it takes from *cell* to the nearest charger on an empty floor."""
        return self._steps[cell[1]][cell[0]]

    # ── Keeping one for a robot ─────────────────────────────────────────

    def keep(self, charger: Charger, robot: Robot) -> None:
        charger.robot, robot.charger = robot, charger
        robot.parking, robot.short_of_power = None, False

    def let_go(self, robot: Robot) -> None:
        robot.charger.robot = None
        robot.charger, robot.docked, robot.handling = None, False, None

    # ── Placing them ────────────────────────────────────────────────────

    def set_places(self, places: tuple[Cell, ...]) -> None:
        """Allow other cells.  Chargers standing elsewhere go, and come back on the new ones."""
        self._places = places
        allowed = set(places)
        for charger in self._chargers:
            if charger.cell not in allowed and charger.robot is not None:
                self.let_go(charger.robot)
        self._chargers = [c for c in self._chargers if c.cell in allowed]
        self._tell_floor()

    def update(self, stock: Stock, fleet: Fleet) -> None:
        """Place the chargers that are missing, on allowed cells where there is room."""
        missing = self._settings.count - len(self._chargers)
        if missing <= 0 or not self._clock.every(_RETRY_EVERY):
            return
        cells = [cell for cell in self._places if fleet.at(cell) is None]
        self._draw.shuffle(cells)
        # Where the map has them close together they may stand in a long row, unlike packages
        room = still_free(~stock.untaken() | self._floor.fixtures)
        for cell in cells:
            if missing == 0:
                break
            if room[cell[1], cell[0]]:
                name = next_kind(self._settings.mix, [c.type_name for c in self._chargers])
                self._chargers.append(Charger(self._made, name, self._types[name], cell))
                self._made += 1
                missing -= 1
                self._tell_floor()
                room = still_free(~stock.untaken() | self._floor.fixtures)

    def _tell_floor(self) -> None:
        self._floor.set_chargers(c.cell for c in self._chargers)
        self._steps = steps_to(self._floor.chargers).tolist()
