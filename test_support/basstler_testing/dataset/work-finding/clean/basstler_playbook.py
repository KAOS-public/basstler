"""
The shop's playbook: basstler's own commands, and one printing what sending costs.
"""

from __future__ import annotations

import json
import subprocess
import sys

from cyclopts import App

from basstler.playbook.command_group import CommandGroup
from basstler.playbook.playbook import DefaultPlaybook, Playbook

shop_app = App(name="shop", help="Price what the shop sends.")


@shop_app.command(name="price")
def print_price(*, country: str = "DE") -> None:
    """
    Print what sending an order of one item or more costs.

    :param country: Where it goes.
    """
    order = json.dumps({"prices": [0.0], "country": country})
    subprocess.run(
        [sys.executable, "-m", "shop"], input=order, encoding="utf-8", check=True
    )


BASSTLER_PLAYBOOK = Playbook(
    components=(*DefaultPlaybook().components, CommandGroup(app=shop_app))
)
