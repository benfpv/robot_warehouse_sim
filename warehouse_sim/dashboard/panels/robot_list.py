"""Robots by what they are doing, then those with the lowest battery."""

import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.frame import RobotView
from warehouse_sim.dashboard.panels import rows
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.widgets import Line
from warehouse_sim.dashboard.words import age
from warehouse_sim.engine.floor import Zone

_ROOM = 11
_LOWER = rows.FIRST_ROW + rows.ROW * _ROOM + 4
_NUMBER = (60, 200, 200)
_PACKAGE = (80, 160, 220)
_ORDER = list(theme.ACTIVITY_SHORT)


def draw(picture: np.ndarray, scene: Scene) -> None:
    frame = scene.frame
    robots, slow_level = frame.robots, frame.slow_level
    rows.heading(picture, f"ROBOTS ({len(robots)})", "status | battery")

    def by_activity(line: Line, robot: RobotView) -> None:
        line.add(f"R{robot.number}", theme.PLAIN)
        _activity(line, robot)
        line.add(f"{robot.battery:.0f}%", theme.battery_colour(robot.battery, slow_level))
        line.add(theme.place_name(robot.zone, robot.on_road), theme.ZONE_TEXT[robot.zone])
        if robot.bound_for not in (Zone.NONE, robot.zone):
            line.add(f">{theme.place_name(robot.bound_for)}", theme.ZONE_TEXT[robot.bound_for])
        line.add(age(robot.age), theme.FAINT)

    def by_battery(line: Line, robot: RobotView) -> None:
        line.add(f"R{robot.number}", _NUMBER)
        line.add(f"{robot.battery:.0f}%", theme.battery_colour(robot.battery, slow_level))
        line.add(f"drain:{robot.drain:.1f}%/s", theme.FAINT)
        _activity(line, robot)
        line.add(theme.place_name(robot.zone, robot.on_road), theme.ZONE_TEXT[robot.zone])

    busiest = sorted(robots, key=lambda r: (_ORDER.index(r.activity), r.number))
    rows.rows(picture, rows.FIRST_ROW, _ROOM, busiest, by_activity)
    rows.separator(picture, _LOWER - 9)
    lowest = sorted(robots, key=lambda r: (r.battery, r.number))[:_ROOM]
    rows.rows(picture, _LOWER, _ROOM, lowest, by_battery)


def _activity(line: Line, robot: RobotView) -> None:
    colour = theme.activity_colour(robot.activity, robot.group)
    line.add(theme.ACTIVITY_SHORT[robot.activity], colour)
    if robot.package is not None:
        line.add(f"P{robot.package}", _PACKAGE)
