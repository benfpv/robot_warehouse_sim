"""The run so far, and the methods in use."""

import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.panels import rows
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.theme import Colour
from warehouse_sim.dashboard.widgets import Line
from warehouse_sim.dashboard.words import duration, number, rate
from warehouse_sim.engine.floor import STORING_ZONES

_VALUES = 56  # where they begin
_CHOICE = (80, 210, 180)


def draw(picture: np.ndarray, scene: Scene) -> None:
    rows.heading(picture, "SIM STATS")
    rows.mode(picture, scene, "flow")
    for row, (label, value, colour) in enumerate(_lines(scene)):
        y = rows.FIRST_ROW + rows.ROW * (row + 1)
        Line(picture, 4, y).add(f"{label}:", theme.DIM)
        Line(picture, _VALUES, y).add(value, colour)


def _lines(scene: Scene) -> list[tuple[str, str, Colour]]:
    frame, figures, history = scene.frame, scene.frame.figures, scene.history
    fullness = " ".join(f"{z.name[0]}:{frame.zone[z].share:.0%}" for z in STORING_ZONES)

    def counted(name: str, most: int | None = None) -> str:
        of = "" if most is None else f"/{number(most)}"
        return f"{number(figures[name])}{of} ({rate(history.rate(name))})"

    on_time = "-" if frame.on_time is None else f"{frame.on_time:.1%}"
    idle, robots = figures["idle"], figures["robots"]
    late = figures["late"]
    rebalancing = frame.chosen["zones"] != "fixed"
    change = frame.last_zone_change or "no change yet"
    return [
        ("elapsed", duration(frame.now), theme.BRIGHT),
        ("ticks", f"{number(figures['ticks'])} ({scene.ticks_per_second:.0f}/s)", theme.BRIGHT),
        ("seed", str(frame.seed), theme.BRIGHT),
        ("exported", counted("collected"), theme.BRIGHT),
        ("on time", on_time, theme.BRIGHT),
        ("late", counted("late"), theme.BAD if late else theme.BRIGHT),
        ("pkgs", counted("inside", frame.capacity), theme.BRIGHT),
        ("robots", f"idle:{idle:.0f}/{robots:.0f} b:{figures['battery']:.0f}%", theme.BRIGHT),
        *(
            (zone.name.lower(), counted(zone.name, frame.zone[zone].capacity), theme.BRIGHT)
            for zone in STORING_ZONES
        ),
        ("full", fullness, _CHOICE),
        ("zones", change if rebalancing else "fixed", _CHOICE if rebalancing else theme.DIM),
        *(
            (job, name, theme.method_style(job, name).look.text)
            for job, name in frame.chosen.items()
            if job != "zones"
        ),
    ]
