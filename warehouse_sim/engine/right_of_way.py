"""Who goes first where robots meet, and how the others get out of the way."""

from collections.abc import Collection, Iterable, Set
from typing import NamedTuple

from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import WAYS, Cell, steps
from warehouse_sim.engine.obstacles import Obstacles
from warehouse_sim.engine.paths import cells_between
from warehouse_sim.engine.robots import Activity, Fleet, Robot

# Ticks a robot is blocked before it ...
_ASK_AFTER = 4  # ... asks an idle robot to move
_GO_AROUND_AFTER = 16  # ... steps around what blocks it
_CORNERED_AFTER = 16  # ... goes first from then on, if it had to give way and could not
_GIVES_UP_AFTER = 200  # ... does so even though others could still make room for it

_SIDEWAYS = 0.1  # a way less than this far forward, for each cell, is to the side


class Aside(NamedTuple):
    """A step out of the way."""

    cell: Cell
    route: list[Cell]  # to follow from there; if there is none, it looks for a new one


class RightOfWay:
    """One robot to a cell: whoever is there first has it."""

    def __init__(self, obstacles: Obstacles, fleet: Fleet, clock: Clock):
        self._obstacles, self._fleet, self._clock = obstacles, fleet, clock

    def holders(self, robot: Robot, cells: Iterable[Cell]) -> list[Robot]:
        """The other robots that have some of *cells*, so that *robot* may not enter them."""
        visits = (visit for cell in cells for visit in self._fleet.visits(cell))
        having = dict.fromkeys(v.robot for v in visits if v.cell in v.robot.berth)
        return [other for other in having if other is not robot]

    def settle(self, robot: Robot, others: list[Robot]) -> Aside | None:
        """*others* have what *robot* needs to go on: the step it takes, or None to wait."""
        robot.blocked += 1
        robot.held_up_by = others
        if robot.blocked >= _ASK_AFTER:
            self._ask_to_move(others)
        # Always the same one of two gives way, and a queue behind it with it, or nobody would
        # get through a passage one cell wide.  Only when it could not, as at the end of a dead
        # end, it goes first from then on.
        rivals = [other for other in others if self._is_rival(robot, other)]
        first = rivals or [other for other in others if other.hemmed_in]
        gives_way = self._is_last(robot, rivals) if rivals else bool(first)
        if gives_way:
            aside = self._give_way(robot, first)
            if aside is not None:
                return aside
            robot.cornered = self._is_cornered(robot, first)
            if robot.cornered:
                robot.cornered_at = self._clock.now
        robot.hemmed_in = gives_way
        return self._go_around(robot) if robot.blocked >= _GO_AROUND_AFTER else None

    def _is_rival(self, robot: Robot, other: Robot) -> bool:
        """True if *other* cannot go on either before *robot* does."""
        return bool(other.route) and other.route[0] == robot.cell

    def _is_last(self, robot: Robot, rivals: list[Robot]) -> bool:
        """True if *robot* is the one of them all to give way."""
        return _rank(robot) < min(map(_rank, rivals))

    def _is_cornered(self, robot: Robot, first: list[Robot]) -> bool:
        """True if *robot*, which has no free cell to give way to those in *first*, will not get
        one either."""
        return robot.blocked >= _CORNERED_AFTER

    @staticmethod
    def _ask_to_move(robots: list[Robot]) -> None:
        """Tell those of *robots* that are idle that they are in the way."""
        for robot in robots:
            if robot.activity is Activity.IDLE:
                robot.asked_to_move = True

    # ── Where to ────────────────────────────────────────────────────────

    def _give_way(self, robot: Robot, first: list[Robot]) -> Aside | None:
        """Out of the way of those in *first*: to the side, or else back.  Going back, it keeps
        its route: with a new one it could turn round for ever between two others."""
        (x, y), route = self._onward(robot)
        ahead_x, ahead_y = robot.heading

        def forward(way: Cell) -> float:
            return way[0] * ahead_x + way[1] * ahead_y

        away = sorted((w for w in WAYS if forward(w) < _SIDEWAYS), key=forward, reverse=True)
        cell = self._first_open(robot, away, self._ways(first))
        if cell is None:
            self._ask_to_move(self.holders(robot, ((x + dx, y + dy) for dx, dy in away)))
            cell = self._first_open(robot, away)
            if cell is None:
                return None
        back = forward((cell[0] - x, cell[1] - y)) < -_SIDEWAYS
        return Aside(cell, [(x, y), *route] if back else [])

    def _go_around(self, robot: Robot) -> Aside | None:
        """To a free cell beside the one after the next, or, blocked for long, to any free one."""
        cell, ((x, y), route) = None, self._onward(robot)
        if len(route) > 1:
            closer = [way for way in WAYS if steps((x + way[0], y + way[1]), route[1]) <= 1]
            cell = self._first_open(robot, closer)
        if cell is None and robot.blocked >= 2 * _GO_AROUND_AFTER:
            first = robot.number % len(WAYS)  # robots in a knot try different ways first
            cell = self._first_open(robot, WAYS[first:] + WAYS[:first])
        return None if cell is None else Aside(cell, [])

    def _ways(self, robots: list[Robot]) -> Set[Cell]:
        """Where one of *robots* could not get past another one, except back where that one came
        from.  From cell to cell there is no such place: they pass each other diagonally."""
        return frozenset()

    def _first_open(
        self, robot: Robot, ways: Iterable[Cell], avoid: Set[Cell] = frozenset()
    ) -> Cell | None:
        """The first cell in one of *ways* from *robot* that it can go to, and not in *avoid*."""
        (x, y), _ = self._onward(robot)
        cells = ((x + dx, y + dy) for dx, dy in ways)
        return next((c for c in cells if c not in avoid and self._is_open(robot, c)), None)

    def _is_open(self, robot: Robot, cell: Cell) -> bool:
        return not (self._obstacles.at(cell) or self.holders(robot, self._crossed(robot, cell)))

    def _onward(self, robot: Robot) -> tuple[Cell, list[Cell]]:
        """The cell where *robot* can stop, and those that it goes on to from there."""
        return robot.cell, robot.route

    def _crossed(self, robot: Robot, cell: Cell) -> Collection[Cell]:
        """What *robot* needs to go from there to *cell*, which is beside it."""
        return (cell,)


def _rank(robot: Robot) -> tuple[float, int]:
    """Of two robots that wait for each other, the one with the lower rank gives way."""
    return robot.cornered_at, robot.number


class InTurn(RightOfWay):
    """A cell is given up as soon as the way out of it is promised, before the robot is out.

    So who goes where is settled at once, just as from cell to cell, and from where each robot can
    stop, not from where it is.  The robots only need time to do it: each waits until those before
    it have really left.
    """

    def passed(self, cells: Iterable[Cell], entered: Collection[Cell]) -> set[Cell]:
        """Those of *cells* where a robot stands at an obstacle, and there is room to pass it.

        A path goes only over the corner of any that is not *entered*, clear of its middle.
        """
        return {
            cell
            for cell in cells
            if self._obstacles.at(cell) and cell not in entered and self._is_taken_up(cell)
        }

    def _is_taken_up(self, cell: Cell) -> bool:
        """True if there is a robot in the middle of *cell*, which is not about to leave."""
        visits = self._fleet.visits(cell)
        return bool(visits) and visits[0].robot.position == cell and visits[0].robot.berth == {cell}

    def _is_rival(self, robot: Robot, other: Robot) -> bool:
        return robot in other.held_up_by

    def _is_last(self, robot: Robot, rivals: list[Robot]) -> bool:
        """Each has the highest rank of all those that come up behind it.  Otherwise two queues
        in a passage would drive each other back again after every robot that gets through."""
        ranks = {r: _rank(r) for r in (robot, *rivals)}
        ahead = {r: self.holders(r, r.route) for r in self._fleet}
        for behind in ahead:
            line = [behind]
            for other in line:  # which grows meanwhile, until one of those in question is found
                if other in ranks:
                    ranks[other] = max(ranks[other], _rank(behind))
                    break
                line += [r for r in ahead[other] if r not in line]
        return robot is min(ranks, key=ranks.__getitem__)

    def _is_cornered(self, robot: Robot, first: list[Robot]) -> bool:
        """It is, unless one of those around it can still make room.  A long queue takes a while
        to back up, so the time it has been waiting for that says little."""
        if robot.blocked < _CORNERED_AFTER:
            return False
        (x, y), _ = self._onward(robot)
        around = [cell for dx, dy in WAYS if not self._obstacles.at(cell := (x + dx, y + dy))]
        return robot.blocked >= _GIVES_UP_AFTER or all(
            other.cornered or other in first for other in self.holders(robot, around)
        )

    def _ways(self, robots: list[Robot]) -> Set[Cell]:
        return frozenset().union(*(robot.way for robot in robots))

    def _onward(self, robot: Robot) -> tuple[Cell, list[Cell]]:
        return robot.path.stop.cell, robot.path.cells_after(robot.path.promised)

    def _crossed(self, robot: Robot, cell: Cell) -> Collection[Cell]:
        stop = robot.path.stop
        crossed = cells_between(stop.spot, stop.cell) | cells_between(stop.cell, cell)
        return crossed - self.passed(crossed, (stop.cell, cell))
