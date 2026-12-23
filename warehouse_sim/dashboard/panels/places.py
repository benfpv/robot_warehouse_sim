"""Where the chargers are, and where the packages are."""

from collections.abc import Iterable

import numpy as np

from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.widgets import FloorPicture
from warehouse_sim.engine.floor import Cell

_DOT = (255, 255, 255)


def draw_chargers(picture: np.ndarray, scene: Scene) -> None:
    _dots(picture, scene, (charger.cell for charger in scene.frame.chargers))


def draw_packages(picture: np.ndarray, scene: Scene) -> None:
    _dots(picture, scene, (package.cell for package in scene.frame.packages))


def _dots(picture: np.ndarray, scene: Scene, places: Iterable[Cell]) -> None:
    floor = FloorPicture(picture, *scene.frame.size)
    for cell in places:
        floor.dot(cell, _DOT)
