"""
What every kind of action has: parameters, a sentence, how it is recognised and applied,
and what it does to behaviour.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath
from typing import Any

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel

from semantic_diff.alignment import AlignedCode
from semantic_diff.code_base import CodeBase
from semantic_diff.matching import DefinitionMatcher

LONGEST_SENTENCE = 160
"""
The most characters a sentence may have for its action to be shown.
"""

# %% what an action does to behaviour


class Effect(StrEnum):
    """
    What an action does to how the program behaves.
    """

    KEEPS = "keeps behaviour"
    """
    The program does the same, under the stated assumption.
    """

    CHANGES = "changes behaviour"
    """
    The program can do something it did not do before, or the reverse.
    """

    UNKNOWN = "unknown"
    """
    The checks made here do not decide it.
    """


class Judgement(ValidatedJSONModel):
    """
    What an action does to behaviour, and what that rests on.
    """

    effect: Effect
    """
    What it does.
    """

    reason: str
    """
    The assumption a kept behaviour rests on, or what leaves it changed or unknown.
    """


class Family(StrEnum):
    """
    The two families whose share of a change is measured apart.
    """

    REORGANISING = "reorganising"
    """
    Code goes elsewhere or is called otherwise.
    """

    BEHAVIOUR = "new or changed behaviour"
    """
    Code does something else.
    """


# %% what recognising and judging read


@dataclass(frozen=True)
class Recognition:
    """
    The state reached so far beside the head it has to become.
    """

    state: CodeBase
    """
    The code after the actions found so far.
    """

    head: CodeBase
    """
    The code of the head commit.
    """

    @cached_property
    def matcher(self) -> DefinitionMatcher:
        """
        Which definition of the state is which of the head.
        """
        return DefinitionMatcher(self.state, self.head)

    @cached_property
    def aligned(self) -> AlignedCode:
        """
        The statements of matched definitions side by side.
        """
        return AlignedCode(self.state, self.head, self.matcher)


class Repository(ABC):
    """
    What the files a pull request does not change say about a name.
    """

    @abstractmethod
    def mentions_before(self, text: str) -> bool:
        """
        :param text: A word, or several joined by signs.
        :return: Whether any file of the base commit holds it as whole words.
        """

    @abstractmethod
    def mentions_after(self, text: str) -> bool:
        """
        :param text: A word, or several joined by signs.
        :return: Whether any file of the head commit holds it as whole words.
        """

    @abstractmethod
    def mentions_together_after(self, texts: tuple[str, ...]) -> bool:
        """
        :param texts: Words, or several joined by signs.
        :return: Whether one file of the head commit holds each of them as whole words.
        """

    def takes_from_after(self, path: PurePosixPath, name: str) -> bool:
        """
        :param path: A module of the head commit.
        :param name: A name it had.
        :return: Whether a file may still take that name from that module.
        """
        is_package = path.stem == "__init__"
        module = path.parent.name if is_package else path.stem
        return (
            self.mentions_after(f"{module}.{name}")
            or self.mentions_together_after((f"{module} import", name))
            or self.mentions_together_after((f"import {module}", name))
            or self.mentions_together_after((f"{module} as", name))
        )

    @abstractmethod
    def holds_before(self, text: str) -> bool:
        """
        :param text: Any text.
        :return: Whether a file of the base commit holds it, also inside a word.
        """


@dataclass(frozen=True)
class Transition:
    """
    An action's surroundings when it is judged.
    """

    before: CodeBase
    """
    The code right before it.
    """

    after: CodeBase
    """
    The code right after it.
    """

    head: CodeBase
    """
    The code of the head commit.
    """

    repository: Repository
    """
    The whole repository at both commits.
    """


# %% an action


class Action(ValidatedJSONModel, ABC):
    """
    One named change of the code, applied by its parameters alone.

    A new kind is a subclass in a module of :mod:`semantic_diff.kinds`; nothing lists the
    kinds.
    """

    @classproperty
    @abstractmethod
    def order(cls) -> int:
        """
        When it is looked for; lower comes first.
        """

    @classproperty
    def family(cls) -> Family:
        """
        The family its lines are counted in.
        """
        return Family.BEHAVIOUR

    @classproperty
    def is_removal(cls) -> bool:
        """
        Whether it only takes whole definitions or files out.
        """
        return False

    @classmethod
    @abstractmethod
    def recognise(cls, recognition: Recognition) -> Iterable[Action]:
        """
        :param recognition: The state reached so far beside the head.
        :return: Actions of this kind that may bring the state closer to the head, which
            only applying them shows.
        """

    @abstractmethod
    def apply(self, code: CodeBase) -> CodeBase | None:
        """
        :param code: Some code.
        :return: The code after the action, ``None`` when it cannot be made there.
        """

    @property
    @abstractmethod
    def sentence(self) -> str:
        """
        What it does, naming everything new it writes.
        """

    @abstractmethod
    def judge(self, transition: Transition) -> Judgement:
        """
        :param transition: The code around it.
        :return: What it does to behaviour.
        """

    @property
    def parts(self) -> tuple[Action, ...]:
        """
        The same action for each of its places alone, for when it cannot be made in all
        of them; empty when it has one place.
        """
        return ()

    @property
    def record(self) -> dict[str, Any]:
        """
        The action as JSON, read back by :func:`semantic_diff.kinds.recorded_action`.
        """
        return {"kind": type(self).__name__, "parameters": self.to_json()}


class ActionInPlaces(Action):
    """
    An action doing the same in several places, listed by its field ``places``.
    """

    @classproperty
    def fewest_places(cls) -> int:
        """
        In how many places it must be done to be worth a sentence.
        """
        return 1

    @property
    def parts(self) -> tuple[Action, ...]:
        """
        One action for each of :attr:`places`, none when it needs several.
        """
        if len(self.places) == 1 or self.fewest_places > 1:
            return ()
        return tuple(replace(self, places=(place,)) for place in self.places)


# %% wording


def quoted(text: str) -> str:
    """
    :param text: Some code.
    :return: It on one line between backticks.
    """
    return f"`{' '.join(text.split())}`"


def counted(count: int, noun: str) -> str:
    """
    :param count: How many.
    :param noun: What, in the singular.
    :return: Both, the noun in the right number.
    """
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def listed(labels: Iterable[str], most_names: int = 3, longest: int = 60) -> str:
    """
    :param labels: What to list.
    :param most_names: The most to name.
    :param longest: The most characters to use when there is more than one.
    :return: The names, each once, or the first ones and how many more there are.
    """
    names = list(dict.fromkeys(labels))
    shown = names[:most_names]
    while len(shown) > 1 and len(", ".join(shown)) > longest:
        shown.pop()
    if len(shown) == len(names):
        return ", ".join(names)
    return f"{', '.join(shown)} and {len(names) - len(shown)} more"


def files_text(files: Iterable[PurePosixPath]) -> str:
    """
    :param files: Some files.
    :return: The name of the only one, or how many there are.
    """
    names = sorted(set(files))
    return names[0].name if len(names) == 1 else counted(len(names), "file")


def grouped[Key, Value](
    pairs: Iterable[tuple[Key, Value]],
) -> Iterator[tuple[Key, tuple[Value, ...]]]:
    """
    :param pairs: Values, each behind its key.
    :return: Each key with its values, in the order the keys first came.
    """
    groups: dict[Key, list[Value]] = {}
    for key, value in pairs:
        groups.setdefault(key, []).append(value)
    for key, values in groups.items():
        yield key, tuple(values)
