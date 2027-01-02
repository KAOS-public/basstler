"""
The files changed between two commits, by how many lines and in both their versions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from io import StringIO
from pathlib import PurePosixPath

from basstler.git.base_and_head import BaseAndHead
from basstler.git_option import GitOption
from basstler.git.commands import GitCommandRunner, GitOutputMarker
from basstler.git.commit import GitCommit
from basstler.git.commit_tree import CommitTree
from basstler.git_subcommand import GitSubcommand
from basstler.old_and_new import OldAndNew
from basstler.text_file import UTF_8

# %% one file's change


@dataclass(frozen=True, kw_only=True)
class FileChange:
    """
    One file changed between two commits, and by how many lines.
    """

    paths: OldAndNew[PurePosixPath]
    """
    Where the file is in the base commit and in the head commit, the same where the
    change does not move it, as when it adds or deletes the file.
    """

    insertions: int = 0
    """
    Lines added, zero for a binary file.
    """

    deletions: int = 0
    """
    Lines removed, zero for a binary file.
    """

    is_binary: bool = False
    """
    Whether git compares the file as binary, which leaves its lines uncounted.
    """

    @property
    def path(self) -> PurePosixPath:
        """
        Where the file is in the head commit, or was in the base commit when it is
        deleted.
        """
        return self.paths.new

    @property
    def is_moved(self) -> bool:
        """
        Whether the change moves the file.
        """
        return self.paths.old != self.paths.new

    @property
    def changed_lines(self) -> int:
        """
        Lines added and removed together.
        """
        return self.insertions + self.deletions


@dataclass(frozen=True, kw_only=True)
class FileVersions(FileChange):
    """
    A file's change, with the file's text in both commits.
    """

    texts: BaseAndHead[str | None] = field(
        default_factory=lambda: BaseAndHead(base=None, head=None)
    )
    """
    The file's content in each commit, ``None`` where the commit has no such file or it
    is binary or not UTF-8.
    """

    @staticmethod
    def decoded_text(*, content: bytes) -> str | None:
        """
        :param content: A file's bytes.
        :return: The text a version of the file holds for them, ``None`` when they are
            not UTF-8.
        """
        text = content.decode(UTF_8, errors="ignore")
        if text.encode(UTF_8) != content:
            return None
        return StringIO(text, newline=None).getvalue().removesuffix("\n")


# %% the changed files


@dataclass(frozen=True, kw_only=True)
class CommitRange:
    """
    The change from a base commit to a head commit.
    """

    git: GitCommandRunner
    """
    The checkout holding both commits.
    """

    end_commits: BaseAndHead[GitCommit]
    """
    The commit the change starts from and the one it ends at.
    """

    @cached_property
    def trees(self) -> BaseAndHead[CommitTree]:
        """
        The files of each of :attr:`end_commits`.
        """
        return self.end_commits.apply_to_each(
            function=lambda commit: CommitTree(git=self.git, commit=commit)
        )

    def file_changes(self) -> tuple[FileChange, ...]:
        """
        :return: Every file the range changes, in the order git lists them.
        """
        listing = iter(
            self.git.run(
                GitSubcommand.DIFF,
                GitOption.NUMSTAT,
                GitOption.NUL_TERMINATED,
                GitOption.FIND_RENAMES,
                str(self.end_commits.base),
                str(self.end_commits.head),
            ).split(GitOutputMarker.PATH_TERMINATOR)
        )
        changes: list[FileChange] = []
        for entry in listing:
            if not entry:
                continue
            insertions, deletions, unmoved_path = entry.split(
                GitOutputMarker.FIELD_SEPARATOR, 2
            )
            paths = (
                OldAndNew.from_unchanged(side=unmoved_path)
                if unmoved_path
                else OldAndNew(old=next(listing), new=next(listing))
            )
            is_binary = insertions == GitOutputMarker.UNCOUNTED_LINES
            changes.append(
                FileChange(
                    paths=paths.apply_to_each(function=PurePosixPath),
                    insertions=0 if is_binary else int(insertions),
                    deletions=0 if is_binary else int(deletions),
                    is_binary=is_binary,
                )
            )
        return tuple(changes)

    def edited_lines(self, *, path: PurePosixPath) -> tuple[str, ...]:
        """
        :param path: A file's path in both commits.
        :return: The lines the range removes from and adds to the file, each behind its
            ``-`` or ``+``, in diff order and without line numbers or context.
        """
        diff = self.git.run(
            GitSubcommand.DIFF,
            GitOption.NO_CONTEXT,
            GitOption.NO_COLOR,
            GitOption.NO_EXTERNAL_DIFF,
            str(self.end_commits.base),
            str(self.end_commits.head),
            GitOption.END_OF_OPTIONS,
            str(path),
        )
        lines = diff.splitlines()
        first_hunk = next(
            (
                number
                for number, line in enumerate(lines)
                if line.startswith(GitOutputMarker.HUNK_HEADER)
            ),
            len(lines),
        )
        return tuple(
            line
            for line in lines[first_hunk:]
            if not line.startswith(GitOutputMarker.HUNK_HEADER)
        )

    def file_versions(
        self, *, paths: frozenset[PurePosixPath] | None = None
    ) -> tuple[FileVersions, ...]:
        """
        :param paths: The head paths of the files to read, every changed file when
            ``None``.
        :return: Those files the range changes, with their texts read where they
            are UTF-8.
        """
        return tuple(
            FileVersions(**vars(change), texts=self.texts_of(change=change))
            for change in self.file_changes()
            if paths is None or change.path in paths
        )

    def texts_of(self, *, change: FileChange) -> BaseAndHead[str | None]:
        """
        :param change: A file the range changes.
        :return: The file's text in each commit, ``None`` in both for a binary file.
        """
        if change.is_binary:
            return BaseAndHead(base=None, head=None)
        return BaseAndHead(
            base=self.utf_8_text(commit=self.end_commits.base, path=change.paths.old),
            head=self.utf_8_text(commit=self.end_commits.head, path=change.paths.new),
        )

    def utf_8_text(self, *, commit: GitCommit, path: PurePosixPath) -> str | None:
        """
        :param commit: The commit to read from.
        :param path: The file's path from the commit's root.
        :return: The file's text, ``None`` when the commit has no such file or the file
            is not UTF-8.
        """
        content = self.git.object_stream.content(name=f"{commit}:{path.as_posix()}")
        if content is None:
            return None
        return FileVersions.decoded_text(content=content)
