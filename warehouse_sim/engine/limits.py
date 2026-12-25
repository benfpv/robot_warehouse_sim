"""How fast a robot may drive, and how quickly it may change that.

What limits a robot is worked out here and nowhere else: its type, its load, its battery, the
floor it is on and the turn it is coming to.
"""

import math

import numpy as np

from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Cell, Floor, steps
from warehouse_sim.engine.paths import Place
from warehouse_sim.engine.power import Power
from warehouse_sim.engine.robots import Robot

# Share of its top speed a robot can drive at, for each ``Surface``
SURFACE_SPEED = (0.35, 0.70, 0.85, 1.0, 1.0)

# Share of its top speed for the cell where it turns, by how sharp the turn is
_TURNS = ((120.0, 0.20), (90.0, 0.28), (60.0, 0.40), (25.0, 0.52))

_SLOWEST_WHEN_EMPTY = 0.25  # share of its top speed left with an empty battery
_NEAR_GOAL = 3  # cells from its goal at which a robot goes at half speed


def turn_share(before: Cell, at: Cell, after: Cell) -> float:
    """Share of its top speed a robot can have at *at*, on its way from *before* to *after*."""
    in_x, in_y = at[0] - before[0], at[1] - before[1]
    out_x, out_y = after[0] - at[0], after[1] - at[1]
    length = math.hypot(in_x, in_y) * math.hypot(out_x, out_y)
    if length == 0:
        return 1.0
    cosine = (in_x * out_x + in_y * out_y) / length
    angle = math.degrees(math.acos(max(-1.0, min(1.0, cosine))))
    return next((share for sharpest, share in _TURNS if angle >= sharpest - 1e-6), 1.0)


class Limits:
    """What each robot can do where it is now.  Speeds are in cells per tick."""

    def __init__(self, floor: Floor, power: Power, clock: Clock):
        self._floor, self._power, self._clock = floor, power, clock

    # ── From cell to cell ───────────────────────────────────────────────

    def speed(self, robot: Robot) -> float:
        """The speed *robot* should have on the next step of its route."""
        kind = robot.type
        speed = self._able(robot, self.step_share(robot.cell, *robot.route[:2]))
        distance = steps(robot.cell, robot.route_goal)
        if distance <= 1:
            speed = min(speed, kind.min_speed)
        elif distance <= _NEAR_GOAL:
            speed = min(speed, kind.max_speed * 0.5)
        return speed * self._clock.tick_length

    def step_share(self, at: Cell, ahead: Cell, after: Cell | None = None) -> float:
        """Share of its top speed for the step from *at* to *ahead*: what the floor allows, and
        the turn at the end of it if the robot goes on to *after*."""
        share = SURFACE_SPEED[self._floor.surfaces[at[1], at[0]]]
        return share if after is None else min(share, turn_share(at, ahead, after))

    def slowest(self, robot: Robot) -> float:
        """The speed it sets off with, and has again when it reaches another robot."""
        return robot.type.min_speed * self._clock.tick_length

    # ── Along a path ────────────────────────────────────────────────────

    def speed_from(self, robot: Robot, place: Place) -> float:
        """The most *robot* can drive from *place* to the next one, on that floor and curve."""
        x, y = place.cell
        speed = self._able(robot, SURFACE_SPEED[self._floor.surfaces[y, x]])
        if place.bend > 0.0:
            speed = min(speed, _in_curve(robot, place.bend))
        return speed * self._clock.tick_length

    def shares(self, robot: Robot, places: list[Place]) -> list[float]:
        """The same for many places, as shares of its top speed, whatever its load and battery."""
        xs, ys = np.array([place.cell for place in places]).T
        shares = np.array(SURFACE_SPEED)[self._floor.surfaces[ys, xs]].tolist()
        return [
            min(share, _in_curve(robot, place.bend) / robot.type.max_speed) if place.bend else share
            for share, place in zip(shares, places, strict=True)
        ]

    def widest_curve(self, robot: Robot) -> float:
        """The radius of the tightest curve it can drive at full speed, in cells."""
        return robot.type.max_speed**2 / robot.type.cornering

    def room_to_stop(self, robot: Robot, speed: float) -> float:
        """The cells it still drives if it has *speed* in this tick, and brakes from then on.

        Its speed falls by the same amount in each tick.  In the last one less may be left, which
        makes a difference of up to an eighth of that amount.
        """
        braking = self.braking(robot)
        return speed * (speed + braking) / (2.0 * braking) + braking / 8.0

    def stopping_in(self, robot: Robot, room: float) -> float:
        """The most it can drive in this tick, to come to rest within *room* cells."""
        braking = self.braking(robot)
        if room <= braking:
            return room  # and in the next tick it stands still
        return max(braking, self.slowing_to(robot, 0.0, room - braking / 8.0))

    def slowing_to(self, robot: Robot, speed: float, gap: float) -> float:
        """The most it can drive in this tick, to have come down to *speed* after *gap* cells."""
        braking = self.braking(robot)
        square = braking**2 + 4.0 * (speed * (speed + braking) + 2.0 * braking * gap)
        return (math.sqrt(square) - braking) / 2.0

    # ── Both ways ───────────────────────────────────────────────────────

    def speeding_up(self, robot: Robot) -> float:
        """The most speed it gains in a tick."""
        return robot.type.acceleration * self._clock.tick_length**2

    def braking(self, robot: Robot) -> float:
        """The most speed it loses in a tick."""
        return robot.type.braking * self._clock.tick_length**2

    def _able(self, robot: Robot, share: float) -> float:
        """Its top speed where *share* of that is allowed, with its load and battery, in cells
        per second."""
        kind = robot.type
        if robot.carrying:
            share *= kind.loaded_speed
        slow_level = self._power.policy.slow_level
        if robot.battery < slow_level:
            left = robot.battery / slow_level
            share = min(share, _SLOWEST_WHEN_EMPTY + (1.0 - _SLOWEST_WHEN_EMPTY) * left)
        return kind.max_speed * share


def _in_curve(robot: Robot, bend: float) -> float:
    """How fast it can drive where its path turns by *bend*, in cells per second: as fast as it
    keeps its grip, but never slower than it can turn on the spot."""
    return max(math.sqrt(robot.type.cornering / bend), robot.type.min_speed)
