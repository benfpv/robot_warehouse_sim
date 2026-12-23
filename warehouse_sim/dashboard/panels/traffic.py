"""Where robots drive: lately in colour, over the whole run in grey, with the roads on top."""

import cv2
import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.widgets import FloorPicture, blend

_ROAD_SHARES = np.array([0.0, 0.20, 0.30, 0.42])  # of white, by tier
_PLAZA_SHARE = 0.25
_TOTAL_SHARE = 0.30  # light of the whole run's traffic
_BUSIEST_PERCENTILE = 98  # shown as the busiest, so that one cell does not dim the rest
_CONTRAST = 1.5
_SPOT_BUSY = (0, 220, 80)  # what the roads join: at least half as busy as the busiest one
_SPOT_QUIETER = (160, 160, 0)


def draw(picture: np.ndarray, scene: Scene) -> None:
    frame, view = scene.frame, scene.view
    width, height = frame.size
    cells = np.zeros((height, width, 3), dtype=np.uint8)
    if view.show_heat:
        recent = _light(frame.recent_traffic)
        cells = cv2.applyColorMap(recent, cv2.COLORMAP_JET)
        cells[recent == 0] = 0
        total = _light(frame.total_traffic) * _TOTAL_SHARE
        cells = np.minimum(cells + total[:, :, np.newaxis], 255).astype(np.uint8)
    if view.show_roads:
        blend(cells, _ROAD_SHARES[frame.roads], (255, 255, 255))
    if view.show_plazas:
        blend(cells, frame.plazas * _PLAZA_SHARE, theme.PLAZA)

    floor = FloorPicture(picture, width, height)
    floor.show(cells)
    if view.show_roads and frame.road_spots:
        busiest = frame.road_spots[0][1]
        for cell, heat in frame.road_spots:
            colour = _SPOT_BUSY if heat >= busiest / 2 else _SPOT_QUIETER
            cv2.circle(picture, floor.middle(cell), 1, colour, -1)


def _light(traffic: np.ndarray) -> np.ndarray:
    """*traffic* from 0 to 255."""
    if traffic.max() <= 0:
        return np.zeros(traffic.shape, dtype=np.uint8)
    top = float(np.percentile(traffic[traffic > 0], _BUSIEST_PERCENTILE))
    return (np.minimum(traffic / top, 1.0) ** _CONTRAST * 255).astype(np.uint8)
