"""How many packages have how much time left."""

from enum import Enum

import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.frame import PackageView
from warehouse_sim.dashboard.layout import Rect
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.widgets import SMALL, TEXT, fill, write_centred
from warehouse_sim.dashboard.words import number


class Band(Enum):
    """How urgent a package is, with its label and colour."""

    OVERDUE = ("OVR", theme.BAD)
    CRITICAL = ("CRIT", theme.HIGH)
    URGENT = ("URG", theme.FAIR)
    NORMAL = ("NRML", theme.GOOD)
    COMFORTABLE = ("CMFT", (80, 190, 140))

    def __init__(self, label: str, colour: theme.Colour):
        self.label, self.colour = label, colour


def band_of(package: PackageView, urgent_time: float) -> Band:
    """The band *package* is in.  They follow from the time below which packages are urgent."""
    if package.late:
        return Band.OVERDUE
    if package.time_left < urgent_time / 3:
        return Band.CRITICAL
    if package.time_left < urgent_time:
        return Band.URGENT
    return Band.NORMAL if package.time_left < 2 * urgent_time else Band.COMFORTABLE


def draw(picture: np.ndarray, scene: Scene) -> None:
    frame = scene.frame
    counts = dict.fromkeys(Band, 0)
    for package in (*frame.packages, *frame.outside):
        counts[band_of(package, frame.urgent_time)] += 1
    most, total = max(max(counts.values()), 1), max(sum(counts.values()), 1)

    height, width = picture.shape[:2]
    top, foot = 14, height - 23
    columns = Rect(2, top, width - 4, foot - top).split_across(len(Band))
    for (band, count), column in zip(counts.items(), columns, strict=True):
        track = Rect(column.x + 2, top, column.width - 4, foot - top)
        fill(picture, track, theme.FLOOR)
        filled = max(round(count / most * track.height), 2) if count else 0
        fill(picture, Rect(track.x, foot - filled, track.width, filled), band.colour)
        # The count stands on its column, or inside the top of a high one
        stands_on = filled + 9 <= track.height
        label = Rect(track.x, foot - filled - 9 if stands_on else foot - filled + 1, track.width, 9)
        colour = band.colour if stands_on else theme.FLOOR
        write_centred(picture, number(count), label, colour if count else theme.FAINT, TEXT)
        below = Rect(track.x, foot + 3, track.width, 9)
        write_centred(picture, band.label, below, band.colour if count else theme.FAINT, SMALL)
        share = Rect(track.x, foot + 12, track.width, 9)
        write_centred(picture, f"{count / total:.0%}", share, theme.DIM, SMALL)
