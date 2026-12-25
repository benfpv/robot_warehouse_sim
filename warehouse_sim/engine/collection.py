"""Packages leaving: each is collected from export when its deadline comes."""

from warehouse_sim.engine.arrivals import Receiving
from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.flow import Flow
from warehouse_sim.engine.packages import Package, State, Stock
from warehouse_sim.engine.tally import Score, Tally


class Collection:
    """Judges each package when its deadline comes, and takes it once it can be collected."""

    def __init__(self, stock: Stock, receiving: Receiving, flow: Flow, clock: Clock, tally: Tally):
        self._stock, self._receiving = stock, receiving
        self._flow, self._clock, self._tally = flow, clock, tally

    def update(self) -> None:
        now = self._clock.now
        for package in self._stock:
            ready = package.state is State.WAITING and self._stock.can_be_collected(package)
            if not ready:
                package.ready_at = None
            elif package.ready_at is None:
                package.ready_at = now
                self._flow.note_ready(package)
            self._judge(package)
            due = package.on_time is not None
            if due and package.ready_at is not None and now >= package.settles_at:
                self._collect(package)
        for package in self._receiving.waiting:
            self._judge(package)
        self._tally.judge_turned_away()

    def _judge(self, package: Package) -> None:
        """On time is: already waiting to be collected when the deadline comes."""
        if package.on_time is not None or self._clock.now < package.deadline:
            return
        package.on_time = package.ready_at is not None and package.ready_at <= package.deadline
        self._tally.due += 1
        self._tally.on_time += package.on_time
        self._flow.note_due(package.on_time)

    def _collect(self, package: Package) -> None:
        self._stock.remove(package)
        self._flow.note_delivery(package.ready_at - package.arrived_at)
        self._tally.note_collected()
        if package.late:
            self._tally.late_collected += 1
            self._tally.lateness += package.ready_at - package.deadline

    def late_now(self) -> list[Package]:
        """Late packages that have not been collected, inside and outside."""
        return [p for p in (*self._stock, *self._receiving.waiting) if p.late]

    def score(self) -> Score:
        """How well the run went so far."""
        late = self.late_now()
        ends = (self._clock.now if p.ready_at is None else p.ready_at for p in late)
        so_far = sum(end - p.deadline for end, p in zip(ends, late, strict=True))
        return self._tally.score(so_far, len(late))
