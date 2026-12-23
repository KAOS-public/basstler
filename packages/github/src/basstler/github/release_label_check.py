"""
The check that a pull request's label asks for the release its description declares.

Usage:
    python -m basstler.github.release_label_check pull-request <number>
        --repository <owner/name>
    python -m basstler.github.release_label_check merged --repository <owner/name>
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, StrEnum
from typing import Annotated

from cyclopts import App
from krrood.exceptions import DataclassException

from basstler.exit_codes import ExitCode
from basstler.github.client import GitHubReader, GitHubRestClient
from basstler.github.pull_request_description import PullRequestDescription
from basstler.github.release_version import LabelledPullRequest, VersionPart
from basstler.github.repository import HasRepository
from basstler.github.repository_access import PullRequestListState
from basstler.github.repository_option import RepositoryArgument
from basstler.github.web_url import AbsentAsEmpty
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    CharacterSet,
    RegularExpression,
    Separator,
)
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""


class ReleaseLabelExitCode(ExitCode):
    """
    How a command ended, as its caller reads it.
    """

    SUCCESS = 0
    """
    Every label read asks for the release its description declares, if any.
    """

    MISMATCH = 1
    """
    A label asks for another release than its description declares.
    """


# %% the wording that declares a release


class Subject(StrEnum):
    """
    What a declaration may say it is about, before the release itself.
    """

    RELEASE = "release"
    """
    The release, as in ``Release: minor``, or with a word after it, as in
    ``Release label: minor``.
    """

    LABEL = "label"
    """
    The label, as in ``Label: release:minor``.
    """

    LABELLED = "labelled"
    """
    The label the pull request has.
    """

    THIS_IS = "this is"
    """
    The pull request, as in ``This is a patch.``.
    """

    PULL_REQUEST_IS = "this PR is"
    """
    The pull request, named.
    """

    PULL_REQUEST_RELEASES = "this PR releases as"
    """
    The release the pull request becomes.
    """


class WithoutReleaseLabel(StrEnum):
    """
    The ways to say that a pull request carries no release label.
    """

    NO_LABEL = "no label"
    """
    It has no label.
    """

    NO_RELEASE_LABEL = "no release label"
    """
    It has no label choosing the release, but may have others.
    """

    NO_LABEL_PREFIX = "no `release:` label"
    """
    It has none of the release labels, named by what they start with.
    """

    NO_LABEL_PATTERN = "no `release:*` label"
    """
    It has none of the release labels, named by a pattern matching them all.
    """

    UNLABELLED = "unlabelled"
    """
    It is not labelled.
    """

    UNLABELED = "unlabeled"
    """
    :attr:`UNLABELLED` in American spelling.
    """


class WordAfterPart(StrEnum):
    """
    The words that may follow a version part standing for the whole release, unlike the
    noun in ``minor changes``.
    """

    RELEASE = "release"
    """
    The noun the part describes.
    """

    BUMP = "bump"
    """
    The increment of that part.
    """

    BECAUSE = "because"
    """
    Starts the reason.
    """

    SINCE = "since"
    """
    Starts the reason.
    """


class DeclarationGroup(StrEnum):
    """
    The named parts of a declaration.
    """

    PART = "part"
    """
    The version part it names.
    """


@dataclass(frozen=True, kw_only=True)
class DeclarationGrammar:
    """
    The pieces a sentence declaring a release is built from.
    """

    markup: RegularExpression = CharacterSet.any_of(
        Separator.SPACE_OR_TAB, "#*_+`-"
    ).zero_or_more()
    """
    Spaces and the Markdown of a heading, a list item, emphasis or inline code.
    """

    sentence_start: RegularExpression = RegularExpression.either(
        Anchor.LINE_START,
        RegularExpression.sequence(CharacterSet.any_of(".!?"), Separator.SPACE),
    )
    """
    Where a sentence begins.
    """

    @property
    def subject(self) -> RegularExpression:
        """
        :return: What the declaration is about, with the colon or the line break that
            may follow it.
        """
        further_word = RegularExpression.sequence(
            Separator.SPACE, CharacterClass.WORD_CHARACTER.one_or_more()
        )
        return RegularExpression.sequence(
            RegularExpression.either(
                *Subject,
                RegularExpression.sequence(Subject.RELEASE, further_word),
            ),
            self.markup,
            RegularExpression.literal(text=":").optional(),
            RegularExpression.either(
                Separator.WHITESPACE, CharacterSet.any_of("*_`")
            ).one_or_more(),
        )

    @property
    def ending(self) -> RegularExpression:
        """
        :return: What follows a release that is declared rather than mentioned.
        """
        return RegularExpression.sequence(
            Anchor.WORD_BOUNDARY,
            self.markup,
            RegularExpression.either(
                CharacterSet.any_of(".,:;()—–→"),
                Anchor.LINE_END,
                RegularExpression.lookbehind(piece=" - "),
                RegularExpression.sequence(
                    RegularExpression.either(*WordAfterPart), Anchor.WORD_BOUNDARY
                ),
            ),
        )

    @property
    def named_part(self) -> RegularExpression:
        """
        :return: A sentence naming the version part, or its label, as the release.
        """
        part = RegularExpression.either(*VersionPart)
        another_part = RegularExpression.sequence(", ", part)
        return RegularExpression.sequence(
            self.sentence_start,
            self.markup,
            self.subject.repeated(minimum=0, maximum=2),
            RegularExpression.sequence("a ", self.markup).optional(),
            RegularExpression.literal(text=VersionPart.label_prefix).optional(),
            part.captured_as(group=DeclarationGroup.PART),
            RegularExpression.negative_lookahead(piece=another_part),
            self.ending,
        ).case_insensitive()

    @property
    def without_label(self) -> RegularExpression:
        """
        :return: A clause saying that there is no release label.
        """
        same_sentence = CharacterSet.any_except(".", Separator.LINE_BREAK)
        then_a_patch = RegularExpression.sequence(
            same_sentence.zero_or_more(),
            Anchor.WORD_BOUNDARY,
            VersionPart.PATCH,
            Anchor.WORD_BOUNDARY,
        )
        no_label = RegularExpression.sequence(
            self.subject.optional(), RegularExpression.either(*WithoutReleaseLabel)
        )
        none_as_the_release = RegularExpression.sequence(self.subject, "none")
        return RegularExpression.sequence(
            RegularExpression.either(self.sentence_start, ", "),
            self.markup,
            RegularExpression.either(no_label, none_as_the_release),
            RegularExpression.either(self.ending, then_a_patch),
        ).case_insensitive()


class DeclarationPattern(Enum):
    """
    What declares a pull request's release in its description.
    """

    NAMED_PART = DeclarationGrammar().named_part.compiled()
    """
    The version part, or its label, named as the release.

    >>> pattern = DeclarationPattern.NAMED_PART.value
    >>> [found["part"] for found in pattern.finditer("**Release:** minor, new flags.")]
    ['minor']
    >>> pattern.search("Minor changes to the wording.")
    """

    WITHOUT_LABEL = DeclarationGrammar().without_label.compiled()
    """
    That there is no release label, which releases a patch.

    >>> pattern = DeclarationPattern.WITHOUT_LABEL.value
    >>> bool(pattern.search("No label: a bug fix."))
    True
    >>> pattern.search("No label is shown on the button.")
    """


# %% the release a description declares


@dataclass(frozen=True, kw_only=True)
class ReleaseDeclaration:
    """
    One place where a description declares the pull request's release.
    """

    part: VersionPart
    """
    The part of the version it declares.
    """

    line: str
    """
    The line it ends on, as written.
    """


@dataclass(frozen=True, kw_only=True)
class ReleaseDescription(PullRequestDescription):
    """
    A pull request's description, read for the release it declares.
    """

    @property
    def declarations(self) -> tuple[ReleaseDeclaration, ...]:
        """
        :return: Every declaration, those naming a part first.
        """
        text = "\n".join(self.text.splitlines())
        named = DeclarationPattern.NAMED_PART.value.finditer(text)
        without_label = DeclarationPattern.WITHOUT_LABEL.value.finditer(text)
        return (
            *(
                ReleaseDeclaration(
                    part=VersionPart(found[DeclarationGroup.PART].lower()),
                    line=self.line_at(text=text, position=found.end()),
                )
                for found in named
            ),
            *(
                ReleaseDeclaration(
                    part=VersionPart.PATCH,
                    line=self.line_at(text=text, position=found.end()),
                )
                for found in without_label
            ),
        )

    @staticmethod
    def line_at(*, text: str, position: int) -> str:
        """
        :param text: The description, its lines ended alike.
        :param position: A position in it.
        :return: The line holding it, without the spaces around it.
        """
        before, after = text[:position], text[position:]
        return f"{before.rpartition('\n')[2]}{after.partition('\n')[0]}".strip()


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
    The part its labels ask a release to increment, the patch without a release label.
    """

    declarations: tuple[ReleaseDeclaration, ...]
    """
    What its description declares.
    """

    def error_message(self) -> str:
        declared = "; ".join(
            f"{declaration.part} ({declaration.line!r})"
            for declaration in self.declarations
        )
        label = (
            "has no release label, which releases a patch"
            if self.labelled_part is VersionPart.PATCH
            else f"is labelled {self.labelled_part.label}"
        )
        return f"#{self.number} {label}, but its description declares: {declared}"

    def suggest_correction(self) -> str:
        parts = {declaration.part for declaration in self.declarations}
        if len(parts) > 1:
            return "declare one release in the description, and label it so"
        (part,) = parts
        if part is VersionPart.PATCH:
            return (
                f"remove the label {self.labelled_part.label}, or correct the "
                "description if the label is right"
            )
        return (
            f"add the label {part.label} in place of any other release label, or "
            "correct the description if the label is right"
        )


class DescribedPullRequest(LabelledPullRequest):
    """
    A pull request with the labels it carries and its description.
    """

    body: Annotated[str, AbsentAsEmpty()]
    """
    Its description, empty when it has none.
    """

    merged_at: str | None
    """
    When it merged, as an ISO 8601 timestamp, ``None`` unless it did.
    """

    @property
    def mismatch(self) -> ReleaseLabelMismatch | None:
        """
        :return: How the label and the description disagree, ``None`` when they agree
            or the description declares no release.
        """
        declarations = ReleaseDescription(text=self.body).declarations
        if all(declaration.part is self.part for declaration in declarations):
            return None
        return ReleaseLabelMismatch(
            number=self.number, labelled_part=self.part, declarations=declarations
        )


@dataclass(frozen=True, kw_only=True)
class ReleaseLabelCheck(HasRepository):
    """
    Compares the labels of a repository's pull requests with their descriptions.
    """

    github: GitHubReader
    """
    What reads the pull requests.
    """

    def pull_request(self, *, number: int) -> DescribedPullRequest:
        """
        :param number: A pull request's number.
        :return: The pull request, as it is now.
        """
        return DescribedPullRequest.from_json(
            data=self.github.get(path=self.repository.pull_request_path(number=number))
        )

    def merged_pull_requests(self) -> tuple[DescribedPullRequest, ...]:
        """
        :return: Every merged pull request, by number.
        """
        listed = (
            DescribedPullRequest.from_json(data=entry)
            for entry in self.github.get_entries(
                path=PullRequestListState.CLOSED.path_on(repository=self.repository)
            )
        )
        merged = (pull for pull in listed if pull.merged_at is not None)
        return tuple(sorted(merged, key=lambda pull: pull.number))


# %% the command line

app = App(help=__doc__)
"""
The commands checking one pull request, and every merged one.
"""


@app.command
def pull_request(
    number: int, *, repository: RepositoryArgument
) -> ReleaseLabelExitCode:
    """
    Check that a pull request's label asks for the release its description declares.

    :param number: The pull request's number.
    :param repository: The repository it is opened on, as ``owner/name``.
    """
    check = ReleaseLabelCheck(repository=repository, github=GitHubRestClient())
    mismatch = check.pull_request(number=number).mismatch
    if mismatch is None:
        return ReleaseLabelExitCode.SUCCESS
    logger.error(str(mismatch))
    return ReleaseLabelExitCode.MISMATCH


@app.command
def merged(*, repository: RepositoryArgument) -> ReleaseLabelExitCode:
    """
    List every merged pull request whose label and description disagree.

    :param repository: The repository, as ``owner/name``.
    """
    check = ReleaseLabelCheck(repository=repository, github=GitHubRestClient())
    pulls = check.merged_pull_requests()
    mismatches = [pull.mismatch for pull in pulls if pull.mismatch is not None]
    for mismatch in mismatches:
        logger.error(str(mismatch))
    logger.info(f"{len(mismatches)} of {len(pulls)} merged pull requests disagree.")
    return ReleaseLabelExitCode.MISMATCH if mismatches else ReleaseLabelExitCode.SUCCESS


if __name__ == "__main__":
    app()
