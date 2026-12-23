"""
What the files of a commit use that nothing in the commit declares.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.command_options import GitOption
from basstler.git.commands import GitOutputMarker, HasGitCommandRunner
from basstler.git.commit import GitCommit
from basstler.python_module import SEPARATOR
from basstler.python_source_file import INITIALIZER_STEM
from basstler.regular_expression import CharacterClass, CharacterSet, RegularExpression
from basstler.unstack.own_change import OwnChange
from basstler.unstack.python_uses import PythonUses, Use, UseKind

READ_SUFFIXES = frozenset(
    {".css", ".html", ".jinja", ".js", ".md", ".py", ".sh", ".toml", ".yaml", ".yml"}
)
"""
The suffixes of the files whose text is read.
"""

SAMPLE_DIRECTORY_NAME = "dataset"
"""
The directories whose files are samples, which need not parse and are used by nothing.
"""

IMPORT_ROOT_NAMES = frozenset({"src", "test_support", "tests"})
"""
The directories imports start in, the last of a path's counting.
"""

# %% one file of a commit


@dataclass(frozen=True, kw_only=True)
class SourceFile:
    """
    A file as one commit holds it.
    """

    path: PurePosixPath
    """
    Where it is, from the repository's root.
    """

    blob: str
    """
    The object hash of its content.
    """

    @property
    def is_read(self) -> bool:
        """
        Whether its text says what it uses.
        """
        return (
            self.path.suffix in READ_SUFFIXES
            and SAMPLE_DIRECTORY_NAME not in self.path.parts
        )

    @property
    def module_parts(self) -> tuple[str, ...]:
        """
        The parts of its dotted module name, a package's initializer left out.
        """
        parts = self.path.with_suffix("").parts
        starts = [
            position + 1
            for position, part in enumerate(parts[:-1])
            if part in IMPORT_ROOT_NAMES
        ]
        within = parts[starts[-1] :] if starts else parts
        return within[:-1] if within[-1] == INITIALIZER_STEM else within


@dataclass(frozen=True, kw_only=True)
class FileUses:
    """
    What one file declares and uses.
    """

    declared: frozenset[Use]
    """
    What it declares.
    """

    used: frozenset[Use]
    """
    What it uses.
    """

    base_names: dict[str, frozenset[str]]
    """
    The names of the base classes of each class it defines.
    """


@dataclass(frozen=True, kw_only=True)
class FileUsesReader(HasGitCommandRunner):
    """
    Reads files of any commit, each version once.
    """

    read_files: dict[SourceFile, FileUses] = field(default_factory=dict, compare=False)
    """
    The files read so far.
    """

    read_commits: dict[GitCommit, CommitUses] = field(
        default_factory=dict, compare=False
    )
    """
    The commits asked for so far.
    """

    def uses_of(self, *, commit: GitCommit) -> CommitUses:
        """
        :param commit: A commit.
        :return: What its files declare and use together.
        """
        return self.read_commits.setdefault(
            commit, CommitUses(commit=commit, reader=self)
        )

    def read(self, *, file: SourceFile) -> FileUses:
        """
        :param file: A file.
        :return: What it declares and uses.
        :raises SyntaxError: If it is a Python file that does not parse.
        """
        if file not in self.read_files:
            self.read_files[file] = self._parsed(file=file)
        return self.read_files[file]

    def brings(self, *, own_change: OwnChange, use: Use) -> bool:
        """
        :param own_change: What a pull request changes.
        :param use: Something used.
        :return: Whether the change declares it.
        """
        return self.uses_of(commit=own_change.head_commit).declares(
            use=use
        ) and not self.uses_of(commit=own_change.base_commit).declares(use=use)

    def _parsed(self, *, file: SourceFile) -> FileUses:
        """
        :param file: A file not read yet.
        :return: What it declares and uses.
        """
        text = self.git.run("cat-file", "blob", file.blob) if file.is_read else ""
        python = PythonUses(
            text=text if file.path.suffix == ".py" else "",
            module_name=SEPARATOR.join(file.module_parts),
        )
        parts = file.module_parts or ("",)
        return FileUses(
            declared=python.declared
            | {
                Use(kind=UseKind.FILE, identifier=file.path.name),
                Use(
                    kind=UseKind.MODULE_NAME,
                    owner=SEPARATOR.join(parts[:-1]),
                    identifier=parts[-1],
                ),
            },
            used=python.used
            | {
                Use(kind=UseKind.FILE, identifier=match)
                for match in self.file_name_pattern().compiled().findall(text)
            },
            base_names=python.base_names,
        )

    @staticmethod
    def file_name_pattern() -> RegularExpression:
        """
        >>> pattern = FileUsesReader.file_name_pattern().compiled()
        >>> pattern.findall("reads docs/plan-schema.md and stops.")
        ['plan-schema.md']

        :return: The pattern matching a file's name with its suffix.
        """
        name = CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-").one_or_more()
        return RegularExpression.sequence(
            name, ".", CharacterClass.WORD_CHARACTER.one_or_more()
        )


# %% a whole commit


@dataclass(frozen=True, kw_only=True)
class CommitUses:
    """
    What the files of one commit declare and use together.
    """

    commit: GitCommit
    """
    The commit.
    """

    reader: FileUsesReader
    """
    Reads its files.
    """

    @cached_property
    def files(self) -> tuple[SourceFile, ...]:
        """
        Its files, by path.
        """
        listing = self.reader.git.run(
            "ls-tree",
            GitOption.FULL_TREE,
            GitOption.RECURSIVE,
            GitOption.NUL_TERMINATED,
            self.commit.object_hash,
        )
        entries = (
            entry.split(GitOutputMarker.FIELD_SEPARATOR, 1)
            for entry in listing.split(GitOutputMarker.PATH_TERMINATOR)
            if entry
        )
        return tuple(
            SourceFile(path=PurePosixPath(path), blob=description.split()[-1])
            for description, path in entries
        )

    @cached_property
    def declared(self) -> frozenset[Use]:
        """
        What any of its files declares.
        """
        return frozenset().union(
            *(self.reader.read(file=file).declared for file in self.files)
        )

    @cached_property
    def base_names(self) -> dict[str, set[str]]:
        """
        The names of the base classes of every class called by a name.
        """
        base_names: dict[str, set[str]] = defaultdict(set)
        for file in self.files:
            for name, bases in self.reader.read(file=file).base_names.items():
                base_names[name] |= bases
        return base_names

    def declares(self, *, use: Use) -> bool:
        """
        :param use: Something used.
        :return: Whether a file declares it, a member also through a base class.
        """
        if use in self.declared:
            return True
        if use.kind is not UseKind.MEMBER:
            return False
        reached = {use.owner}
        waiting = [use.owner]
        while waiting:
            bases = self.base_names.get(waiting.pop(), set()) - reached
            reached |= bases
            waiting += bases
        return any(
            Use(kind=UseKind.MEMBER, owner=owner, identifier=use.identifier)
            in self.declared
            for owner in reached
        )

    def undeclared_among(
        self, *, known: CommitUses
    ) -> dict[Use, tuple[PurePosixPath, ...]]:
        """
        :param known: A commit whose declarations are looked for.
        :return: What the files use, *known* declares and this commit does not, with the
            files using it.
        """
        users: dict[Use, list[PurePosixPath]] = defaultdict(list)
        for file in self.files:
            for use in self.reader.read(file=file).used - self.declared:
                users[use].append(file.path)
        return {
            use: tuple(paths)
            for use, paths in users.items()
            if known.declares(use=use) and not self.declares(use=use)
        }
