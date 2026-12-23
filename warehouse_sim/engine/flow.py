"""How many packages may be in the building at once."""

from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Floor
from warehouse_sim.engine.robots import Fleet, Group
from warehouse_sim.settings import FlowPolicy

_REACTION_TIME = 0.15  # seconds; how quickly the limit follows

# More are let in while robots stand idle ...
_IDLE_FROM = 0.15  # share of robots idle from which the limit rises
_IDLE_GAIN = 0.8
_MOST_EXTRA = 0.50

# ... and fewer while too many are late, unless robots have nothing to do anyway
_LATE_FROM = 0.10  # share of packages late from which the limit falls
_LATE_GAIN = 2.0
_MOST_LESS = 0.60
_BUSY_BELOW = 0.20  # share of robots idle below which the fleet counts as busy


class _Average:
    """An average in which each new value counts for one part in *memory*."""

    def __init__(self) -> None:
        self.value = 0.0
        self._count = 0

    def add(self, value: float, memory: float) -> None:
        self._count += 1
        self.value += (value - self.value) / min(self._count, memory)


class Flow:
    def __init__(self, policy: FlowPolicy, floor: Floor, fleet: Fleet, clock: Clock):
        self.policy = policy
        self._floor, self._fleet, self._clock = floor, fleet, clock
        self._late = _Average()
        self._delivery = _Average()
        self._limit = policy.per_robot * fleet.wanted

    @property
    def limit(self) -> int:
        """Most packages in the building: no more are let in from there on."""
        return min(round(self._limit), self.highest)

    @property
    def highest(self) -> int:
        """What the limit rises to when no robot has anything to do."""
        most = len(self._fleet) * self.policy.per_robot * (1.0 + _MOST_EXTRA)
        return min(round(most), self._floor.total_capacity)

    @property
    def late_share(self) -> float:
        """Share of the packages that came due lately that were late."""
        return self._late.value

    @property
    def delivery_time(self) -> float:
        """Seconds from arrival to waiting in export, on average over the latest packages."""
        return self._delivery.value

    def use(self, policy: FlowPolicy) -> None:
        self.policy = policy

    def note_due(self, on_time: bool) -> None:
        self._late.add(0.0 if on_time else 1.0, self.policy.memory)

    def note_delivery(self, seconds: float) -> None:
        self._delivery.add(seconds, self.policy.memory)

    def update(self) -> None:
        robots = max(len(self._fleet), 1)
        idle = self._fleet.count(Group.IDLE) / robots
        extra = min(max(idle - _IDLE_FROM, 0.0) * _IDLE_GAIN, _MOST_EXTRA)
        less = 0.0
        if idle < _BUSY_BELOW:
            less = min(max(self.late_share - _LATE_FROM, 0.0) * _LATE_GAIN, _MOST_LESS)
        target = max(robots * self.policy.per_robot * (1.0 + extra - less), robots)
        self._limit += self._clock.share(_REACTION_TIME) * (target - self._limit)
