"""Charging stations: where they stand and which robot has each one."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import cv2
import numpy as np

from warehouse_sim.engine.chance import Chance
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Cell, Floor, mask_of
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

    def __iter__(self) -> Iterator[Charger]:
        return iter(self._chargers)

    def __len__(self) -> int:
        return len(self._chargers)

    @property
    def in_use(self) -> int:
        return sum(1 for c in self._chargers if c.robot is not None)

    # ── Keeping one for a robot ─────────────────────────────────────────

    def keep(self, charger: Charger, robot: Robot) -> None:
        charger.robot, robot.charger = robot, charger
        robot.parking, robot.short_of_power = None, False

    def let_go(self, robot: Robot) -> None:
        robot.charger.robot = None
        robot.charger, robot.docked = None, False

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
        """Place the chargers that are missing, on allowed cells that are free."""
        missing = self._settings.count - len(self._chargers)
        if missing <= 0 or not self._clock.every(_RETRY_EVERY):
            return
        untaken = stock.untaken()
        free = [
            (x, y)
            for x, y in self._places
            if untaken[y, x] and not self._floor.chargers[y, x] and fleet.at((x, y)) is None
        ]
        self._draw.shuffle(free)
        for cell in free:
            if missing == 0:
                break
            if self._all_reachable([*(c.cell for c in self._chargers), cell]):
                name = next_kind(self._settings.mix, [c.type_name for c in self._chargers])
                self._chargers.append(Charger(self._made, name, self._types[name], cell))
                self._made += 1
                missing -= 1
                self._tell_floor()

    def _tell_floor(self) -> None:
        self._floor.set_chargers(c.cell for c in self._chargers)

    def _all_reachable(self, cells: list[Cell]) -> bool:
        """True if chargers on *cells* leave a way to each of them, and to all of the floor.

        Robots cannot drive through a charger.
        """
        open_floor = (~mask_of(cells, self._floor.chargers.shape)).astype(np.uint8)
        pieces, _ = cv2.connectedComponents(open_floor, connectivity=8)
        if pieces != 2:  # the chargers count as one, so the floor is not in one piece
            return False
        around = cv2.dilate(open_floor, np.ones((3, 3), np.uint8))
        return all(around[y, x] for x, y in cells)
