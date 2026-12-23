"""
The changes the tests explain, each a directory of the dataset with its files before and
after.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.json_model import ValidatedJSONModel
from basstler.regular_expression import RegularExpression
from basstler.text_file import UTF_8, TextFile

from semantic_diff.action import Effect, Repository
from semantic_diff.code_base import CodeBase
from semantic_diff.explanation import Explanation, ExplanationSearch
from semantic_diff.source_file import SourceFile

DATASET = Path(__file__).resolve().parent / "dataset"
"""
The directory of the changes.
"""

# %% what is in the dataset


class SampleEntry(StrEnum):
    """
    What the directory of a change holds.
    """

    BEFORE = "before"
    """
    The files of the base.
    """

    AFTER = "after"
    """
    The files of the head.
    """

    EXPECTED = "expected.json"
    """
    What the program should say.
    """


class ExpectedAction(ValidatedJSONModel):
    """
    An action a change should be explained by.
    """

    sentence: str
    """
    What the reviewer reads.
    """

    effect: Effect
    """
    What it says about behaviour.
    """


class ExpectedExplanation(ValidatedJSONModel):
    """
    What the program should say about a change.
    """

    actions: tuple[ExpectedAction, ...]
    """
    The actions, in their order.
    """

    lines_left: int
    """
    The lines no action explains, white space left out.
    """

    new_definitions: tuple[str, ...] = ()
    """
    The sentences about new functions and classes.
    """

    possible_matches: tuple[tuple[str, str], ...] = ()
    """
    The definitions that may be the same, before and after.
    """


# %% a repository of only the files given


@dataclass(frozen=True)
class RepositoryOfSamples(Repository):
    """
    A repository holding nothing but the changed files.
    """

    base: CodeBase
    """
    Its files before.
    """

    head: CodeBase
    """
    Its files after.
    """

    @staticmethod
    def mentions(code: CodeBase, text: str) -> bool:
        """
        :param code: The files of one commit.
        :param text: A word, or several joined by signs.
        :return: Whether a file holds it as whole words.
        """
        pattern: re.Pattern[str] = RegularExpression.whole_word(text).compiled()
        return any(pattern.search(source.text) for source in code.files.values())

    def mentions_before(self, text: str) -> bool:
        return self.mentions(self.base, text)

    def mentions_after(self, text: str) -> bool:
        return self.mentions(self.head, text)

    def mentions_together_after(self, texts: tuple[str, ...]) -> bool:
        return any(
            all(self.mentions(CodeBase({path: source}), text) for text in texts)
            for path, source in self.head.files.items()
        )

    def holds_before(self, text: str) -> bool:
        return any(text in source.text for source in self.base.files.values())


# %% a change


@dataclass(frozen=True)
class ChangeSample:
    """
    One change of the dataset.
    """

    directory: Path
    """
    Where it is.
    """

    def files(self, side: SampleEntry) -> dict[PurePosixPath, bytes]:
        """
        :param side: One of the two versions.
        :return: The content of its files, stored as ``<name>.py.txt`` because the
            project's own checks read every ``.py`` file.
        """
        root = self.directory / side
        return {
            PurePosixPath(path.relative_to(root).with_suffix("")): path.read_bytes()
            for path in sorted(root.rglob("*.py.txt"))
        }

    def code(self, side: SampleEntry) -> CodeBase:
        """
        :param side: One of the two versions.
        :return: Its files.
        """
        return CodeBase(
            {
                path: SourceFile(path, content.decode(UTF_8))
                for path, content in self.files(side).items()
            }
        )

    @cached_property
    def base(self) -> CodeBase:
        """
        The version before.
        """
        return self.code(SampleEntry.BEFORE)

    @cached_property
    def head(self) -> CodeBase:
        """
        The version after.
        """
        return self.code(SampleEntry.AFTER)

    @cached_property
    def explanation(self) -> Explanation:
        """
        What the program says.
        """
        repository = RepositoryOfSamples(self.base, self.head)
        return ExplanationSearch(self.base, self.head, repository).explanation()

    @cached_property
    def expected(self) -> ExpectedExplanation:
        """
        What it should say.
        """
        text = TextFile(self.directory / SampleEntry.EXPECTED).read()
        return ExpectedExplanation.from_json(json.loads(text))


def change_samples() -> list[ChangeSample]:
    """
    :return: Every change of the dataset, by name.
    """
    return [ChangeSample(path) for path in sorted(DATASET.iterdir())]
