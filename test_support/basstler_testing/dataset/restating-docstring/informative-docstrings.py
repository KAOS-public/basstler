"""
Docstrings that say something their name and type do not.
"""

from __future__ import annotations

from orders.models import Order


class OrderReader:
    """
    Reads orders from the shop's page.
    """

    owner_login: str
    """
    The login the shop is registered under.
    """

    timeout: float
    """
    The timeout, in seconds.
    """

    def stop_reading(self, order: Order) -> None:
        """
        Stop reading the order.

        :raises ValueError: If nothing was being read.
        """

    def undocumented(self) -> None:
        pass
