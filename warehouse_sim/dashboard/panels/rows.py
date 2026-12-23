"""What the four lists have in common: a heading, and rows of text below it."""

from collections.abc import Callable, Sequence

import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.widgets import Line

HEADING = 11
FIRST_ROW = 22
ROW = 10


def heading(picture: np.ndarray, text: str, note: str = "") -> None:
    Line(picture, 4, HEADING).add(text, theme.BRIGHT).add(note, theme.DIM)


def mode(picture: np.ndarray, scene: Scene, job: str) -> None:
    """The method in use for *job*, on the first row."""
    name = scene.frame.chosen[job]
    style = theme.method_style(job, name)
    Line(picture, 4, FIRST_ROW - 1).add(f"mode: {name.upper()} ({style.hint})", style.look.text)


def rows(
    picture: np.ndarray, top: int, room: int, items: Sequence, draw: Callable[[Line, object], None]
) -> None:
    """A row for each of *items*.  With more than fit in *room* rows, the last says how many."""
    shown = len(items) if len(items) <= room else room - 1
    for row, item in enumerate(items[:shown]):
        draw(Line(picture, 4, top + ROW * row), item)
    if shown < len(items):
        more = f"and {len(items) - shown} more"
        Line(picture, 4, top + ROW * shown).add(more, theme.DIM)


def separator(picture: np.ndarray, y: int) -> None:
    picture[y, :] = theme.OUTLINE
