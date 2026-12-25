"""Packages coming in: what they are, when they come, and when they are let in."""

from collections import deque
from typing import Protocol

from warehouse_sim.engine.catalogue import Catalogue
from warehouse_sim.engine.chance import Chance
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import STORING_ZONES, Floor, Zone, cells_of
from warehouse_sim.engine.flow import Flow
from warehouse_sim.engine.packages import Package, Stock
from warehouse_sim.engine.robots import Fleet
from warehouse_sim.engine.tally import Tally
from warehouse_sim.settings import Arrivals, Packages, PackageType


class PackageMaker:
    """Makes packages.  With the same seed, the tenth package is always the same."""

    def __init__(
        self,
        settings: Packages,
        types: dict[str, PackageType],
        catalogue: Catalogue,
        clock: Clock,
        chance: Chance,
    ):
        self._types, self._catalogue, self._clock = types, catalogue, clock
        self._kinds, self._shares = list(settings.mix), list(settings.mix.values())
        self._items = chance.stream("items")
        self._deadlines = chance.stream("deadlines")
        self._made = 0

    def make(self) -> Package:
        """A package that arrives now."""
        kind = self._items.choices(self._kinds, self._shares)[0]
        addresses = self._catalogue.addresses
        origin = self._items.randrange(len(addresses))
        # Another address than the one it comes from, if there is another
        further = self._items.randrange(max(len(addresses) - 1, 1)) + 1
        self._made += 1
        now = self._clock.now
        return Package(
            number=self._made,
            type=kind,
            item=self._items.choice(self._catalogue.items),
            origin=addresses[origin],
            destination=addresses[(origin + further) % len(addresses)],
            arrived_at=now,
            deadline=now + self._deadlines.uniform(*self._types[kind].deadline),
        )


class ArrivalMethod(Protocol):
    """Decides when packages come.  They wait outside until they are let in."""

    waiting: deque[Package]

    def __init__(
        self, settings: Arrivals, maker: PackageMaker, clock: Clock, chance: Chance, tally: Tally
    ): ...

    def update(self, room: bool) -> None:
        """Let the packages that arrive this tick join those waiting.

        *room* is whether one could be let in.
        """


class OnDemand:
    """A package comes whenever there is room for one, so there is always enough to do.

    The faster packages leave, the more of them come.
    """

    def __init__(
        self, settings: Arrivals, maker: PackageMaker, clock: Clock, chance: Chance, tally: Tally
    ):
        self.waiting: deque[Package] = deque()
        self._maker = maker

    def update(self, room: bool) -> None:
        if room and not self.waiting:
            self.waiting.append(self._maker.make())


class Steady:
    """Packages come at random moments, so many a minute, however busy the warehouse is.

    The same packages come at the same moments whatever the robots do, so two methods can
    be compared on exactly the same work.
    """

    def __init__(
        self, settings: Arrivals, maker: PackageMaker, clock: Clock, chance: Chance, tally: Tally
    ):
        self.waiting: deque[Package] = deque()
        self._most = settings.most_waiting
        self._per_second = settings.per_minute / 60.0
        self._maker, self._clock, self._tally = maker, clock, tally
        self._draw = chance.stream("arrivals")
        self._next = clock.now + self._draw.expovariate(self._per_second)

    def update(self, room: bool) -> None:
        while self._next <= self._clock.now:
            self._next += self._draw.expovariate(self._per_second)
            package = self._maker.make()
            if len(self.waiting) < self._most:
                self.waiting.append(package)
            else:
                self._tally.turn_away(package.deadline)


ARRIVALS: dict[str, type[ArrivalMethod]] = {"on_demand": OnDemand, "steady": Steady}


class Receiving:
    """Lets packages in, one a tick, while the limit allows it and there is a free cell, which no
    robot is on or about to drive over."""

    def __init__(
        self,
        method: ArrivalMethod,
        floor: Floor,
        stock: Stock,
        fleet: Fleet,
        flow: Flow,
        chance: Chance,
        tally: Tally,
    ):
        self._method = method
        self._floor, self._stock, self._fleet = floor, stock, fleet
        self._flow, self._tally = flow, tally
        self._draw = chance.stream("entrance")

    @property
    def waiting(self) -> deque[Package]:
        """Packages outside, the first to come first."""
        return self._method.waiting

    @property
    def zone(self) -> Zone:
        """Where packages are put when they come in: import, or without one, the next zone."""
        return next((z for z in STORING_ZONES if self._floor.size(z) > 0), Zone.IMPORT)

    def update(self) -> None:
        cells = []
        if len(self._stock) < self._flow.limit:
            cells = cells_of(self._stock.free_cells(self.zone) & ~self._fleet.where())
        self._method.update(bool(cells))
        if cells and self.waiting:
            self._stock.add(self.waiting.popleft(), self._draw.choice(cells))
            self._tally.entered += 1
