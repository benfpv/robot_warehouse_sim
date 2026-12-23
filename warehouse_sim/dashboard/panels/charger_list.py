"""The chargers and who uses them, then how the fleet is charged."""

from statistics import fmean

import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.frame import ChargerView
from warehouse_sim.dashboard.panels import rows
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.widgets import Line

_ROOM = 11
_TOP = rows.FIRST_ROW + rows.ROW
_LOWER = _TOP + rows.ROW * _ROOM + 4
_CHARGING = (130, 235, 235)
_KEPT = (65, 145, 145)
_FREE = (45, 90, 90)


def draw(picture: np.ndarray, scene: Scene) -> None:
    frame, figures = scene.frame, scene.frame.figures
    rows.heading(picture, f"CHARGERS ({len(frame.chargers)})")
    rows.mode(picture, scene, "charging")

    def charger_row(line: Line, charger: ChargerView) -> None:
        line.add(f"C{charger.number}", theme.CHARGER)
        if charger.robot is None:
            line.add("FREE", _FREE)
            return
        line.add(*(("CHARGING", _CHARGING) if charger.charging else ("KEPT FOR", _KEPT)))
        line.add(f"R{charger.robot.number}", (80, 220, 150))
        level = charger.robot.battery
        line.add(f"{level:.0f}%", theme.battery_colour(level, frame.slow_level))

    in_use_first = sorted(frame.chargers, key=lambda c: (not c.charging, c.robot is None, c.number))
    rows.rows(picture, _TOP, _ROOM, in_use_first, charger_row)
    rows.separator(picture, _LOWER - 9)

    drain = fmean(robot.drain for robot in frame.robots) if frame.robots else 0.0
    battery = figures["battery"]
    lines = [
        ("avg batt", f"{battery:.0f}%", theme.battery_colour(battery, frame.slow_level)),
        ("avg drain", f"{drain:.1f}%/s", theme.PLAIN),
        ("saving", f"{frame.saving:.0%}", theme.PLAIN),
        ("in use", f"{frame.pressure_now:.0%} (smoothed {frame.pressure:.0%})", theme.FAIR),
        (
            "charge below",
            f"{frame.threshold:.0f}% (heading for {frame.threshold_target:.0f}%)",
            theme.PLAIN,
        ),
        ("working", f"{figures['working']:.0f}", (80, 220, 150)),
        (
            "charging",
            f"{figures['charging']:.0f} + {figures['to charger']:.0f} on the way",
            theme.FAIR,
        ),
        ("idle", f"{figures['idle']:.0f}", theme.PLAIN),
        ("leaving", f"{figures['leaving']:.0f}", theme.PLAIN),
    ]
    for row, (label, value, colour) in enumerate(lines):
        Line(picture, 4, _LOWER + rows.ROW * row).add(f"{label}:", theme.DIM).add(value, colour)
