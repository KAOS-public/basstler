"""
A shop that sells one article.
"""

from __future__ import annotations

import subprocess
import sys


class Till:
    """
    Where a customer pays.
    """

    def sell(self, prices: list[int]) -> int:
        """
        Sell every article a customer brought.

        :param prices: What each article costs.
        :return: What the customer pays.
        """
        self.greet()
        total = self.sum_up(prices)
        self.print_receipt()
        return total

    def greet(self) -> None:
        """
        Say hello.
        """

    def sum_up(self, prices: list[int]) -> int:
        """
        :return: The sum of the prices.
        """
        return sum(self.price_with_tax(price) for price in prices)

    @staticmethod
    def price_with_tax(price: int) -> int:
        return price + 1

    def print_receipt(self) -> None:
        """
        Print the receipt in a program of its own.
        """
        subprocess.run([sys.executable, "-m", "shop.receipt"], check=True)
