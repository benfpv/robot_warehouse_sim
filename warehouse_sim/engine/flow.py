"""How many packages may be in the building at once."""

from warehouse_sim.engine.capacity import Average, Capacity
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.packages import Package, Stock
from warehouse_sim.engine.robots import Fleet, Group
from warehouse_sim.settings import FlowPolicy

_REACTION_TIME = 0.15  # seconds; how quickly the limit follows

# More are let in while robots are spare ...
_SPARE_FROM = 0.15  # share of the robots spare from which the limit rises
_SPARE_GAIN = 0.8
_MOST_EXTRA = 0.50

# ... and fewer while too many are late, unless robots have nothing to do anyway
_LATE_FROM = 0.10  # share of packages late from which the limit falls
_LATE_GAIN = 2.0
_MOST_LESS = 0.60
_BUSY_BELOW = 0.20  # share of the robots spare below which the fleet counts as busy


class Flow:
    """So many packages for each robot, but no more than the robots and chargers can handle."""

    def __init__(
        self, policy: FlowPolicy, stock: Stock, fleet: Fleet, capacity: Capacity, clock: Clock
    ):
        self.policy = policy
        self._stock, self._fleet, self._capacity = stock, fleet, capacity
        self._clock = clock
        self._late = 0.0  # not an average: the first package due would count for all of it
        self._delivery = Average()
        self._limit = policy.per_robot * fleet.wanted

    @property
    def limit(self) -> int:
        """Most packages in the building: no more are let in from there on."""
        return min(max(round(self._limit), 1), self._most())

    @property
    def highest(self) -> int:
        """What the limit can rise to when every robot is spare.  When less can be handled than
        before, the limit follows a moment later."""
        return max(round(min(self._most(), self._capacity.packages)), self.limit)

    def _most(self) -> int:
        """With every robot spare, if they could handle any number: as many as fit at most."""
        most = len(self._fleet) * self.policy.per_robot * (1.0 + _MOST_EXTRA)
        return min(round(most), self._stock.most)

    @property
    def spare(self) -> int:
        """Idle robots that could do more.  One that only waits for a charger could not, however
        many packages there were."""
        return sum(r.group is Group.IDLE and not r.short_of_power for r in self._fleet)

    @property
    def late_share(self) -> float:
        """Share of the packages that came due lately that were late.  At first, as if none of the
        ones before had been."""
        return self._late

    @property
    def delivery_time(self) -> float:
        """Seconds from arrival to waiting in export, on average over the latest packages."""
        return self._delivery.value

    def use(self, policy: FlowPolicy) -> None:
        self.policy = policy

    def note_ready(self, package: Package) -> None:
        """*package* now waits where it can be collected."""
        self._capacity.learn(package, self.policy.memory)

    def note_due(self, on_time: bool) -> None:
        self._late += ((not on_time) - self._late) / self.policy.memory

    def note_delivery(self, seconds: float) -> None:
        self._delivery.add(seconds, self.policy.memory)

    def update(self) -> None:
        robots, spare = max(len(self._fleet), 1), self.spare
        self._capacity.update(spare)
        extra = min(max(spare / robots - _SPARE_FROM, 0.0) * _SPARE_GAIN, _MOST_EXTRA)
        less = 0.0
        if spare / robots < _BUSY_BELOW:
            less = min(max(self.late_share - _LATE_FROM, 0.0) * _LATE_GAIN, _MOST_LESS)
        most = min(robots * self.policy.per_robot * (1.0 + extra), self._capacity.packages)
        self._limit += self._clock.share(_REACTION_TIME) * (most * (1.0 - less) - self._limit)
