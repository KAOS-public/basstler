"""
Branch names and CLAUDE.local.md sections the personal-notes suites share.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path, PurePosixPath

from basstler.regular_expression import (
    CharacterSet,
    HtmlComment,
    RegularExpression,
    Separator,
    Wildcard,
)
from basstler.shell_configuration import PersonalNotesSetting


class ScratchBranch(StrEnum):
    """
    The branches a scratch repository is given besides a stack's own.
    """

    PERSONAL_NOTES = PersonalNotesSetting.BRANCH.default
    """
    The personal-notes branch name the hooks resolve to by default.
    """

    WORK = "some-work-branch"
    """
    The throwaway branch a scratch repository is left checked out on.
    """

    INITIAL = "master"
    """
    The branch a scratch repository starts on, git's own default, named so a machine
    whose git defaults to another, as Git for Windows does, starts on it too.
    """


class SectionGroup(StrEnum):
    """
    The part of a marked section read back from its match.
    """

    CONTENT = "content"
    """
    What lies between the section's markers.
    """


class ClaudeLocalSection(StrEnum):
    """
    The marked sections the shell hooks write into, and read back out of,
    :attr:`PersonalNotesPath.LOCAL_INSTRUCTIONS`.
    """

    SESSION_RULES = "SESSION-RULES"
    """
    The rules every session using basstler's skills follows.
    """

    PERSONAL_NOTES = "PERSONAL-NOTES"
    """
    The personal notes, as loaded from the notes branch.
    """

    PULL_REQUEST_PROGRESS = "PR-PROGRESS"
    """
    The current branch's pull request progress notes.
    """

    PLAN_ITEM = "PLAN-ITEM"
    """
    The plan item the current branch is tracked by.
    """

    PLAN_MANIFEST = "PLAN-MANIFEST"
    """
    A plan's manifest, as edited for :file:`save-plan.sh`.
    """

    PLAN_ROADMAP = "PLAN-ROADMAP"
    """
    A plan's roadmap, as edited for :file:`save-plan.sh`.
    """

    def around(self, *, content: str, label: str | None = None) -> str:
        """
        :param content: The section's content, ending in a newline.
        :param label: What the opening marker names after its colon, if anything.
        :return: *content* between this section's markers.
        """
        opening = self if label is None else f"{self}: {label}"
        return (
            f"{self.comment(text='BEGIN-' + opening)}\n"
            f"{content}{self.comment(text='END-' + self)}\n"
        )

    @staticmethod
    def comment(*, text: str) -> str:
        """
        :param text: What the comment says.
        :return: The HTML comment saying it.
        """
        return f"<!-- {text} -->"

    def within(self, *, text: str) -> str:
        """
        :param text: A document holding this section once.
        :return: The section's content, without its markers.
        """
        label = RegularExpression.sequence(
            ": ",
            CharacterSet.any_except(">").zero_or_more(),
        )
        pattern = RegularExpression.sequence(
            HtmlComment(f" BEGIN-{self}", label.optional(), " "),
            Separator.LINE_BREAK,
            Wildcard.ANY_CHARACTER.zero_or_more(shortest=True).captured_as(
                group=SectionGroup.CONTENT
            ),
            HtmlComment(f" END-{self} "),
        )
        return pattern.compiled().search(text)[SectionGroup.CONTENT]


class ProgressBranch(StrEnum):
    """
    The branches progress notes are kept for in the pruning suites, each standing for
    one state its pull request can be in.

    The ones with a pull request are those
    :attr:`DatasetLocation.PULL_REQUESTS_BY_BRANCH` records.
    """

    OPEN = "open-work"
    """
    Its pull request is open.
    """

    REOPENED = "reopened-work"
    """
    One pull request of it was closed, and a later one is open.
    """

    MERGED = "merged-work"
    """
    Its pull request merged.
    """

    UNOPENED = "unopened-work"
    """
    It has no pull request yet.
    """

    UNPUSHED = "claude/unpushed-work"
    """
    It has no pull request and is not on the remote yet.
    """


# %% what a pointer holds


class RepositoryAddressSample(StrEnum):
    """
    Addresses of repositories another computer serves.
    """

    URL = "https://notes.example/a-person/notes.git"
    """
    A URL.
    """

    UNENCRYPTED_URL = "http://notes.example/a-person/notes.git"
    """
    A URL without encryption.
    """

    GIT_URL = "git://notes.example/a-person/notes.git"
    """
    A URL of git's own protocol.
    """

    SSH_ADDRESS = "git@notes.example:a-person/notes.git"
    """
    An SSH address without a scheme.
    """

    NUMERIC_HOST = "ssh://git@[2001:db8::1]/a-person/notes.git"
    """
    A URL whose host is an IPv6 address, which holds two colons in a row.
    """


class AddressOfNoRepository(StrEnum):
    """
    Texts in a pointer that name no repository.
    """

    MISSING_REMOTE = "a-remote"
    """
    The name of a remote the clone lacks.
    """

    PATH_ON_A_DRIVE = "C:/a-person/notes.git"
    """
    A path on a drive of Windows.
    """

    OPTION = "--an-option=a-value"
    """
    An option of a git command.
    """

    HELPER = "a-helper::an-address"
    """
    A helper program of git and what it is given.
    """

    SEVERAL_LINES = "a-remote\nanother"
    """
    Text of more than one line.
    """

    SPACE_BEFORE_AN_ADDRESS = " https://notes.example/owner/project-notes"
    """
    An address in quotes that starts with a space.
    """

    NOTHING = ""
    """
    No text.
    """


KEPT_NOTES_PATH = PurePosixPath("a-directory/notes.git")
"""
Where a notes repository inside the project's directory is, from the project's root.
"""


class AddressOnThisComputer(StrEnum):
    """
    The forms of the address of a repository inside the project's directory.
    """

    RELATIVE_PATH = "{relative_path}"
    """
    Its path from the project's root.
    """

    DOTTED_PATH = "./{relative_path}"
    """
    That path, starting at the current directory.
    """

    PATH = "{path}"
    """
    Its whole path.
    """

    FILE_URL = "{file_url}"
    """
    Its whole path as a URL.
    """

    def in_project(self, *, project_root: Path, relative_path: PurePosixPath) -> str:
        """
        :param project_root: The project's root.
        :param relative_path: Where the repository is from there.
        :return: The repository's address in this form.
        """
        path = project_root / relative_path
        return self.format(
            relative_path=relative_path.as_posix(),
            path=path.as_posix(),
            file_url=path.as_uri(),
        )


class AddressOfTheProject(StrEnum):
    """
    Addresses of one repository.
    """

    URL = "https://notes.example/a-person/project"
    """
    Its URL.
    """

    URL_WITH_SUFFIX = "https://notes.example/a-person/project.git"
    """
    Its URL ending as a bare repository's directory does.
    """

    SSH_ADDRESS = "git@notes.example:a-person/project.git"
    """
    Its SSH address without a scheme.
    """

    SSH_URL = "ssh://git@notes.example:2222/A-Person/Project/"
    """
    Its SSH URL, with a port and other letter case.
    """


class AddressOfAnotherRepository(StrEnum):
    """
    Addresses that are not :class:`AddressOfTheProject`, though each ends as it does.
    """

    ANOTHER_HOST = "https://another.example/a-person/project"
    """
    A repository of that name on another host.
    """

    ANOTHER_GROUP = "https://notes.example/a-group/a-person/project"
    """
    A repository of that name inside a group on the same host.
    """

    PATH = "/srv/notes.example/a-person/project"
    """
    A path.
    """
