"""The line charts: packages, flow and fleet over time."""

import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.theme import Colour
from warehouse_sim.dashboard.widgets import Series, line_chart
from warehouse_sim.dashboard.words import duration, number, rate
from warehouse_sim.engine.robots import Group

_PERCENT = (0.0, 100.0)
_CHARGING = theme.GROUP_COLOUR[Group.CHARGING]


def draw_packages(picture: np.ndarray, scene: Scene) -> None:
    lines = [  # the totals as they grew since the left edge, or in the end they would all be flat
        _line(scene, "entered", "Imported", (60, 200, 60), "packages", growth=True),
        _line(scene, "collected", "Exported", (90, 90, 230), "packages", growth=True),
        _line(scene, "late", "Tot Late", (40, 160, 240), "packages", growth=True),
        _line(scene, "late now", "Late now", (180, 100, 240), "late now"),
    ]
    line_chart(picture, _title(scene, "Imports, Exports & Late"), lines, scene.history.span)


def draw_flow(picture: np.ndarray, scene: Scene) -> None:
    figures, history = scene.frame.figures, scene.history
    share = figures["late now share"] * 100.0
    lines = [
        _line(scene, "limit", "Limit", (80, 190, 80), "limit", with_rate=False),
        _line(scene, "last minute", "Out/min", theme.OUTPUT, "last minute", with_rate=False),
        _line(scene, "delivery time", "Deliv s", theme.DELIVERY_TIME, "time", with_rate=False),
        Series(
            history.of("late now share") * 100.0,
            (80, 80, 210),
            f"Late%: {share:.0f}",
            "share",
            _PERCENT,
        ),
    ]
    line_chart(picture, _title(scene, "Flow Control"), lines, history.span)


def draw_fleet(picture: np.ndarray, scene: Scene) -> None:
    robots = (0.0, float(scene.history.of("robots").max(initial=1.0)))  # the most there were
    lines = [
        _line(scene, "battery", "Batt%", (50, 200, 200), "battery", limits=_PERCENT),
        _line(scene, "working", "Working", (60, 180, 60), "robots", limits=robots),
        _line(scene, "charging", "Chging", _CHARGING, "robots", limits=robots),
        _line(scene, "idle", "Idle", (130, 130, 130), "robots", limits=robots),
    ]
    line_chart(picture, _title(scene, "Fleet Health"), lines, scene.history.span)


def _title(scene: Scene, text: str) -> str:
    return f"{text} ({duration(scene.history.span)})"


def _line(
    scene: Scene,
    name: str,
    label: str,
    colour: Colour,
    scale: str,
    limits: tuple[float, float] | None = None,
    with_rate: bool = True,
    growth: bool = False,  # draw how much was added, not the figure itself
) -> Series:
    text = f"{label}: {number(scene.frame.figures[name])}"
    if with_rate:
        text += f" ({rate(scene.history.rate(name))})"
    values = scene.history.of(name)
    return Series(values - values[:1] if growth else values, colour, text, scale, limits)
