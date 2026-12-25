"""Letting zones grow and shrink with what is needed."""

import logging

import numpy as np

from warehouse_sim.engine.arrivals import Receiving
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import STORING_ZONES, Cell, Floor, Zone, beside
from warehouse_sim.engine.packages import Stock
from warehouse_sim.settings import Zones

_log = logging.getLogger(__name__)

METHODS = {"rebalance": True, "fixed": False}

_START_AFTER = 5.0  # seconds, for the first packages to spread
_SMOOTHING_TIME = 2.2  # seconds; how quickly the smoothed fullness follows
_REST = 1.0  # seconds a zone is left alone after giving up cells
_MOST_CELLS = 20  # in one go


class Rebalancer:
    """Moves cells on a shared border from an emptier zone to a fuller one."""

    def __init__(
        self,
        settings: Zones,
        active: bool,
        floor: Floor,
        stock: Stock,
        receiving: Receiving,
        clock: Clock,
    ):
        self._settings = settings
        self.active = active
        self._floor, self._stock, self._clock = floor, stock, clock
        self._receiving = receiving
        self._fullness = dict.fromkeys(STORING_ZONES, 0.0)
        self._rests_until = dict.fromkeys(STORING_ZONES, 0.0)
        self.last_change = ""  # in words, for the dashboard

    def use(self, active: bool) -> None:
        self.active = active

    def update(self) -> None:
        share = self._clock.share(_SMOOTHING_TIME)
        for zone in STORING_ZONES:
            self._fullness[zone] += share * (self._stock.fullness(zone) - self._fullness[zone])
        due = self._clock.now >= _START_AFTER and self._clock.every(self._settings.check_every)
        if not self.active or not due:
            return
        full = max(filter(self._needs_room, STORING_ZONES), key=self._fullness.get, default=None)
        if full is None:
            return
        over = self._fullness[full] - self._settings.full_above
        for giver in self._givers():
            spare = self._floor.size(giver) - self._settings.smallest
            cells = self._border(giver, full)[: min(max(int(over * 100), 1), _MOST_CELLS, spare)]
            if cells:
                self._floor.paint(cells, full)
                self._rests_until[giver] = self._clock.now + _REST
                self.last_change = f"{len(cells)} {giver.name.lower()} > {full.name.lower()}"
                _log.info("zones: %s", self.last_change)
                return

    def _needs_room(self, zone: Zone) -> bool:
        """True if *zone* is too full.  Where packages come in, that is so only while some wait
        outside: when they come as soon as there is room, it is always full, however large."""
        if zone is self._receiving.zone and not self._receiving.waiting:
            return False
        return self._fullness[zone] > self._settings.full_above

    def _givers(self) -> list[Zone]:
        """The zones that can give up cells, the emptiest first."""
        able = [
            zone
            for zone in STORING_ZONES
            if self._fullness[zone] < self._settings.empty_below
            and self._clock.now >= self._rests_until[zone]
            and self._floor.size(zone) > self._settings.smallest
        ]
        return sorted(able, key=self._fullness.__getitem__)

    def _border(self, giver: Zone, taker: Zone) -> list[Cell]:
        """Free cells of *giver* beside *taker*, those furthest from the middle of *giver* first."""
        areas = self._floor.areas
        ys, xs = np.nonzero(self._stock.free_cells(giver) & beside(areas == taker))
        if len(xs) == 0:
            return []
        all_ys, all_xs = np.nonzero(areas == giver)
        away = (xs - all_xs.mean()) ** 2 + (ys - all_ys.mean()) ** 2
        order = np.argsort(-away, kind="stable")
        return [(int(xs[i]), int(ys[i])) for i in order]
