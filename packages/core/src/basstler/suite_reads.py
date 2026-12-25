"""
The repository paths a suite of tests reads - files, directories and existence checks of
every process it starts - recorded by tracing its file calls with ``strace``.
"""

from __future__ import annotations

import codecs
import json
import os
import posixpath
import subprocess
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.environment import GitCheckoutVariable
from basstler.json_model import ValidatedJSONModel
from basstler.locations import SystemLocation, WorkspaceLocation
from basstler.program_call import ProgramCall
from basstler.text_file import TextFile

# %% the words of the trace


class StraceWord(StrEnum):
    """
    The words ``strace`` is called with to write every file call of a program and its
    children, each path argument beside the directory it is relative to.
    """

    PROGRAM = "strace"
    FOLLOW_CHILDREN = "-f"
    QUIET = "-qq"
    PATHS_OF_DESCRIPTORS = "-y"
    FILTER_IN_KERNEL = "--seccomp-bpf"
    EXPRESSION = "-e"
    OUTPUT = "-o"
    TRACE = "trace="
    FILE_CALLS = "%file"


class ProcessCreation(StrEnum):
    """
    The calls that start a process, which returns its identifier to its parent.
    """

    CLONE = "clone"
    CLONE3 = "clone3"
    FORK = "fork"
    VFORK = "vfork"


class ContentCall(StrEnum):
    """
    The file calls that read what a path holds, rather than only looking it up.
    """

    OPEN = "open"
    OPEN_AT = "openat"
    OPEN_AT_WITH_RESOLVE = "openat2"
    CREATE = "creat"
    EXECUTE = "execve"
    EXECUTE_AT = "execveat"
    READ_LINK = "readlink"
    READ_LINK_AT = "readlinkat"


class ProbedName(StrEnum):
    """
    The names tools look up in every directory they search, whatever a suite reads.
    """

    VIRTUAL_ENVIRONMENT = "pyvenv.cfg"
    CONDA_ENVIRONMENT = "conda-meta"
    PACKAGE = "__init__.py"
    PYTEST_PLUGINS = "conftest.py"
    PYTEST_INI = "pytest.ini"
    HIDDEN_PYTEST_INI = ".pytest.ini"
    PYTEST_TOML = "pytest.toml"
    HIDDEN_PYTEST_TOML = ".pytest.toml"
    PROJECT_SETTINGS = "pyproject.toml"
    TOX_INI = "tox.ini"
    SETUP_CFG = "setup.cfg"
    DEBUGGER_SETTINGS = ".pdbrc"


class ProbeMark(StrEnum):
    """
    The texts that mark a path as one a tool made up rather than one a suite reads.
    """

    PYTEST_CACHE = "pytest-cache-files-"
    """
    The start of the directory pytest writes its cache in before renaming it.
    """

    REVISION_RANGE = ".."
    """
    What separates the ends of a revision range, which git checks is no path.
    """


class DirectoryChange(StrEnum):
    """
    The calls that move a process to another working directory.
    """

    BY_PATH = "chdir"
    BY_DESCRIPTOR = "fchdir"


class TraceMarker(StrEnum):
    """
    The texts ``strace`` writes around a call another process's call interrupts, and
    before the directory of a descriptor.
    """

    UNFINISHED = " <unfinished ...>"
    RESUMED_START = "<... "
    RESUMED_END = " resumed>"
    ARGUMENTS_START = "("
    ARGUMENTS_END = ")"
    RESULT = " = "
    QUOTE = '"'
    ESCAPE = "\\"
    DESCRIPTOR_PATH_START = "<"
    DESCRIPTOR_PATH_END = ">"
    WORKING_DIRECTORY = "AT_FDCWD"


SUCCESS = "0"
"""
The result of a call that succeeded without returning a value.
"""

FAILURE_SIGN = "-"
"""
What the result of a call that failed starts with.
"""


class GitWord(StrEnum):
    """
    The words git is called with to name the paths it ignores among those on its input.
    """

    PROGRAM = "git"
    CHECK_IGNORE = "check-ignore"
    STANDARD_INPUT = "--stdin"
    NUL_SEPARATED = "-z"


PATH_SEPARATOR = "\0"
"""
What separates the paths git reads and writes with :attr:`GitWord.NUL_SEPARATED`.
"""

# %% one call


@dataclass(frozen=True, kw_only=True)
class TracedCall:
    """
    One system call of a traced process, as ``strace`` writes it.
    """

    process_identifier: int
    """
    The process that made the call.
    """

    call_name: str
    """
    The system call, such as ``openat``.
    """

    arguments: str
    """
    The call's arguments as written, without the enclosing parentheses.
    """

    result: str
    """
    What the call returned, as written.
    """

    @property
    def path_text(self) -> str | None:
        """
        The call's first path argument, unescaped, if it has one.
        """
        start = self.arguments.find(TraceMarker.QUOTE)
        if start < 0:
            return None
        end = self.arguments.find(TraceMarker.QUOTE, start + 1)
        while end > 0 and self.escapes(text=self.arguments[start + 1 : end]):
            end = self.arguments.find(TraceMarker.QUOTE, end + 1)
        text = self.arguments[start + 1 : end]
        if TraceMarker.ESCAPE not in text:
            return text
        escaped = text.encode(errors="surrogateescape")
        return codecs.escape_decode(escaped)[0].decode(errors="surrogateescape")

    @staticmethod
    def escapes(*, text: str) -> bool:
        """
        :return: Whether *text* ends in an escape, which makes the quote after it text.
        """
        return (len(text) - len(text.rstrip(TraceMarker.ESCAPE))) % 2 == 1

    @property
    def directory_text(self) -> str | None:
        """
        The directory of the descriptor before the first path argument, or of the only
        argument when there is no path, if ``strace`` names one.
        """
        before = self.arguments.partition(TraceMarker.QUOTE)[0].rstrip(", ")
        start = before.find(TraceMarker.DESCRIPTOR_PATH_START)
        if start < 0 or not before.endswith(TraceMarker.DESCRIPTOR_PATH_END):
            return None
        return before[start + 1 : -1]

    @property
    def names_working_directory(self) -> bool:
        """
        Whether :attr:`directory` is the process's working directory.
        """
        return self.arguments.startswith(TraceMarker.WORKING_DIRECTORY)

    @property
    def opens(self) -> bool:
        """
        Whether the call read what its path holds, rather than only looking it up.
        """
        return self.call_name in ContentCall and not self.failed

    @property
    def failed(self) -> bool:
        """
        Whether the call returned an error, such as a missing file.
        """
        return self.result.strip().startswith(FAILURE_SIGN)

    @property
    def succeeded(self) -> bool:
        """
        Whether the call returned success.
        """
        return self.result.strip() == SUCCESS


# %% the reads of one suite


@dataclass(frozen=True, kw_only=True)
class WaitingPath:
    """
    A relative path a process read before its working directory showed.
    """

    text: str
    """
    The path, as the trace writes it.
    """

    opened: bool
    """
    Whether the call read what the path holds, rather than only looking it up.
    """


@dataclass(kw_only=True)
class SuiteReads:
    """
    The paths within a root that the processes of one traced run opened or looked up,
    collected line by line from the trace.
    """

    root: PurePosixPath
    """
    The repository whose paths are kept.
    """

    start_directory: PurePosixPath
    """
    The working directory the first traced process starts in.
    """

    argument_words: frozenset[str] = frozenset()
    """
    The words the traced program was called with, which tools look up as paths.
    """

    paths: set[PurePosixPath] = field(default_factory=set)
    """
    Every path read within :attr:`root`, absolute.
    """

    opened_texts: set[str] = field(default_factory=set)
    """
    The text of each of :attr:`paths` a call read what it holds, not only looked up.
    """

    kept_texts: set[str] = field(default_factory=set)
    """
    The text of each of :attr:`paths`, so a path read again is not converted again.
    """

    working_directories: dict[int, str] = field(default_factory=dict)
    """
    Each process's working directory, once known, as the trace writes it.
    """

    unfinished_arguments: dict[int, str] = field(default_factory=dict)
    """
    The arguments of each process's call another process's call interrupted.
    """

    unplaced_paths: dict[int, list[WaitingPath]] = field(default_factory=dict)
    """
    The relative paths of each process whose working directory is not yet known, each
    with how it was read.
    """

    @property
    def unplaced_path_count(self) -> int:
        """
        How many relative paths no known working directory places.
        """
        return sum(len(paths) for paths in self.unplaced_paths.values())

    def record(self, *, line: str) -> None:
        """
        Record the path that one line of the trace reads, and the working directory it
        shows.
        """
        call = self.completed_call(line=line)
        if call is None:
            return
        process = call.process_identifier
        if not self.working_directories:
            self.working_directories[process] = str(self.start_directory)
        parent_directory = self.working_directories.get(process)
        if call.call_name in ProcessCreation and call.result.strip().isdigit():
            if parent_directory is not None:
                self.move(process=int(call.result), directory=parent_directory)
            return
        directory = call.directory_text
        if directory is not None and call.names_working_directory:
            self.move(process=process, directory=directory)
        path = call.path_text
        if path is None:
            changes_directory = call.call_name == DirectoryChange.BY_DESCRIPTOR
            if directory is not None and changes_directory and call.succeeded:
                self.move(process=process, directory=directory)
            return
        directory = directory or self.working_directories.get(process)
        if directory is None and not posixpath.isabs(path):
            self.unplaced_paths.setdefault(process, []).append(
                WaitingPath(text=path, opened=call.opens)
            )
            return
        absolute = self.keep(
            path=path if directory is None else posixpath.join(directory, path)
        )
        if call.opens:
            self.opened_texts.add(absolute)
        if call.call_name == DirectoryChange.BY_PATH and call.succeeded:
            self.move(process=process, directory=absolute)

    def completed_call(self, *, line: str) -> TracedCall | None:
        """
        :return: The call *line* completes, holding the arguments its unfinished start
            wrote; none for a call's start or a line that is no call.
        """
        identifier, _, written = line.strip().partition(" ")
        written = written.lstrip()
        if not identifier.isdigit():
            return None
        process = int(identifier)
        if written.startswith(TraceMarker.RESUMED_START):
            name, _, rest = written.removeprefix(TraceMarker.RESUMED_START).partition(
                TraceMarker.RESUMED_END
            )
            arguments = self.unfinished_arguments.pop(process, "")
            return TracedCall(
                process_identifier=process,
                call_name=name,
                arguments=arguments,
                result=rest.rpartition(TraceMarker.RESULT)[2],
            )
        name, parenthesis, rest = written.partition(TraceMarker.ARGUMENTS_START)
        if not parenthesis or not name.isidentifier():
            return None
        if rest.endswith(TraceMarker.UNFINISHED):
            self.unfinished_arguments[process] = rest.removesuffix(
                TraceMarker.UNFINISHED
            )
            return None
        written_arguments, _, result = rest.rpartition(TraceMarker.RESULT)
        arguments = written_arguments.rstrip().removesuffix(TraceMarker.ARGUMENTS_END)
        return TracedCall(
            process_identifier=process,
            call_name=name,
            arguments=arguments,
            result=result,
        )

    def move(self, *, process: int, directory: str) -> None:
        """
        Set the working directory of *process*, placing the paths it waited for.
        """
        for waiting in self.unplaced_paths.pop(process, []):
            absolute = self.keep(path=posixpath.join(directory, waiting.text))
            if waiting.opened:
                self.opened_texts.add(absolute)
        self.working_directories[process] = directory

    def keep(self, *, path: str) -> str:
        """
        Add the absolute *path* to :attr:`paths` when it is within :attr:`root`.

        :return: *path* without its ``..`` and ``.`` parts.
        """
        normal = posixpath.normpath(path)
        if normal in self.kept_texts or not (
            normal.startswith(self.root_prefix) or normal == str(self.root)
        ):
            return normal
        self.kept_texts.add(normal)
        self.paths.add(PurePosixPath(normal))
        return normal

    @cached_property
    def root_prefix(self) -> str:
        """
        The text every path within :attr:`root` starts with.
        """
        return f"{self.root}{posixpath.sep}"

    @property
    def tool_probes(self) -> set[PurePosixPath]:
        """
        Each of :attr:`paths` a tool looked up whatever the suite reads: a name it
        searches every directory for, a directory it searched, a word or number a
        program was called with, a revision range, pytest's cache, and the root.
        """
        looked_up = {path for path in self.paths if str(path) not in self.opened_texts}
        return {
            path
            for path in self.paths
            if self.is_tool_probe(path=path, looked_up=looked_up)
        }

    def is_tool_probe(
        self, *, path: PurePosixPath, looked_up: set[PurePosixPath]
    ) -> bool:
        """
        :param looked_up: The paths no call opened.
        :return: Whether *path* is one of :attr:`tool_probes`; a path opened is one
            only within pytest's cache.
        """
        parts = path.relative_to(self.root).parts
        if not parts or any(part.startswith(ProbeMark.PYTEST_CACHE) for part in parts):
            return True
        if path not in looked_up:
            return False
        return (
            any(
                part in ProbedName or ProbeMark.REVISION_RANGE in part for part in parts
            )
            or (
                len(parts) == 1
                and (path.name in self.argument_words or path.name.isdigit())
            )
            or any(path / name in looked_up for name in ProbedName)
        )

    @property
    def read_paths(self) -> list[PurePosixPath]:
        """
        Each of :attr:`paths` but the :attr:`tool_probes`, relative to the root, in
        order.
        """
        probes = self.tool_probes
        return sorted(
            path.relative_to(self.root) for path in self.paths if path not in probes
        )

    @property
    def git_record_paths(self) -> list[PurePosixPath]:
        """
        Each of :attr:`read_paths` in git's own records of the repository, through which
        a suite reads tracked files and commits.
        """
        return [
            path
            for path in self.read_paths
            if path.is_relative_to(WorkspaceLocation.GIT_DIRECTORY.as_posix())
        ]

    def repository_paths(self) -> list[PurePosixPath]:
        """
        :return: Each of :attr:`read_paths` that a change to the repository can hold -
            outside git's own records and what it ignores.
        """
        git_records = set(self.git_record_paths)
        relative = [path for path in self.read_paths if path not in git_records]
        ignored = subprocess.run(
            (
                GitWord.PROGRAM,
                GitWord.CHECK_IGNORE,
                GitWord.STANDARD_INPUT,
                GitWord.NUL_SEPARATED,
            ),
            input="".join(f"{path}{PATH_SEPARATOR}" for path in relative),
            cwd=self.root,
            env=GitCheckoutVariable.environment_in(working_directory=Path(self.root)),
            capture_output=True,
            encoding="utf-8",
        ).stdout.split(PATH_SEPARATOR)
        ignored_paths = {PurePosixPath(path) for path in ignored if path}
        return [path for path in relative if path not in ignored_paths]

    def record_of(self, *, suite: PurePosixPath, ran_every_test: bool) -> SuiteRecord:
        """
        :param suite: The suite's directory, relative to the root.
        :param ran_every_test: Whether the traced pytest ran every test it collected.
        :return: What the suite read, as the run joining the shards reads it.
        """
        return SuiteRecord(
            suite=suite,
            repository_paths=frozenset(self.repository_paths()),
            git_record_paths=frozenset(self.git_record_paths),
            unplaced_path_count=self.unplaced_path_count,
            ran_every_test=ran_every_test,
        )


# %% the record of one suite


class RecordSuffix(StrEnum):
    """
    The suffixes of a record's file, whole and while it is written.
    """

    WHOLE = ".json"
    PARTIAL = ".partial"


class SuiteRecord(ValidatedJSONModel):
    """
    What one suite, or one shard of it, read in the repository.
    """

    suite: PurePosixPath
    """
    The suite's directory, relative to the root.
    """

    repository_paths: frozenset[PurePosixPath]
    """
    Each path read that a change to the repository can hold, relative to the root.
    """

    git_record_paths: frozenset[PurePosixPath]
    """
    Each path read in git's own records, relative to the root.
    """

    unplaced_path_count: int
    """
    How many relative paths no known working directory placed.
    """

    ran_every_test: bool
    """
    Whether pytest ran every test of the suite, or of its shard, so the reads are whole.
    """

    @classmethod
    def read(cls, *, path: Path) -> SuiteRecord:
        """
        :return: The record :meth:`write` wrote at *path*.
        """
        return cls.from_json(data=json.loads(TextFile(path=path).read()))

    def write(self, *, directory: Path) -> None:
        """
        Write the record into *directory*, whole or not at all, so a run stopped while
        writing it leaves no record of the suite rather than part of one.
        """
        whole = directory / f"{'-'.join(self.suite.parts)}{RecordSuffix.WHOLE}"
        partial = whole.with_name(f"{whole.name}{RecordSuffix.PARTIAL}")
        TextFile(path=partial).write(text=json.dumps(self.to_json()))
        partial.replace(whole)

    def merged_with(self, *, other: SuiteRecord) -> SuiteRecord:
        """
        :param other: The record of another shard of the same suite.
        :return: What the two shards read together.
        """
        return replace(
            self,
            repository_paths=self.repository_paths | other.repository_paths,
            git_record_paths=self.git_record_paths | other.git_record_paths,
            unplaced_path_count=self.unplaced_path_count + other.unplaced_path_count,
            ran_every_test=self.ran_every_test and other.ran_every_test,
        )

    def report(
        self, *, own_areas: Iterable[PurePosixPath], declared: DeclaredReads
    ) -> str:
        """
        :param own_areas: The directories the suite reads by its own nature, whose
            paths are only counted.
        :param declared: What the suite declares it reads besides.
        :return: The paths read outside *own_areas*, by directory, and those *declared*
            does not cover, in Markdown.
        """
        paths = sorted(self.repository_paths)
        own = tuple(own_areas)
        outside = [
            path for path in paths if not any(path.is_relative_to(area) for area in own)
        ]
        entries = Counter(
            path.parent if path.parent.parts else path for path in outside
        )
        unplaced = (
            f" {self.unplaced_path_count} relative paths of processes whose working "
            "directory never showed are not placed."
            if self.unplaced_path_count
            else ""
        )
        git_record_count = len(self.git_record_paths)
        git_records = (
            f" It read {git_record_count} paths in git's own records of the "
            "repository, through which it can read any tracked file or commit."
            if git_record_count
            else ""
        )
        lines = [
            f"### Reads of `{self.suite}`",
            "",
            f"{len(paths)} repository paths, {len(outside)} of them outside the "
            f"suite's own areas.{git_records}{unplaced}",
            "",
            "<details><summary>The paths outside, by directory</summary>",
            "",
            "| Directory or file | Paths read |",
            "|---|---|",
            *(f"| `{entry}` | {entries[entry]} |" for entry in sorted(entries)),
            "",
            "</details>",
            *self.undeclared_report(own_areas=own, declared=declared),
        ]
        return "\n".join(lines) + "\n\n"

    def undeclared_report(
        self, *, own_areas: tuple[PurePosixPath, ...], declared: DeclaredReads
    ) -> list[str]:
        """
        :return: The lines naming what the suite read that *declared* does not cover,
            none when it covers everything.
        """
        if not declared.leaves_undeclared(record=self, own_areas=own_areas):
            return []
        undeclared = declared.undeclared_paths(record=self, own_areas=own_areas)
        git = (
            " It reads through git, which it does not declare."
            if declared.reads_git_undeclared(record=self)
            else ""
        )
        return [
            "",
            f"Undeclared: {len(undeclared)} paths no declaration covers.{git}",
            "",
            "<details><summary>The undeclared paths</summary>",
            "",
            *(f"- `{path}`" for path in undeclared),
            "",
            "</details>",
        ]


class DeclaredReads(ValidatedJSONModel):
    """
    What a suite declares it reads in the repository besides its own areas, as its
    ``pyproject.toml`` states it under ``[tool.basstler.suite-reads]``.
    """

    paths: tuple[PurePosixPath, ...] = ()
    """
    Each file or directory read, relative to the root; a directory covers everything
    under it.
    """

    git: bool = False
    """
    Whether the suite reads the repository through git: its history, or its tracked
    files at a commit.
    """

    def undeclared_paths(
        self, *, record: SuiteRecord, own_areas: tuple[PurePosixPath, ...]
    ) -> list[PurePosixPath]:
        """
        :param own_areas: The directories the suite reads by its own nature.
        :return: Each repository path *record* holds outside *own_areas* and
            :attr:`paths`, but for the directories holding *own_areas*, in order.
        """
        covering = (*own_areas, *self.paths)
        return sorted(
            path
            for path in record.repository_paths
            if not any(path.is_relative_to(area) for area in covering)
            and not any(area.is_relative_to(path) for area in own_areas)
        )

    def reads_git_undeclared(self, *, record: SuiteRecord) -> bool:
        """
        :return: Whether *record* reads through git although :attr:`git` says not.
        """
        return bool(record.git_record_paths) and not self.git

    def leaves_undeclared(
        self, *, record: SuiteRecord, own_areas: tuple[PurePosixPath, ...]
    ) -> bool:
        """
        :return: Whether *record* holds a read this declaration and *own_areas* do not
            cover.
        """
        return bool(self.undeclared_paths(record=record, own_areas=own_areas)) or (
            self.reads_git_undeclared(record=record)
        )


# %% the traced run


@dataclass(frozen=True, kw_only=True)
class TracedRun:
    """
    How a traced program exited, and what it read.
    """

    exit_status: int
    """
    The program's exit status.
    """

    reads: SuiteReads
    """
    The repository paths it and its children read.
    """


@dataclass(frozen=True, kw_only=True)
class ReadTracer:
    """
    Runs a program under ``strace``, keeping the paths it reads within one repository.
    """

    root: Path
    """
    The repository whose paths are kept.
    """

    def run(
        self, *, call: ProgramCall, variables: Mapping[str, str], directory: Path
    ) -> TracedRun:
        """
        :param variables: The environment the program runs in.
        :param directory: The working directory the program starts in.
        :return: The program's exit status and what it read, the trace reduced as
            ``strace`` writes it, so no trace is stored.
        """
        reading_end, writing_end = os.pipe()
        traced_calls = ",".join(
            (StraceWord.FILE_CALLS, DirectoryChange.BY_DESCRIPTOR, *ProcessCreation)
        )
        words = (
            StraceWord.PROGRAM,
            StraceWord.FOLLOW_CHILDREN,
            StraceWord.QUIET,
            StraceWord.PATHS_OF_DESCRIPTORS,
            StraceWord.FILTER_IN_KERNEL,
            StraceWord.EXPRESSION,
            f"{StraceWord.TRACE}{traced_calls}",
            StraceWord.OUTPUT,
            (SystemLocation.FILE_DESCRIPTORS / str(writing_end)).as_posix(),
            *call.words,
        )
        reads = SuiteReads(
            root=PurePosixPath(self.root.as_posix()),
            start_directory=PurePosixPath(directory.as_posix()),
            argument_words=frozenset(call.words),
        )
        with subprocess.Popen(
            words, env=variables, cwd=directory, pass_fds=(writing_end,)
        ) as process:
            os.close(writing_end)
            with open(reading_end, encoding="utf-8", errors="surrogateescape") as trace:
                for line in trace:
                    reads.record(line=line)
        return TracedRun(exit_status=process.returncode, reads=reads)
