"""Chance, kept apart by what it decides."""

from random import Random


class Chance:
    """One random stream for each purpose, all from one seed.

    With separate streams, a change to one thing (more robots, say) leaves the
    others as they were (the same packages, with the same deadlines).
    """

    def __init__(self, seed: int):
        self.seed = seed
        self._streams: dict[str, Random] = {}

    def stream(self, purpose: str) -> Random:
        """The stream for *purpose*, always the same one for the same seed and name."""
        if purpose not in self._streams:
            self._streams[purpose] = Random(f"{self.seed}/{purpose}")
        return self._streams[purpose]
