"""The figures of the last half hour, one sample for each simulated second."""

from collections.abc import Mapping

import numpy as np

LENGTH = 1800  # samples kept; memory and drawing time do not grow beyond them
_SHORTEST_SPAN = 30  # samples a chart is wide at least
_RATE_OVER = 10  # samples a rate is taken over


class History:
    def __init__(self) -> None:
        self._rows: dict[str, int] = {}
        self._values = np.zeros((0, LENGTH))
        self.count = 0  # samples there are

    def add(self, figures: Mapping[str, float]) -> None:
        """Add a sample.  Each one must hold the same figures."""
        if not self._rows:
            self._rows = {name: row for row, name in enumerate(figures)}
            self._values = np.zeros((len(figures), LENGTH))
        self._values[:, :-1] = self._values[:, 1:]
        for name, value in figures.items():
            self._values[self._rows[name], -1] = value
        self.count = min(self.count + 1, LENGTH)

    @property
    def span(self) -> int:
        """How many samples a chart shows.  It grows until all that are kept fit."""
        return max(self.count, _SHORTEST_SPAN)

    def of(self, name: str) -> np.ndarray:
        """Every sample of the figure *name*, the oldest first."""
        if self.count == 0:
            return np.zeros(0)
        return self._values[self._rows[name], LENGTH - self.count :]

    def rate(self, name: str) -> float:
        """How fast the figure *name* has been changing lately, per second."""
        values = self.of(name)[-(_RATE_OVER + 1) :]
        return float(values[-1] - values[0]) / (len(values) - 1) if len(values) > 1 else 0.0
