"""Every panel: its title, and the function that draws it.

A panel draws on its own part of the window, from a ``Scene`` and nothing else.
To add one, give it a place in ``layout.py`` and a line in this table.
"""

from collections.abc import Callable
from typing import NamedTuple

import numpy as np

from warehouse_sim.dashboard.panels import (
    batteries,
    charger_list,
    charts,
    deadlines,
    flow,
    package_list,
    places,
    robot_list,
    robots,
    statistics,
    targets,
    traffic,
    warehouse,
    zone_map,
    zones_chart,
)
from warehouse_sim.dashboard.scene import Scene


class Panel(NamedTuple):
    title: str  # empty for panels that write their own
    draw: Callable[[np.ndarray, Scene], None]


PANELS: dict[str, Panel] = {
    "warehouse": Panel("WAREHOUSE", warehouse.draw),
    "chargers": Panel("CHARGERS", places.draw_chargers),
    "packages": Panel("PACKAGES", places.draw_packages),
    "zone map": Panel("ZONE MAP full%", zone_map.draw),
    "deadlines": Panel("DEADLINES", deadlines.draw),
    "batteries": Panel("FLEET BATT", batteries.draw),
    "robots": Panel("ROBOTS", robots.draw),
    "targets": Panel("PKG TARGETS", targets.draw),
    "traffic": Panel("TRAFFIC HEATMAP", traffic.draw),
    "flow": Panel("FLOW CTRL", flow.draw),
    "robot list": Panel("", robot_list.draw),
    "charger list": Panel("", charger_list.draw),
    "statistics": Panel("", statistics.draw),
    "package list": Panel("", package_list.draw),
    "packages chart": Panel("", charts.draw_packages),
    "flow chart": Panel("", charts.draw_flow),
    "zones chart": Panel("", zones_chart.draw),
    "fleet chart": Panel("", charts.draw_fleet),
}
