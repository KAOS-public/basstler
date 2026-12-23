"""Answers calls one after the other, with undo and redo."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

from commands import CHANGES, QUESTIONS, Commands
from errors import Refusal
from fields import Fields
from shop import Shop


@dataclass(frozen=True)
class Change:
    """One change, with the shop on its other side."""

    command: str
    shop: Shop
    """The shop before the change to undo it, after the change to redo it."""


@dataclass
class Session:
    """The shop now, and the changes that led there or were taken back."""

    step: int
    """The number of the last requirement that holds."""
    shop: Shop = field(default_factory=Shop)
    """Never modified in place: a change works on a copy."""
    done: list[Change] = field(default_factory=list)
    taken_back: list[Change] = field(default_factory=list)

    def answer(self, call: dict[str, Any]) -> dict[str, Any]:
        """The answer to one call."""
        before = self.shop
        try:
            answer = {"ok": self._carry_out(call)}
        except Refusal as refusal:
            return refusal.answer()
        if self.shop is before:
            return answer
        ordered_counts = self.step >= 17
        low = self.shop.low(ordered_counts) - before.low(ordered_counts)
        if low:
            answer["low"] = sorted(low)
        return answer

    def _carry_out(self, call: dict[str, Any]) -> Any:
        """Do what a call says and give what stands under ``ok``."""
        command = call.get("do")
        if not isinstance(command, str):
            raise Refusal("unknown-command")
        if command == "undo":
            return {"undone": self._step_over(self.done, self.taken_back, command)}
        if command == "redo":
            return {"redone": self._step_over(self.taken_back, self.done, command)}
        fields = Fields(call, self.step)
        if command in QUESTIONS:
            return QUESTIONS[command](Commands(self.shop, fields))
        if command not in CHANGES:
            raise Refusal("unknown-command")
        changed = copy.deepcopy(self.shop)
        result = CHANGES[command](Commands(changed, fields))
        self.done.append(Change(command, self.shop))
        self.taken_back.clear()
        self.shop = changed
        return result

    def _step_over(
        self, source: list[Change], target: list[Change], command: str
    ) -> str:
        """Go to the other side of the last change of a list; give its command."""
        if not source:
            raise Refusal(f"nothing-to-{command}")
        change = source.pop()
        target.append(Change(change.command, self.shop))
        self.shop = change.shop
        return change.command
