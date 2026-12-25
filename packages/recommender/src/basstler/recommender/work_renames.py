"""
Reading what the owner said about work under the name it had before.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, fields, is_dataclass, replace
from typing import Any

from basstler.plan.dependencies import ItemReference
from basstler.recommender.observations import Observations
from basstler.recommender.priority_policy import NamedPolicyEntry
from basstler.recommender.work_reference import WorkReferenceText


@dataclass(frozen=True, kw_only=True)
class WorkRenames:
    """
    The items that were renamed, or whose plan was.
    """

    today_by_earlier_name: dict[str, ItemReference]
    """
    Each item as it is called now, by a name it had before.
    """

    @classmethod
    def seen_in(cls, *, observations: Observations) -> WorkRenames:
        """
        :param observations: What the last look saw.
        :return: The renames it knows of.
        """
        return cls(
            today_by_earlier_name={
                WorkReferenceText().caseless_name_of(reference=earlier): work.work
                for work in observations.works
                for earlier in work.earlier_names
            }
        )

    def applied_to[Given](self, *, value: Given) -> Given:
        """
        :param value: An input of the owner, or any part of one.
        :return: The same with every item under its name of today. Of two entries that
            say the same thing about one item then, the one that used today's name stays.
        """
        if not self.today_by_earlier_name:
            return value
        if isinstance(value, ItemReference):
            name = WorkReferenceText().caseless_name_of(reference=value)
            return self.today_by_earlier_name.get(name, value)
        if isinstance(value, tuple):
            return tuple(self._merged(entries=value))
        if not is_dataclass(value):
            return value
        renamed = {
            part.name: self.applied_to(value=value.__dict__[part.name])
            for part in fields(value)
            if part.init and part.name in value.__dict__
        }
        changed = {
            name: part for name, part in renamed.items() if part != value.__dict__[name]
        }
        return replace(value, **changed) if changed else value

    def _merged(self, *, entries: tuple[Any, ...]) -> Iterator[Any]:
        """
        :param entries: A list of an input.
        :return: Its entries with today's names, those a rename repeats left out.
        """
        renamed = [self.applied_to(value=entry) for entry in entries]
        kept_names = {
            entry.distinguishing_name
            for entry, after in zip(entries, renamed, strict=True)
            if isinstance(entry, NamedPolicyEntry) and entry == after
        }
        kept_references = {
            entry for entry in entries if isinstance(entry, ItemReference)
        }
        for entry, after in zip(entries, renamed, strict=True):
            if entry != after:
                if isinstance(after, NamedPolicyEntry):
                    if after.distinguishing_name in kept_names:
                        continue
                    kept_names.add(after.distinguishing_name)
                elif isinstance(after, ItemReference):
                    if after in kept_references:
                        continue
                    kept_references.add(after)
            yield after
