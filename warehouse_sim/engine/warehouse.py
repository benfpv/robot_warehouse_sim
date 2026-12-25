"""The warehouse: every part of the simulation put together, and the order they act in."""

import logging
from collections.abc import Iterable
from random import SystemRandom

from warehouse_sim.engine import catalogue, maps, roads, zones
from warehouse_sim.engine.arrivals import ARRIVALS, PackageMaker, Receiving
from warehouse_sim.engine.assigning import ASSIGNING, Dispatcher
from warehouse_sim.engine.capacity import Capacity
from warehouse_sim.engine.chance import Chance
from warehouse_sim.engine.chargers import ChargerPark
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.collection import Collection
from warehouse_sim.engine.floor import Cell, Floor, Zone
from warehouse_sim.engine.flow import Flow
from warehouse_sim.engine.handling import Handling, Parking
from warehouse_sim.engine.limits import Limits
from warehouse_sim.engine.motion import DRIVING, Motion
from warehouse_sim.engine.navigation import Navigator
from warehouse_sim.engine.obstacles import Obstacles
from warehouse_sim.engine.packages import Stock
from warehouse_sim.engine.placing import PLACING
from warehouse_sim.engine.planning import Planner
from warehouse_sim.engine.power import Power
from warehouse_sim.engine.roads import RoadNetwork
from warehouse_sim.engine.robots import Fleet
from warehouse_sim.engine.routes import ROUTES, RouteFinder
from warehouse_sim.engine.tally import Score, Tally
from warehouse_sim.engine.zones import Rebalancer
from warehouse_sim.settings import Settings, SettingsError

_log = logging.getLogger(__name__)


def methods(settings: Settings) -> dict[str, dict]:
    """For each job, the methods there are to choose from, by name."""
    return {
        "arrivals": ARRIVALS,
        "assigning": ASSIGNING,
        "charging": settings.charging_policies,
        "driving": DRIVING,
        "flow": settings.flow_policies,
        "placing": PLACING,
        "roads": roads.METHODS,
        "routes": ROUTES,
        "zones": zones.METHODS,
    }


class Warehouse:
    """Everything in the building.  ``tick`` moves it on; the methods below it are the controls."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._methods = methods(settings)
        self.chosen: dict[str, str] = {}
        chosen = {job: self._choose(job, getattr(settings.methods, job)) for job in self._methods}

        seed = settings.seed
        self.seed = SystemRandom().randrange(1_000_000) if seed is None else seed
        chance = Chance(self.seed)
        self.clock = clock = Clock(settings.simulation.tick_rate)
        self.tally = tally = Tally(clock)

        plan = maps.load(settings)
        self.floor = floor = Floor(settings.floor.width, settings.floor.height)
        floor.replace_zones(plan.zones)
        self.stock = stock = Stock(settings.packages, floor, clock)
        obstacles = Obstacles(floor, stock)
        self.fleet = fleet = Fleet(
            settings.robots, settings.robot_types, plan.robots, floor, obstacles, clock, chance
        )
        self.chargers = ChargerPark(
            settings.chargers, settings.charger_types, plan.chargers, floor, clock, chance
        )
        self.roads = RoadNetwork(settings.roads, chosen["roads"], floor, fleet, clock)
        self.power = Power(
            settings.chargers,
            chosen["charging"],
            settings.robot_types,
            fleet,
            self.chargers,
            clock,
            tally,
        )
        capacity = Capacity(settings, floor, fleet, self.chargers, clock)
        self.flow = Flow(chosen["flow"], stock, fleet, capacity, clock)

        goods = catalogue.load(settings.packages.items, settings.packages.addresses)
        maker = PackageMaker(settings.packages, settings.package_types, goods, clock, chance)
        arrivals = chosen["arrivals"](settings.arrivals, maker, clock, chance, tally)
        self.receiving = Receiving(arrivals, floor, stock, fleet, self.flow, chance, tally)
        self.collection = Collection(stock, self.receiving, self.flow, clock, tally)
        self.zones = Rebalancer(
            settings.zones, chosen["zones"], floor, stock, self.receiving, clock
        )

        self._planner = Planner(
            settings.planning,
            settings.packages.urgent_time,
            chosen["placing"],
            floor,
            stock,
            fleet,
            self.power,
            clock,
            chance.stream("placement"),
        )
        self._dispatcher = Dispatcher(
            settings.planning, chosen["assigning"], stock, fleet, self.power
        )
        self._handling = Handling(stock, fleet, self.power, clock)
        self._parking = Parking(floor, stock, fleet, obstacles)
        self._routes = RouteFinder(floor, obstacles, chosen["routes"])
        limits = Limits(floor, self.power, clock)
        navigator = Navigator(fleet, self.roads, self._routes, limits, clock, tally)
        self.motion = Motion(chosen["driving"], obstacles, fleet, navigator, limits, clock, tally)

        _log.info("seed %d, methods: %s", self.seed, self.chosen)

    def _choose(self, job: str, name: str):
        if job not in self._methods:
            raise SettingsError(f"there is no job {job}; there is {', '.join(self._methods)}")
        if name not in self._methods[job]:
            known = ", ".join(self._methods[job])
            raise SettingsError(f"there is no method {name!r} for {job}; there is {known}")
        self.chosen[job] = name
        return self._methods[job][name]

    # ── Time ────────────────────────────────────────────────────────────

    def tick(self) -> None:
        """Move everything on by one tick."""
        # The building
        self.chargers.update(self.stock, self.fleet)
        self.fleet.update()
        self.roads.update()
        self.zones.update()
        # What robots have finished, before new work is given out: one that is done gets its next
        # work, or a charger, and only without either does it set out for a place to wait
        self._handling.update()
        # Packages
        self.flow.update()
        self.receiving.update()
        self._planner.update()
        self._dispatcher.update()
        # Robots
        self.power.update()
        self._parking.update()
        self.motion.update()
        self.collection.update()
        self.clock.advance()

    def run(self, seconds: float) -> None:
        """Move on by *seconds* of simulated time, as fast as the computer can."""
        for _ in range(self.clock.ticks_in(seconds)):
            self.tick()

    def score(self) -> Score:
        """How well it has gone so far."""
        return self.collection.score()

    # ── Controls: the only ways in which others change it ───────────────

    def set_robots(self, count: int) -> None:
        self.fleet.set_wanted(count)
        _log.info("robots wanted: %d", self.fleet.wanted)

    def paint(self, cells: Iterable[Cell], zone: Zone) -> None:
        self.floor.paint(cells, zone)

    def reload_maps(self) -> None:
        """Read the three maps again.  Robots on the floor stay; the new map is for later ones."""
        plan = maps.load(self.settings)
        self.floor.replace_zones(plan.zones)
        self.chargers.set_places(plan.chargers)
        self.fleet.entrances = plan.robots
        _log.info("maps loaded again")

    def use(self, job: str, name: str) -> None:
        """From now on, do *job* by the method called *name*."""
        parts = {
            "assigning": self._dispatcher,
            "charging": self.power,
            "driving": self.motion,
            "flow": self.flow,
            "placing": self._planner,
            "roads": self.roads,
            "routes": self._routes,
            "zones": self.zones,
        }
        if job == "arrivals":
            raise SettingsError("the way packages arrive cannot be changed during a run")
        method = self._choose(job, name)
        parts[job].use(method)
        _log.info("%s: %s", job, name)
