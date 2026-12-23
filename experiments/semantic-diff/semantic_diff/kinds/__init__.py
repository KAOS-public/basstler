"""
The kinds of actions: every module here is imported, so a new kind only needs a class in
one of them.
"""

from __future__ import annotations

import importlib
import pkgutil
from functools import cache
from typing import Any

from semantic_diff.action import Action

for module in pkgutil.iter_modules(__path__):
    importlib.import_module(f"{__name__}.{module.name}")


@cache
def kinds_in_order() -> tuple[type[Action], ...]:
    """
    :return: Every kind of action, in the order they are looked for.
    """
    pending, found = [Action], []
    while pending:
        kind = pending.pop()
        pending.extend(kind.__subclasses__())
        if not kind.__abstractmethods__:
            found.append(kind)
    return tuple(sorted(found, key=lambda kind: (kind.order, kind.__name__)))


def recorded_action(record: dict[str, Any]) -> Action:
    """
    :param record: What :attr:`semantic_diff.action.Action.record` gave.
    :return: The action.
    """
    by_name = {kind.__name__: kind for kind in kinds_in_order()}
    return by_name[record["kind"]].from_json(record["parameters"])
