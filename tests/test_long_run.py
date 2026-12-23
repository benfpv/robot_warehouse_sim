"""It can run for months: memory levels off."""

import gc
import tracemalloc

import pytest

from warehouse_sim.dashboard import widgets
from warehouse_sim.dashboard.dashboard import Dashboard


@pytest.mark.slow
def test_memory_levels_off(build):
    """After a while everything has been made that is kept, and nothing more is added."""
    dashboard = Dashboard(build())

    def minutes(count):
        for _ in range(count * 60 * 2):
            for _ in range(20):
                dashboard.tick()
            dashboard.draw()
        widgets.size.cache_clear()  # it has a limit of its own, but takes longer to reach it
        gc.collect()
        return tracemalloc.get_traced_memory()[0]

    tracemalloc.start()
    try:
        early = minutes(2)
        late = minutes(4)
    finally:
        tracemalloc.stop()
    assert dashboard.warehouse.tally.collected > 500
    assert late - early < 100_000  # bytes, which is about ten for each tick
