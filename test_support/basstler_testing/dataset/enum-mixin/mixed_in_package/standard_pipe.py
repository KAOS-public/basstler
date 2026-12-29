"""
An enum mixing in a dataclass of another module.
"""

from __future__ import annotations

from enum import Enum

from .pipe_size import PipeOffer, PipeSize


class StandardPipe(PipeSize, Enum):
    """
    The pipes on sale.
    """

    SMALL = (12.0,)
    """
    The smallest one.
    """

    def offer(self) -> PipeOffer:
        """
        :return: What the pipe costs.
        """
        return PipeOffer(price=self.inner_diameter)
