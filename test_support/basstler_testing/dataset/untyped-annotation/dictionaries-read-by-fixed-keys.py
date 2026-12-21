"""
Raw dictionaries whose keys the file reads by fixed names, each marked.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class OrderKey(StrEnum):
    """
    The keys of an order.
    """

    BUYER = "buyer"
    """
    Who ordered.
    """


@dataclass
class Shop:
    """
    A shop.
    """

    settings: dict[str, Any]  # violation
    """
    How the shop is set up.
    """

    def currency(self) -> str:
        """
        Read a setting.
        """
        return self.settings.get("currency")

    def document(self) -> dict:  # violation
        """
        Read the shop's file.
        """

    def owner(self) -> str:
        """
        Read a key of the document through a local name.
        """
        document = self.document()
        return document["owner"]


def buyer(order: Mapping[str, Any]) -> str:  # violation
    """
    Read a key named by an enum member.
    """
    return order[OrderKey.BUYER]


def buyers(orders: list[dict]) -> list[str]:  # violation
    """
    Read a key of each element.
    """
    return [order["buyer"] for order in orders]
