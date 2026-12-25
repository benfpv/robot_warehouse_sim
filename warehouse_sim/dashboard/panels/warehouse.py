"""The main view: the whole floor with everything on it."""

import cv2
import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.layout import Rect
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.widgets import SMALL, FloorPicture, blend, darken, write
from warehouse_sim.engine.floor import STORING_ZONES
from warehouse_sim.engine.packages import State

_ROAD_SHARES = np.array([0.0, 0.06, 0.10, 0.14])  # of the road colour, by tier
_PLAZA_SHARE = 0.08


def draw(picture: np.ndarray, scene: Scene) -> None:
    frame, view = scene.frame, scene.view
    width, height = frame.size
    cells = np.full((height, width, 3), theme.FLOOR, dtype=np.uint8)
    for zone, colour in theme.ZONE_FLOOR.items():
        cells[frame.areas == zone] = colour
    if view.show_roads:
        blend(cells, _ROAD_SHARES[frame.roads], theme.ROAD)
    if view.show_plazas:
        blend(cells, frame.plazas * _PLAZA_SHARE, theme.PLAZA)

    floor = FloorPicture(picture, width, height)
    floor.show(cells)
    for charger in frame.chargers:
        floor.thing(charger.cell, theme.CHARGER)
    for package in frame.packages:
        if package.state is not State.CARRIED:  # those are under their robot
            floor.thing(package.cell, theme.package_colour(package))
    for robot in frame.robots:
        floor.robot(scene.spots[robot.number])
    write(picture, "ESC: exit", picture.shape[1] - 48, 12, theme.FAINT, SMALL)
    _legend(picture)


def _legend(picture: np.ndarray) -> None:
    top = picture.shape[0] - 10 - 12 * len(STORING_ZONES)
    darken(picture, Rect(1, top - 2, 45, 12 * len(STORING_ZONES) + 6), left=0.35)
    for row, zone in enumerate(STORING_ZONES):
        y = top + 12 * row + 10
        cv2.rectangle(picture, (4, y - 7), (12, y - 1), theme.ZONE_MAP[zone], -1)
        write(picture, theme.ZONE_SHORT[zone], 15, y, theme.BRIGHT, 0.32)
