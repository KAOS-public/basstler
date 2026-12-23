"""
What users of a version rely on, as named things, and how two versions differ in them.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.class_property import classproperty

# %% one named thing


class SurfaceKind(StrEnum):
    """
    The kinds of things users rely on, each in the words a reason names it by.
    """

    COMMAND_GROUP = "command group"
    """
    A word that opens a group of commands after ``basstler``.
    """

    COMMAND = "command"
    """
    One command of a group.
    """

    FLAG = "command flag"
    """
    An option of a command of a group.
    """

    RUNNABLE_MODULE = "runnable module"
    """
    A module run with ``python -m``, as the plugin's own scripts and workflows do.
    """

    MODULE_SUBCOMMAND = "subcommand of a runnable module"
    """
    One command of a module run with ``python -m``.
    """

    MODULE_FLAG = "flag of a runnable module"
    """
    An option of a module run with ``python -m``.
    """

    SCRIPT = "plugin script"
    """
    A shell script of the plugin.
    """

    SCRIPT_FLAG = "plugin script flag"
    """
    An option of a shell script of the plugin.
    """

    SKILL = "skill"
    """
    A skill of the plugin.
    """

    HOOK = "hook"
    """
    A command the plugin registers for an event of a session.
    """

    ENVIRONMENT_VARIABLE = "environment variable"
    """
    A variable basstler reads from the environment.
    """

    CONFIGURATION_FIELD = "configuration field"
    """
    A key of a file users write.
    """

    WORKFLOW_INPUT = "reusable workflow input"
    """
    An input or a secret of a workflow other repositories call.
    """

    SETUP_STEP = "setup step"
    """
    A step or check of setting basstler up.
    """

    PLAYBOOK_COMPONENT = "playbook component"
    """
    A class a project's playbook builds its own parts from.
    """

    CODE_RULE_CHECKER = "code rule checker"
    """
    A check of a code rule.
    """

    DISTRIBUTION = "distribution"
    """
    A package installed by its own name.
    """

    TEMPLATE = "shipped template"
    """
    A page, script or document basstler fills in and hands to the user.
    """

    PUBLIC_CLASS = "public class"
    """
    An importable class of no more specific kind.
    """

    PUBLIC_FUNCTION = "public function"
    """
    An importable function that is no command.
    """

    @classproperty
    def invoked_by_owner(cls) -> frozenset[SurfaceKind]:
        """
        The kinds users write together with their owner, so moving one to another owner
        removes it for them; any other kind stays the same under a new owner.
        """
        return frozenset(
            {cls.COMMAND_GROUP, cls.COMMAND, cls.FLAG, cls.SCRIPT_FLAG}
            | {cls.WORKFLOW_INPUT}
        )


@dataclass(frozen=True, kw_only=True)
class SurfaceEntry:
    """
    One named thing users rely on, and where it is declared.
    """

    kind: SurfaceKind
    """
    What it is.
    """

    owner: str = ""
    """
    What it belongs to, such as the command of a flag; empty when it stands alone.
    """

    label: str
    """
    What it is called within its owner.
    """

    path: PurePosixPath
    """
    The file declaring it.
    """

    line_number: int
    """
    The line declaring it, counted from 1.
    """

    @property
    def full_name(self) -> str:
        """
        Its owner and its label together.
        """
        return f"{self.owner} {self.label}".strip()

    @property
    def location(self) -> str:
        """
        Where it is declared, as editors and compilers write a position.
        """
        return f"{self.path}:{self.line_number}"


# %% the difference of two versions


@dataclass(frozen=True, kw_only=True)
class SurfaceDifference:
    """
    What a change adds to and removes from what users rely on.
    """

    added: tuple[SurfaceEntry, ...]
    """
    What only the head has.
    """

    removed: tuple[SurfaceEntry, ...]
    """
    What only the base has.
    """


@dataclass(frozen=True, kw_only=True)
class PublicSurface:
    """
    Everything users of one version rely on.
    """

    entries: tuple[SurfaceEntry, ...]
    """
    The named things, in the order they were read.
    """

    @cached_property
    def by_full_name(self) -> dict[tuple[SurfaceKind, str], SurfaceEntry]:
        """
        The first entry of each kind and full name.
        """
        found: dict[tuple[SurfaceKind, str], SurfaceEntry] = {}
        for entry in self.entries:
            found.setdefault((entry.kind, entry.full_name), entry)
        return found

    def entries_missing_from(self, *, other: PublicSurface) -> list[SurfaceEntry]:
        """
        :param other: Another version.
        :return: The entries of this version *other* has none of the same kind and full
            name as.
        """
        return [
            entry
            for identity, entry in self.by_full_name.items()
            if identity not in other.by_full_name
        ]

    def difference_to(self, *, head: PublicSurface) -> SurfaceDifference:
        """
        :param head: The version after the change.
        :return: What the change adds and removes, leaving out what it only moves to
            another owner under the same label.
        """
        removed = self.entries_missing_from(other=head)
        added = head.entries_missing_from(other=self)
        moved = self.count_labels(removed) & self.count_labels(added)
        return SurfaceDifference(
            added=self.leave_out(entries=added, moved=moved),
            removed=self.leave_out(entries=removed, moved=moved),
        )

    @staticmethod
    def count_labels(
        entries: Iterable[SurfaceEntry],
    ) -> Counter[tuple[SurfaceKind, str]]:
        """
        :param entries: Named things.
        :return: How many of them share each kind and label, leaving out the kinds that
            cannot move to another owner.
        """
        return Counter(
            (entry.kind, entry.label)
            for entry in entries
            if entry.kind not in SurfaceKind.invoked_by_owner
        )

    @staticmethod
    def leave_out(
        *, entries: Iterable[SurfaceEntry], moved: Counter[tuple[SurfaceKind, str]]
    ) -> tuple[SurfaceEntry, ...]:
        """
        :param entries: The entries one version alone has.
        :param moved: How many of each kind and label only moved.
        :return: The entries that did not move.
        """
        seen: defaultdict[tuple[SurfaceKind, str], int] = defaultdict(int)
        remaining: list[SurfaceEntry] = []
        for entry in entries:
            identity = (entry.kind, entry.label)
            seen[identity] += 1
            if seen[identity] > moved[identity]:
                remaining.append(entry)
        return tuple(remaining)
