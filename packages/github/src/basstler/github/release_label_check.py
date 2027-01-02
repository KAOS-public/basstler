"""
The check that a pull request's label asks for the release its description declares.

Usage::

    python -m basstler.github.release_label_check <number> \\
        --repository <owner/name>
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from enum import Enum, StrEnum
from typing import Annotated

from cyclopts import App
from krrood.exceptions import DataclassException

from basstler.github.client import GitHubRestClient
from basstler.github.release_version import LabelledPullRequest, VersionPart
from basstler.github.repository_option import RepositoryArgument
from basstler.github.web_url import AbsentAsEmpty
from basstler.markdown_code_block import CodeFenceMark, CodeIndentation
from basstler.regular_expression import (
    Anchor,
    CharacterSet,
    RegularExpression,
    Separator,
    Wildcard,
)

# %% the release a description declares


class DescriptionGroup(StrEnum):
    """
    The named parts of what a :class:`DescriptionPattern` matches.
    """

    FENCE = "fence"
    """
    The characters opening a fenced code block, which also close it.
    """

    VERSION_PART = "version_part"
    """
    The version part a declaration names.
    """


class DescriptionPattern(Enum):
    """
    What is looked for in a description to find the release it declares.
    """

    CODE_BLOCK = RegularExpression.sequence(
        Anchor.LINE_START,
        RegularExpression.either(
            RegularExpression.sequence(
                Separator.SPACE_OR_TAB.zero_or_more(),
                RegularExpression.sequence(
                    RegularExpression.either(*CodeFenceMark),
                    CharacterSet.any_of("`~").zero_or_more(),
                ).captured_as(group=DescriptionGroup.FENCE),
                CharacterSet.any_except("`", Separator.LINE_BREAK).zero_or_more(),
                Anchor.LINE_END,
                Wildcard.ANY_CHARACTER.zero_or_more(shortest=True),
                RegularExpression.either(
                    RegularExpression.sequence(
                        Anchor.LINE_START,
                        Separator.SPACE_OR_TAB.zero_or_more(),
                        RegularExpression.backreference(group=DescriptionGroup.FENCE),
                    ),
                    RegularExpression.negative_lookahead(piece=Wildcard.ANY_CHARACTER),
                ),
            ),
            *CodeIndentation,
        ),
        Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.zero_or_more(),
    ).compiled()
    r"""
    A fenced code block, which an unclosed fence extends to the end, or one line of an
    indented code block.

    >>> pattern = DescriptionPattern.CODE_BLOCK.value
    >>> [found.group() for found in pattern.finditer("a\n```\nminor\n```\nb")]
    ['```\nminor\n```']
    >>> [found.group() for found in pattern.finditer("~~~text\nminor\n~~~\nb")]
    ['~~~text\nminor\n~~~']
    >>> [found.group() for found in pattern.finditer("a\n```\nminor\nb")]
    ['```\nminor\nb']
    >>> [found.group() for found in pattern.finditer("    four spaces\n\ta tab")]
    ['    four spaces', '\ta tab']
    >>> [found.group() for found in pattern.finditer("   three spaces")]
    []
    >>> [found.group() for found in pattern.finditer("run ``` within a line")]
    []
    """

    DECLARATION = RegularExpression.sequence(
        RegularExpression.either(
            Anchor.LINE_START,
            RegularExpression.sequence(CharacterSet.any_of(".!?"), Separator.SPACE),
            RegularExpression.sequence(
                ": ", RegularExpression.lookahead(piece="release: ")
            ),
        ),
        CharacterSet.any_of(Separator.SPACE_OR_TAB, "#*_+`-").zero_or_more(),
        RegularExpression.sequence(
            RegularExpression.either("release", "labelled", "label"),
            CharacterSet.any_of(Separator.SPACE, ":*_`").one_or_more(),
        ).repeated(minimum=0, maximum=2),
        RegularExpression.literal(text="a ").optional(),
        RegularExpression.literal(text=VersionPart.label_prefix).optional(),
        RegularExpression.either(*VersionPart).captured_as(
            group=DescriptionGroup.VERSION_PART
        ),
        RegularExpression.negative_lookahead(
            piece=RegularExpression.sequence(
                ", ", RegularExpression.either(*VersionPart)
            )
        ),
        RegularExpression.literal(text=" release").optional(),
        CharacterSet.any_of(Separator.SPACE, "*_`").zero_or_more(),
        RegularExpression.either(
            CharacterSet.any_of(".,:;()—–→"), "- ", Anchor.LINE_END
        ),
    ).compiled()
    """
    A sentence, in lower case, naming the version part or its label as the release.

    >>> pattern = DescriptionPattern.DECLARATION.value
    >>> pattern.search("**release:** `release:minor`, new flags.")["version_part"]
    'minor'
    >>> pattern.search("a flag is removed. a major release.")["version_part"]
    'major'
    >>> pattern.search("- label: patch")["version_part"]
    'patch'
    >>> pattern.search("minor changes to the wording.")
    >>> pattern.search("this is a major release.")
    >>> pattern.search("release: minor, major or patch.")
    """


@dataclass(frozen=True, kw_only=True)
class ReleaseDeclaration:
    """
    One place where a description declares the pull request's release.
    """

    version_part: VersionPart
    """
    The part of the version it declares.
    """

    line: str
    """
    The line it stands on, without the spaces around it.
    """


# %% the check


@dataclass(kw_only=True)
class ReleaseLabelMismatch(DataclassException):
    """
    A pull request whose label asks for another release than its description declares.
    """

    number: int
    """
    The pull request's number.
    """

    labelled_part: VersionPart
    """
    The part its labels ask a release to increment.
    """

    declaration: ReleaseDeclaration
    """
    The highest release its description declares.
    """

    def error_message(self) -> str:
        return (
            f"The labels of #{self.number} ask for a {self.labelled_part} release, but "
            f"its description declares a {self.declaration.version_part} one: "
            f"{self.declaration.line!r}"
        )

    def suggest_correction(self) -> str:
        return (
            "keep only the release label of the declared part, none for a patch, or "
            "correct the description; then run this check again"
        )


class DescribedPullRequest(LabelledPullRequest):
    """
    A pull request with the labels it carries and its description.
    """

    body: Annotated[str, AbsentAsEmpty()]
    """
    Its description, empty when it has none.
    """

    @property
    def declaration(self) -> ReleaseDeclaration | None:
        """
        :return: The highest release its description declares outside code blocks.
        """
        declarations = (
            ReleaseDeclaration(
                version_part=VersionPart(found[DescriptionGroup.VERSION_PART]),
                line=line.strip(),
            )
            for line in DescriptionPattern.CODE_BLOCK.value.sub(
                "", self.body
            ).splitlines()
            for found in DescriptionPattern.DECLARATION.value.finditer(line.lower())
        )
        return max(
            declarations,
            key=lambda declaration: declaration.version_part.significance,
            default=None,
        )

    @property
    def mismatch(self) -> ReleaseLabelMismatch | None:
        """
        :return: How the label and the description disagree, ``None`` when they agree
            or the description declares no release.
        """
        declaration = self.declaration
        if declaration is None or declaration.version_part is self.part:
            return None
        return ReleaseLabelMismatch(
            number=self.number, labelled_part=self.part, declaration=declaration
        )


# %% the command line

app = App(help=__doc__)
"""
The command checking one pull request.
"""


@app.default
def check(number: int, *, repository: RepositoryArgument) -> None:
    """
    Fail when a pull request's label asks for another release than its description.

    :param number: The pull request's number.
    :param repository: The repository it is opened on, as ``owner/name``.
    """
    mismatch = DescribedPullRequest.from_json(
        data=GitHubRestClient().get(path=repository.pull_request_path(number=number))
    ).mismatch
    if mismatch is not None:
        sys.exit(str(mismatch))


if __name__ == "__main__":
    app()
