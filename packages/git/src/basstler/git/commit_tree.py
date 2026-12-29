"""
Reading and searching the files of one commit.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.regular_expression import CharacterRange, CharacterSet
from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner
from basstler.git_vocabulary.option import GitOption
from basstler.git.commit import GitCommit

# %% the files


@dataclass(frozen=True, kw_only=True)
class CommittedFile:
    """
    One file as a commit holds it.
    """

    content: bytes
    """
    The file's bytes.
    """

    is_executable: bool
    """
    Whether the commit holds the file as executable.
    """


# %% the words searched for


class SearchedWordPattern(Enum):
    """
    The searched strings one search finds together.
    """

    SINGLE_WORD = (
        CharacterSet.any_of(CharacterRange.ASCII_ALPHANUMERIC, "_")
        .one_or_more()
        .compiled()
    )
    """
    Matches a run of the characters ``git grep --word-regexp`` counts as part of a word:
    whole-word matches of two such runs never overlap, so a search for their alternation
    finds each a search for it alone finds.

    >>> SearchedWordPattern.SINGLE_WORD.value.fullmatch("old_name") is not None
    True
    >>> SearchedWordPattern.SINGLE_WORD.value.fullmatch("package.old_name") is None
    True
    """


# %% the search


class GitGrepExitCode(ExitCode):
    """
    What ``git grep`` exits with.
    """

    SUCCESS = 0
    """
    At least one line matched.
    """

    NO_MATCH = 1
    """
    Nothing matched.
    """


@dataclass(frozen=True, kw_only=True)
class CommitTree:
    """
    The files of one commit, searched for words and paths.
    """

    git: GitCommandRunner
    """
    The checkout holding the commit.
    """

    commit: GitCommit
    """
    The commit searched.
    """

    @cached_property
    def file_paths(self) -> frozenset[PurePosixPath]:
        """
        The path of every file of the commit, from its root.

        :raises GitCommandFailed: If listing the files fails.
        """
        return frozenset(self.git.paths_at(revision=self.commit))

    @cached_property
    def path_names(self) -> frozenset[str]:
        """
        The name of every directory and the stem of every file in the commit.

        :raises GitCommandFailed: If listing the files fails.
        """
        return frozenset(
            name for path in self.file_paths for name in (*path.parent.parts, path.stem)
        )

    def mentions(self, *, word: str) -> bool:
        """
        :param word: A name or any other fixed string.
        :return: Whether any file of the commit holds it as a whole word, or one of
            :attr:`path_names` is it.
        :raises GitCommandFailed: If the search itself fails.
        """
        if word in self.path_names:
            return True
        search = self.git.attempt(
            GitSubcommand.GREP,
            GitOption.QUIET,
            GitOption.WHOLE_WORDS,
            GitOption.FIXED_STRINGS,
            GitOption.PATTERN,
            word,
            str(self.commit),
        )
        if search.exit_status == GitGrepExitCode.NO_MATCH:
            return False
        return search.raise_if_failed().succeeded

    def mentioned_words(self, *, words: frozenset[str]) -> frozenset[str]:
        """
        :param words: Names or any other fixed strings.
        :return: Those of *words* the commit holds, as :meth:`mentions` decides each.
        :raises GitCommandFailed: If a search itself fails.
        """
        named_by_path = words & self.path_names
        searched = words - named_by_path
        single_word = SearchedWordPattern.SINGLE_WORD.value
        identifiers = frozenset(
            word for word in searched if single_word.fullmatch(word)
        )
        found = named_by_path | {
            word for word in searched - identifiers if self.mentions(word=word)
        }
        if not identifiers:
            return found
        search = self.git.attempt(
            GitSubcommand.GREP,
            GitOption.ONLY_MATCHING,
            GitOption.NO_FILE_NAMES,
            GitOption.WHOLE_WORDS,
            GitOption.EXTENDED_REGULAR_EXPRESSION,
            GitOption.PATTERN_FILE,
            GitOption.STANDARD_INPUT,
            str(self.commit),
            standard_input=f"{'|'.join(sorted(identifiers))}\n",
        )
        if search.exit_status == GitGrepExitCode.NO_MATCH:
            return found
        return found | (
            identifiers & frozenset(search.raise_if_failed().output.splitlines())
        )

    def holds(self, *, path: PurePosixPath) -> bool:
        """
        :param path: A path from the commit's root.
        :return: Whether the commit has a file there.
        """
        return path in self.file_paths

    @cached_property
    def committed_files(self) -> dict[PurePosixPath, CommittedFile]:
        """
        Every file of the commit, by its path from the commit's root; a submodule is
        left out.

        :raises GitCommandFailed: If git cannot list or read the commit.
        """
        executable_paths = self.git.executable_paths(revision=self.commit)
        contents = {
            path: self.git.object_stream.content(name=f"{self.commit}:{path}")
            for path in sorted(self.file_paths)
        }
        return {
            path: CommittedFile(content=content, is_executable=path in executable_paths)
            for path, content in contents.items()
            if content is not None
        }
