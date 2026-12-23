"""
The playbook of the sample shop, whose one command prints what sending an order costs.
"""

from __future__ import annotations

from cyclopts import App

from basstler.playbook.command_group import CommandGroup
from basstler.playbook.playbook import Playbook

shop_app = App(name="shop", help="Price what the shop sends.")


@shop_app.command(name="price")
def print_price(*, country: str = "DE") -> None:
    """
    Print what sending an order costs.

    :param country: Where it goes.
    """
    print(country)


BASSTLER_PLAYBOOK = Playbook(components=(CommandGroup(app=shop_app),))
