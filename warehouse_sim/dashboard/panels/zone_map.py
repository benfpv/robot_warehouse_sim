"""The zones as painted, and how full each one is.  The controls beside it are buttons."""

import cv2
import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.layout import Rect
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.widgets import FloorPicture, darken, write
from warehouse_sim.engine.floor import STORING_ZONES

_ROW = 11


def draw(picture: np.ndarray, scene: Scene) -> None:
    frame = scene.frame
    width, height = frame.size
    cells = np.full((height, width, 3), theme.FLOOR, dtype=np.uint8)
    for zone, colour in theme.ZONE_MAP.items():
        cells[frame.zones == zone] = colour
    FloorPicture(picture, width, height).show(cells)

    top = picture.shape[0] - _ROW * len(STORING_ZONES) - 3
    darken(picture, Rect(0, top, 50, _ROW * len(STORING_ZONES) + 3))
    for row, zone in enumerate(STORING_ZONES):
        y, share = top + _ROW * (row + 1) - 1, frame.zone[zone].share
        cv2.rectangle(picture, (3, y - 7), (7, y - 2), theme.ZONE_MAP[zone], -1)
        text = f"{theme.ZONE_SHORT[zone]} {share:.0%}"
        write(picture, text, 10, y, theme.fullness_colour(share), 0.28)
