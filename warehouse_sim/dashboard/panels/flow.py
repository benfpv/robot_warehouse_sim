"""How many packages are let in, and why."""

import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.layout import Rect
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.widgets import bar, write
from warehouse_sim.dashboard.words import number


def draw(picture: np.ndarray, scene: Scene) -> None:
    frame, figures = scene.frame, scene.frame.figures
    height, width = picture.shape[:2]
    robots, inside = max(figures["robots"], 1), figures["inside"]

    share = frame.limit / max(frame.highest_limit, 1)
    text = f"limit {number(frame.limit)}/{number(frame.highest_limit)}"
    bar(picture, Rect(4, 16, width - 8, 10), share, theme.GOOD, text)
    over = inside > frame.limit
    text = f"pkgs {number(inside)}/{number(frame.limit)}"
    place = Rect(4, 29, width - 8, 10)
    bar(picture, place, inside / max(frame.limit, 1), theme.BAD if over else (80, 160, 80), text)

    late, spare, outside = figures["late now"], figures["spare"], number(figures["outside"])
    if frame.turned_away:
        outside += f" ({number(frame.turned_away)} refused)"
    lines = [
        ("aim", f"{frame.per_robot:g} pkg/bot", theme.PLAIN),
        ("pkg/bot", f"{inside / robots:.1f}", theme.BRIGHT),
        ("outside", outside, theme.BAD if frame.turned_away else theme.PLAIN),
        ("spare", f"{spare:.0f}/{robots:.0f} ({spare / robots:.0%})", _shown(spare, theme.FAIR)),
        ("late now", f"{number(late)} ({figures['late now share']:.0%})", _shown(late, theme.BAD)),
        ("out/min", f"{figures['last minute']:.0f}", theme.OUTPUT),
        ("deliv", f"{figures['delivery time']:.1f}s", theme.DELIVERY_TIME),
        ("mode", frame.chosen["flow"], theme.method_style("flow", frame.chosen["flow"]).look.text),
    ]
    for row, (label, value, colour) in enumerate(lines):
        y = 53 + 11 * row
        if y < height - 2:
            write(picture, label + ":", 4, y, theme.DIM, 0.24)
            write(picture, value, 58, y, colour, 0.24)


def _shown(value: float, colour: theme.Colour) -> theme.Colour:
    return colour if value else theme.DIM
