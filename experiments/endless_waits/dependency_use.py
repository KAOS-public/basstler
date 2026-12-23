"""
Whether a merged change used what an earlier merged change brought, judged from git.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from python_definitions import PythonDefinitions

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange, FileVersions
from basstler.regular_expression import CharacterClass

SHORTEST_TELLING_NAME = 4
"""
How many characters a name needs for its appearance in a change to say anything.
"""

# %% reading who wrote a line


class BlameOption(StrEnum):
    """
    The options git's blame is run with.
    """

    FULL_COMMIT_NAMES = "-l"
    """
    Names each commit in full.
    """

    IGNORE_WHITESPACE = "-w"
    """
    Credits a line to the commit that last changed more than its whitespace.
    """


# %% one file of a change


@dataclass(frozen=True, kw_only=True)
class LocatedDefinition:
    """
    A definition and the file it is in, told apart across a move of its directory.
    """

    file_name: str
    """
    The name of its file, without the directories.
    """

    qualified_name: str
    """
    Its dotted name within the file.
    """

    @property
    def text(self) -> str:
        """
        The definition as a reader names it.
        """
        return f"{self.file_name}:{self.qualified_name}"


@dataclass(frozen=True, kw_only=True)
class ChangedFile:
    """
    What a change did to one text file.
    """

    versions: FileVersions
    """
    The file before and after.
    """

    @cached_property
    def base_lines(self) -> list[str]:
        """
        The file's lines before the change.
        """
        return (self.versions.base_text or "").splitlines()

    @cached_property
    def head_lines(self) -> list[str]:
        """
        The file's lines after the change.
        """
        return (self.versions.head_text or "").splitlines()

    @cached_property
    def differing_blocks(self) -> list[tuple[range, range]]:
        """
        The line numbers of each block that differs, before and after the change.
        """
        matcher = SequenceMatcher(a=self.base_lines, b=self.head_lines, autojunk=False)
        return [
            (range(base_start + 1, base_end + 1), range(head_start + 1, head_end + 1))
            for tag, base_start, base_end, head_start, head_end in matcher.get_opcodes()
            if tag != "equal"
        ]

    @cached_property
    def removed_line_numbers(self) -> frozenset[int]:
        """
        The lines before the change that it removed or rewrote, those without a letter
        or digit left out.
        """
        return frozenset(
            number
            for base_block, _ in self.differing_blocks
            for number in base_block
            if CharacterClass.WORD_CHARACTER.compiled().search(
                self.base_lines[number - 1]
            )
        )

    @cached_property
    def added_line_numbers(self) -> frozenset[int]:
        """
        The lines after the change that it added or rewrote.
        """
        return frozenset(
            number for _, head_block in self.differing_blocks for number in head_block
        )

    @cached_property
    def added_words(self) -> frozenset[str]:
        """
        Every word on a line the change added.
        """
        return frozenset(
            word
            for number in self.added_line_numbers
            for word in CharacterClass.WORD_CHARACTER.one_or_more()
            .compiled()
            .findall(self.head_lines[number - 1])
        )

    @property
    def is_python(self) -> bool:
        """
        Whether the file is a Python module.
        """
        return self.versions.path.suffix == ".py"

    @cached_property
    def base_definitions(self) -> PythonDefinitions:
        """
        What the file defined before the change; nothing when it is no Python module.
        """
        return PythonDefinitions(
            text=(self.versions.base_text or "") if self.is_python else ""
        )

    @cached_property
    def head_definitions(self) -> PythonDefinitions:
        """
        What the file defines after the change; nothing when it is no Python module.
        """
        return PythonDefinitions(
            text=(self.versions.head_text or "") if self.is_python else ""
        )

    def located(self, *, names: Iterable[str | None]) -> set[LocatedDefinition]:
        """
        :param names: Dotted names within the file, ``None`` for a line outside any.
        :return: The definitions they name.
        """
        return {
            LocatedDefinition(file_name=self.versions.path.name, qualified_name=name)
            for name in names
            if name is not None
        }

    @cached_property
    def left_definitions(self) -> frozenset[LocatedDefinition]:
        """
        The innermost definitions the change wrote a line of, new ones included.
        """
        return frozenset(
            self.located(
                names=(
                    self.head_definitions.innermost_at(line_number=number)
                    for number in self.added_line_numbers
                )
            )
        )

    @cached_property
    def reworked_definitions(self) -> frozenset[LocatedDefinition]:
        """
        The innermost definitions that stood before the change and that it wrote or
        removed a line of, or added a definition to.
        """
        standing = self.base_definitions.qualified_names
        return frozenset(
            self.located(
                names=(
                    self.head_definitions.innermost_at(
                        line_number=number, among=standing
                    )
                    for number in self.added_line_numbers
                )
            )
            | self.located(
                names=(
                    self.base_definitions.innermost_at(line_number=number)
                    for number in self.removed_line_numbers
                )
            )
        )


# %% a merged change


@dataclass(frozen=True, kw_only=True)
class MergedChange:
    """
    What one merged pull request brought to the branch it merged into.
    """

    git: GitCommandRunner
    """
    The checkout holding the merge.
    """

    merge_commit: str
    """
    The commit it landed as.
    """

    excluded_directory_names: frozenset[str] = frozenset({"dataset"})
    """
    The directories whose files are samples, which need not parse.
    """

    excluded_suffixes: frozenset[str] = frozenset({".lock"})
    """
    The files a tool writes, whose lines say nothing about who needed whom.
    """

    @cached_property
    def commit_range(self) -> CommitRange:
        """
        The merge compared with its first parent.
        """
        return CommitRange(
            git=self.git,
            base_commit=f"{self.merge_commit}^1",
            head_commit=self.merge_commit,
        )

    @cached_property
    def commits(self) -> frozenset[str]:
        """
        The commits the pull request brought, its merge included.
        """
        return frozenset(
            self.git.run(
                "rev-list", self.merge_commit, f"^{self.commit_range.base_commit}"
            ).splitlines()
        )

    @cached_property
    def files(self) -> tuple[ChangedFile, ...]:
        """
        Every text file it changed, samples and written files left out.
        """
        paths = frozenset(
            change.path
            for change in self.commit_range.file_changes()
            if not change.is_binary
            and change.path.suffix not in self.excluded_suffixes
            and not self.excluded_directory_names & set(change.path.parts)
        )
        return tuple(
            ChangedFile(versions=versions)
            for versions in self.commit_range.file_versions(paths=paths)
        )

    @cached_property
    def paths(self) -> frozenset[PurePosixPath]:
        """
        The files it changed, where they stood after it.
        """
        return frozenset(file.versions.path for file in self.files)

    @cached_property
    def added_file_names(self) -> frozenset[str]:
        """
        The names of the files it added.
        """
        return frozenset(
            file.versions.path.name
            for file in self.files
            if file.versions.base_text is None
        )

    @cached_property
    def introduced_names(self) -> frozenset[str]:
        """
        The names of the modules and definitions it added that no file of its base
        mentions.
        """
        added = {
            span.name
            for file in self.files
            for span in file.head_definitions.spans
            if span.qualified_name not in file.base_definitions.qualified_names
        } | {
            file.versions.path.stem
            for file in self.files
            if file.is_python and file.versions.base_text is None
        }
        return frozenset(
            name
            for name in added
            if len(name) >= SHORTEST_TELLING_NAME
            and not self.commit_range.base_tree.mentions(word=name)
        )

    @cached_property
    def left_definitions(self) -> frozenset[LocatedDefinition]:
        """
        The definitions it added or wrote a line of.
        """
        return frozenset().union(*(file.left_definitions for file in self.files))

    @cached_property
    def reworked_definitions(self) -> frozenset[LocatedDefinition]:
        """
        The definitions that stood before it and that it changed or added to.
        """
        return frozenset().union(*(file.reworked_definitions for file in self.files))

    @cached_property
    def added_words(self) -> frozenset[str]:
        """
        Every word on a line it added.
        """
        return frozenset().union(*(file.added_words for file in self.files))

    @cached_property
    def added_text(self) -> str:
        """
        Every line it added.
        """
        return "\n".join(
            file.head_lines[number - 1]
            for file in self.files
            for number in sorted(file.added_line_numbers)
        )

    @cached_property
    def replaced_line_counts(self) -> dict[str, int]:
        """
        How many lines it removed or rewrote, by the commit that wrote them.
        """
        counts: dict[str, int] = {}
        for file in self.files:
            if not file.removed_line_numbers:
                continue
            authorship = self.git.run(
                "blame",
                BlameOption.FULL_COMMIT_NAMES,
                BlameOption.IGNORE_WHITESPACE,
                self.commit_range.base_commit,
                GitOption.END_OF_OPTIONS,
                (file.versions.previous_path or file.versions.path).as_posix(),
            ).splitlines()
            for number in file.removed_line_numbers:
                commit = authorship[number - 1].split()[0]
                counts[commit] = counts.get(commit, 0) + 1
        return counts


# %% the use one makes of the other


@dataclass(frozen=True, kw_only=True)
class DependencyUse:
    """
    What a later merged change took from an earlier one.
    """

    names: tuple[str, ...]
    """
    The definitions the earlier one introduced that a line the later one added names.
    """

    definitions: tuple[str, ...]
    """
    The definitions the earlier one wrote that the later one changed or added to.
    """

    replaced_line_count: int
    """
    How many lines the earlier one wrote that the later one removed or rewrote.
    """

    shared_paths: tuple[str, ...]
    """
    The files both changed.
    """

    named_files: tuple[str, ...]
    """
    The files the earlier one added that a line the later one added names.
    """

    @property
    def is_direct(self) -> bool:
        """
        Whether the later change built on code the earlier one wrote.
        """
        return bool(self.names or self.definitions or self.replaced_line_count)

    @property
    def is_absent(self) -> bool:
        """
        Whether nothing at all connects the two, not even a file both changed.
        """
        return not (self.is_direct or self.shared_paths or self.named_files)

    @classmethod
    def between(cls, *, earlier: MergedChange, later: MergedChange) -> DependencyUse:
        """
        :param earlier: The change depended on.
        :param later: The change that declared the dependency.
        :return: What the later one took.
        """
        return cls(
            names=tuple(sorted(earlier.introduced_names & later.added_words)),
            definitions=tuple(
                sorted(
                    definition.text
                    for definition in earlier.left_definitions
                    & later.reworked_definitions
                )
            ),
            replaced_line_count=sum(
                count
                for commit, count in later.replaced_line_counts.items()
                if commit in earlier.commits
            ),
            shared_paths=tuple(
                sorted(path.as_posix() for path in earlier.paths & later.paths)
            ),
            named_files=tuple(
                sorted(
                    name
                    for name in earlier.added_file_names
                    if name != "__init__.py" and name in later.added_text
                )
            ),
        )
