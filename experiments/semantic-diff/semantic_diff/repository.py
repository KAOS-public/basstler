"""
Asking git what the files of the two commits mention.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

from basstler.git.command_options import GitOption
from basstler.git.commit_range import CommitRange
from basstler.git.commit_tree import CommitTree, GitGrepExitCode

from semantic_diff.action import Repository

ALL_PATTERNS = "--all-match"
"""
The option of ``git grep`` that only reports files holding every pattern.
"""


@dataclass(frozen=True)
class CommittedRepository(Repository):
    """
    The repository as git holds it at both commits.
    """

    commits: CommitRange
    """
    The two commits.
    """

    @cached_property
    def answers(self) -> dict[tuple[str, str], bool]:
        """
        What was asked so far, by commit and text.
        """
        return {}

    def mentions_before(self, text: str) -> bool:
        return self.mentions(self.commits.base_tree, text)

    def mentions_after(self, text: str) -> bool:
        return self.mentions(self.commits.head_tree, text)

    def mentions(self, tree: CommitTree, text: str) -> bool:
        """
        :param tree: The files of one commit.
        :param text: A word, or several joined by signs.
        :return: Whether a file of it holds the text as whole words.
        """
        key = (tree.commit, text)
        if key not in self.answers:
            self.answers[key] = tree.mentions(text)
        return self.answers[key]

    def mentions_together_after(self, texts: tuple[str, ...]) -> bool:
        commit = self.commits.head_commit
        patterns = [part for text in texts for part in (GitOption.PATTERN, text)]
        search = self.commits.git.attempt(
            "grep",
            GitOption.QUIET,
            GitOption.WHOLE_WORDS,
            GitOption.FIXED_STRINGS,
            ALL_PATTERNS,
            *patterns,
            commit,
        )
        if search.exit_status == GitGrepExitCode.NO_MATCH:
            return False
        return search.raise_if_failed().succeeded

    def holds_before(self, text: str) -> bool:
        commit = self.commits.base_commit
        search = self.commits.git.attempt(
            "grep",
            GitOption.QUIET,
            GitOption.FIXED_STRINGS,
            GitOption.PATTERN,
            text,
            commit,
        )
        if search.exit_status == GitGrepExitCode.NO_MATCH:
            return False
        return search.raise_if_failed().succeeded
