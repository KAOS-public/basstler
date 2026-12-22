"""
The failures of learning from the owner's comments and judging with what was learned.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from krrood.exceptions import DataclassException

from basstler.class_property import classproperty
from basstler.exceptions import ExternalCallFailed
from basstler.exit_codes import CommandFailure, ExitCode
from basstler.github.repository import PullRequestReference, Repository

# %% exit statuses


class JudgeExitCode(ExitCode):
    """
    What a ``basstler judge`` command's exit status means.
    """

    SUCCESS = 0
    """
    The command did what it was asked.
    """

    REFUSED = 1
    """
    Something learned would have been kept where it may not be.
    """

    MISSING = 3
    """
    The store does not hold what was asked for.
    """

    NO_ANSWER = 4
    """
    The model gave no usable answer, and nothing was saved.
    """


# %% where what was learned may be kept


@dataclass
class StoreInsideRepositoryError(CommandFailure, DataclassException, ValueError):
    """
    Raised when the judge's store would be kept inside a clone, where a commit could
    publish it.
    """

    @classproperty
    def exit_code(cls) -> JudgeExitCode:
        """:return: The status this kind of error ends a command with."""
        return JudgeExitCode.REFUSED

    directory: Path
    """
    Where the store would be.
    """

    clone: Path
    """
    The clone holding that directory.
    """

    def error_message(self) -> str:
        return f"The judge's store {self.directory} is inside the clone {self.clone}."

    def suggest_correction(self) -> str:
        return "Name a directory outside every clone."


@dataclass
class EvidenceOfAnotherRepositoryError(CommandFailure, DataclassException, ValueError):
    """
    Raised when a repository's set would keep an entry learned in another repository.
    """

    @classproperty
    def exit_code(cls) -> JudgeExitCode:
        """:return: The status this kind of error ends a command with."""
        return JudgeExitCode.REFUSED

    entry_name: str
    """
    The entry's name.
    """

    evidence_repository: Repository
    """
    The repository its evidence comes from.
    """
    set_repository: Repository
    """
    The repository whose set was asked to keep it.
    """

    def error_message(self) -> str:
        return (
            f"The entry {self.entry_name!r} was learned in "
            f"{self.evidence_repository.full_name}, so the set of "
            f"{self.set_repository.full_name} may not keep it."
        )

    def suggest_correction(self) -> str:
        return (
            f"Keep it in the set of {self.evidence_repository.full_name}, or confirm "
            "it as general."
        )


@dataclass
class UnknownProposalError(CommandFailure, DataclassException, LookupError):
    """
    Raised when a repository's set keeps no proposal of the name asked for.
    """

    @classproperty
    def exit_code(cls) -> JudgeExitCode:
        """:return: The status this kind of error ends a command with."""
        return JudgeExitCode.MISSING

    name: str
    """
    The name asked for.
    """

    known: tuple[str, ...]
    """
    The names of the proposals it keeps.
    """

    def error_message(self) -> str:
        return f"No proposal is named {self.name!r}."

    def suggest_correction(self) -> str:
        return f"Name one of: {', '.join(self.known)}."


# %% what is missing


@dataclass
class NothingLearnedError(CommandFailure, DataclassException, LookupError):
    """
    Raised when a pull request is judged for a repository with no criteria.
    """

    @classproperty
    def exit_code(cls) -> JudgeExitCode:
        """:return: The status this kind of error ends a command with."""
        return JudgeExitCode.MISSING

    repository: Repository
    """
    The repository judged.
    """

    store: Path
    """
    The store read.
    """

    def error_message(self) -> str:
        return (
            f"{self.store} holds no confirmed criterion for "
            f"{self.repository.full_name}."
        )

    def suggest_correction(self) -> str:
        return (
            "Confirm a proposed criterion, name one to judge by unconfirmed, or run "
            "the learn command first."
        )


@dataclass
class NotJudgedError(CommandFailure, DataclassException, LookupError):
    """
    Raised when a pull request's review is compared with a judgement never made.
    """

    @classproperty
    def exit_code(cls) -> JudgeExitCode:
        """:return: The status this kind of error ends a command with."""
        return JudgeExitCode.MISSING

    pull_request: PullRequestReference
    """
    The pull request.
    """

    def error_message(self) -> str:
        return f"The store holds no judgement of {self.pull_request.url}."

    def suggest_correction(self) -> str:
        return "Judge the pull request before the owner reviews it."


@dataclass
class NotReviewedError(CommandFailure, DataclassException, LookupError):
    """
    Raised when a judgement is compared with a review the owner has not made.
    """

    @classproperty
    def exit_code(cls) -> JudgeExitCode:
        """:return: The status this kind of error ends a command with."""
        return JudgeExitCode.MISSING

    pull_request: PullRequestReference
    """
    The pull request.
    """

    def error_message(self) -> str:
        return f"The owner has written nothing on {self.pull_request.url} yet."

    def suggest_correction(self) -> str:
        return "Compare once the owner has reviewed it."


# %% a model's answer


@dataclass
class ModelCallFailedError(CommandFailure, ExternalCallFailed):
    """
    Raised when Claude Code gives no answer of the shape asked for.
    """

    @classproperty
    def exit_code(cls) -> JudgeExitCode:
        """:return: The status this kind of error ends a command with."""
        return JudgeExitCode.NO_ANSWER

    @property
    def call(self) -> str:
        """:return: What was called."""
        return "the headless Claude Code call"


@dataclass
class UnknownAnswerReferenceError(CommandFailure, DataclassException, ValueError):
    """
    Raised when a model's answer refers to something it was not shown.
    """

    @classproperty
    def exit_code(cls) -> JudgeExitCode:
        """:return: The status this kind of error ends a command with."""
        return JudgeExitCode.NO_ANSWER

    reference: str
    """
    What the answer refers to.
    """

    kind: str
    """
    The kind of thing it should have been.
    """

    def error_message(self) -> str:
        return (
            f"The model's answer names the {self.kind} {self.reference!r}, which it "
            "was not shown."
        )

    def suggest_correction(self) -> str:
        return "Run the command again; nothing was saved."
