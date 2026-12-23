"""Reading the floor from pictures, and the layout used when there are none.

A map can be any size: it is stretched over the grid.  Zones are told apart by
hue, so any clear shade works.  Black, white, grey and very pale or very dark
shades are neutral.
"""

import logging
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from warehouse_sim.engine.floor import Cell, Zone, cells_of
from warehouse_sim.settings import Settings, SettingsError

_log = logging.getLogger(__name__)

# OpenCV hue runs from 0 to 179, saturation and brightness from 0 to 255.
_LEAST_SATURATION = 60
_LEAST_BRIGHTNESS = 40
_HUES = {
    Zone.IMPORT: ((35, 85),),  # green
    Zone.STORAGE: ((90, 140),),  # blue, cyan
    Zone.EXPORT: ((0, 12), (158, 179)),  # red, which goes past the end of the scale
}

_BAND_MARGIN = 3  # cells left free around the default zones
_BAND_SCALE = 0.775  # share of the width and of the height they take


@dataclass(frozen=True)
class Maps:
    """Where the zones are, and where chargers and robots may appear."""

    zones: np.ndarray
    chargers: tuple[Cell, ...]
    robots: tuple[Cell, ...]


def load(settings: Settings) -> Maps:
    """The three maps from the settings.

    A missing one gets its default, and so does a charger or robot map without any colour.
    """
    plan = settings.floor
    size = plan.width, plan.height
    zones = _zones(_picture(plan.zone_map, size))
    chargers = _marked(_picture(plan.charger_map, size))
    robots = _marked(_picture(plan.robot_map, size))
    return Maps(
        zones=bands(*size) if zones is None else zones,
        chargers=chargers or ring(*size, inset=1),
        robots=robots or ring(*size, inset=0),
    )


def _picture(path: Path, size: tuple[int, int]) -> np.ndarray | None:
    """The picture at *path*, one pixel for each cell, as hue, saturation and brightness."""
    if not path.is_file():
        _log.info("no map at %s, using the default", path)
        return None
    try:
        # Not cv2.imread, which cannot open every path on Windows.
        data = np.fromfile(path, dtype=np.uint8)
    except OSError as error:
        raise SettingsError(f"cannot read the map {path}: {error.strerror}") from error
    picture = cv2.imdecode(data, cv2.IMREAD_COLOR) if len(data) else None
    if picture is None:
        raise SettingsError(f"the map {path} is not a picture")
    picture = cv2.resize(picture, size, interpolation=cv2.INTER_NEAREST)
    return cv2.cvtColor(picture, cv2.COLOR_BGR2HSV)


def _coloured(picture: np.ndarray) -> np.ndarray:
    return (picture[..., 1] >= _LEAST_SATURATION) & (picture[..., 2] >= _LEAST_BRIGHTNESS)


def _zones(picture: np.ndarray | None) -> np.ndarray | None:
    if picture is None:
        return None
    zones = np.zeros(picture.shape[:2], dtype=np.uint8)
    hue, coloured = picture[..., 0], _coloured(picture)
    for zone, ranges in _HUES.items():
        for low, high in ranges:
            zones[coloured & (hue >= low) & (hue <= high)] = zone
    return zones


def _marked(picture: np.ndarray | None) -> tuple[Cell, ...]:
    return () if picture is None else tuple(cells_of(_coloured(picture)))


def bands(width: int, height: int) -> np.ndarray:
    """The default zones: three equal bands, import above storage above export."""
    inner_width, inner_height = width - 2 * _BAND_MARGIN, height - 2 * _BAND_MARGIN
    band_width = int(inner_width * _BAND_SCALE)
    band_height = max(int(inner_height // 3 * _BAND_SCALE), 1)
    left = _BAND_MARGIN + (inner_width - band_width) // 2
    top = _BAND_MARGIN + (inner_height - band_height * 3) // 2
    zones = np.zeros((height, width), dtype=np.uint8)
    for row, zone in enumerate((Zone.IMPORT, Zone.STORAGE, Zone.EXPORT)):
        start = top + row * band_height
        zones[start : start + band_height, left : left + band_width] = zone
    return zones


def ring(width: int, height: int, inset: int) -> tuple[Cell, ...]:
    """The cells *inset* cells in from the edge, all the way around."""
    mask = np.zeros((height, width), dtype=bool)
    mask[inset : height - inset, inset : width - inset] = True
    mask[inset + 1 : height - inset - 1, inset + 1 : width - inset - 1] = False
    return tuple(cells_of(mask))
