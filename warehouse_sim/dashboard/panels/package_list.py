"""The most urgent packages."""

import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.frame import PackageView
from warehouse_sim.dashboard.panels import rows
from warehouse_sim.dashboard.panels.deadlines import band_of
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.widgets import Line
from warehouse_sim.dashboard.words import age, number
from warehouse_sim.engine.floor import Zone

_ROOM = 22
_AGE = (200, 160, 80)
_ROBOT = (80, 160, 220)


def draw(picture: np.ndarray, scene: Scene) -> None:
    frame = scene.frame
    inside, capacity = number(len(frame.packages)), number(frame.capacity)
    rows.heading(picture, f"PKGS ({inside}/{capacity})")
    rows.mode(picture, scene, "placing")

    def package_row(line: Line, package: PackageView) -> None:
        line.add(f"P{package.number}", theme.package_colour(package))
        left = "LATE" if package.late else age(package.time_left)
        line.add(left, band_of(package, frame.urgent_time).colour)
        line.add(age(package.age), _AGE)
        line.add(theme.place_name(package.zone), theme.ZONE_TEXT[package.zone])
        if package.target_zone not in (Zone.NONE, package.zone):
            target = package.target_zone
            line.add(f">{theme.place_name(target)}", theme.ZONE_TEXT[target])
        if package.robot is not None:
            line.add(f"R{package.robot}", _ROBOT)
        line.add(package.state.value, theme.FAINT)
        line.add(f"{package.weight}kg", (140, 140, 100))
        line.add(package.item, (120, 140, 120))
        line.add(package.city, (130, 120, 120))

    urgent = frame.packages[:_ROOM]
    rows.rows(picture, rows.FIRST_ROW + rows.ROW, _ROOM, urgent, package_row)
