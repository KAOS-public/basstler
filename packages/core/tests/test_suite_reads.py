"""
Tests for recording the repository paths a suite's processes open and look up.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path, PurePosixPath

import pytest

from basstler.bash import LocatedProgram
from basstler.environment import GitCheckoutVariable
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.locations import WorkspaceLocation
from basstler.program_call import ProgramCall
from basstler.suite_reads import DeclaredReads, ReadTracer, SuiteReads, SuiteRecord
from basstler.text_file import TextFile

from basstler_testing.constants.paths import StraceTrace
from basstler_testing.process_tracing import CANNOT_TRACE

TRACED_ROOT = PurePosixPath("/workspace")
"""
The root every trace of the dataset names its paths under.
"""


def reads_of(
    trace: StraceTrace, argument_words: frozenset[str] = frozenset()
) -> SuiteReads:
    """
    :param argument_words: The words the traced program was called with.
    :return: The reads recorded from *trace*, for a suite started at the root.
    """
    reads = SuiteReads(
        root=TRACED_ROOT, start_directory=TRACED_ROOT, argument_words=argument_words
    )
    for line in TextFile(path=trace.value).read().splitlines():
        reads.record(line=line)
    return reads


def under(root: PurePosixPath, *paths: str) -> set[PurePosixPath]:
    """
    :return: Each of *paths*, under *root*.
    """
    return {root / path for path in paths}


# %% placing a traced path


def test_a_path_is_placed_in_the_directory_its_call_names_and_kept_within_the_root():
    """
    ``openat(AT_FDCWD</workspace/plugin>, "skills/a/SKILL.md")`` reads
    ``plugin/skills/a/SKILL.md``; ``/usr/lib/...`` is no repository path, and
    ``/workspace/packages/../README.md`` is ``README.md``.
    """
    assert reads_of(StraceTrace.PATHS_BESIDE_DESCRIPTORS).paths == under(
        TRACED_ROOT, "plugin/skills/a/SKILL.md", "docs/index.md", "README.md"
    )


def test_a_path_holding_an_escaped_quote_is_read_whole():
    """
    ``"docs/say \\"hi\\" \\\\.md"`` is the path ``docs/say "hi" \\.md``.
    """
    assert reads_of(StraceTrace.ESCAPED_PATH).paths == under(
        TRACED_ROOT, 'docs/say "hi" \\.md'
    )


def test_a_relative_path_is_placed_in_the_directory_its_process_is_in():
    """
    After ``chdir("/workspace/scripts")``, ``stat("build.sh")`` looks up
    ``scripts/build.sh``; the child it starts looks up ``check.sh`` there too, even
    before the start of the child is written, and ``hooks`` after its ``fchdir``.
    """
    assert reads_of(StraceTrace.WORKING_DIRECTORIES).paths == under(
        TRACED_ROOT,
        "pyproject.toml",
        "scripts",
        "scripts/build.sh",
        "scripts/check.sh",
        "plugin/hooks",
    )


def test_a_relative_path_of_a_process_whose_directory_never_shows_is_counted():
    """
    ``stat("never-placed.txt")`` by a process that names no directory is no path.
    """
    assert reads_of(StraceTrace.WORKING_DIRECTORIES).unplaced_path_count == 1


def test_a_result_written_after_spaces_is_read_as_the_calls_result():
    """
    ``<... openat resumed>)             = -1 ENOENT`` opened nothing, and after
    ``chdir("/workspace/docs")          = 0`` the lookup of ``a.md`` is in ``docs``.
    """
    reads = reads_of(StraceTrace.PADDED_RESULTS)

    assert (reads.paths, reads.opened_texts) == (
        under(TRACED_ROOT, ".pdbrc", "docs", "docs/a.md"),
        set(),
    )


def test_a_path_placed_once_its_process_shows_its_directory_keeps_how_it_was_read():
    """
    The child opened ``run.sh`` and only looked up ``.pdbrc`` before its start showed it
    works in ``/workspace``.
    """
    assert reads_of(StraceTrace.WAITING_PATHS).opened_texts == {
        str(TRACED_ROOT / "run.sh")
    }


def test_a_call_written_in_two_parts_is_recorded_with_the_path_of_its_first():
    """
    ``openat(..., "plugin/hooks/hooks.json" <unfinished ...>`` ends in ``<...

    openat resumed>``, which names no path.
    """
    assert reads_of(StraceTrace.SPLIT_CALL).paths == under(
        TRACED_ROOT, "plugin/hooks/hooks.json", "AGENTS.md"
    )


# %% the paths a change can touch


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    """
    A repository ignoring ``*.log``.
    """
    subprocess.run(
        [LocatedProgram.GIT, GitSubcommand.INITIALIZE, GitOption.QUIET, str(tmp_path)],
        check=True,
    )
    TextFile(path=tmp_path / ".gitignore").write(text="*.log\n")
    return tmp_path


def test_the_repository_paths_leave_out_what_git_ignores_and_its_own_records(
    repository: Path,
):
    """
    No change can hold ``run.log`` or ``.git/config``, so they are no reads to declare.
    """
    root = PurePosixPath(repository.as_posix())
    reads = SuiteReads(root=root, start_directory=root)
    reads.paths |= {
        root / "README.md",
        root / "run.log",
        root / WorkspaceLocation.GIT_DIRECTORY / "config",
    }

    assert reads.repository_paths() == [PurePosixPath("README.md")]


def test_a_path_whose_name_holds_a_line_break_is_left_out_when_git_ignores_it(
    repository: Path,
):
    """
    ``two\nlines.log`` is one ignored path, however the paths reach git; a line-based
    exchange also breaks where Windows turns each line break into ``\r\n``.
    """
    root = PurePosixPath(repository.as_posix())
    reads = SuiteReads(root=root, start_directory=root)
    reads.paths |= {root / "README.md", root / "two\nlines.log"}

    assert reads.repository_paths() == [PurePosixPath("README.md")]


def test_the_repository_paths_leave_out_what_the_named_repository_ignores(
    repository: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Another repository named by git's environment is not asked.
    """
    monkeypatch.setenv(GitCheckoutVariable.DIRECTORY, str(repository / "another"))
    root = PurePosixPath(repository.as_posix())
    reads = SuiteReads(root=root, start_directory=root)
    reads.paths |= {root / "README.md", root / "run.log"}

    assert reads.repository_paths() == [PurePosixPath("README.md")]


def test_reads_of_gits_records_are_kept_apart_from_the_repository_paths():
    """
    ``.git/HEAD`` and ``.git/objects/ab/cdef0123`` are how a suite reads the tracked
    tree through git; ``README.md`` is a repository path.
    """
    assert reads_of(StraceTrace.GIT_RECORDS).git_record_paths == [
        PurePosixPath(".git/HEAD"),
        PurePosixPath(".git/objects/ab/cdef0123"),
    ]


def test_the_report_counts_the_reads_of_gits_records(repository: Path):
    """
    A suite reading the tree through git would otherwise look as if it read nothing.
    """
    root = PurePosixPath(repository.as_posix())
    reads = SuiteReads(root=root, start_directory=root)
    reads.paths |= under(
        root,
        WorkspaceLocation.GIT_DIRECTORY / SymbolicReference.HEAD,
        WorkspaceLocation.GIT_DIRECTORY / "index",
    )

    report = reads.record_of(
        suite=PurePosixPath("packages/hub/tests"), ran_every_test=True
    ).report(own_areas=(), declared=DeclaredReads())

    assert "2 paths in git's own records" in report.splitlines()[2]


def test_the_report_counts_the_reads_outside_the_suites_own_areas(repository: Path):
    """
    Two files of ``plugin/skills/a`` and the root's ``AGENTS.md`` are outside
    ``packages/hub``, whose own read is only counted.
    """
    root = PurePosixPath(repository.as_posix())
    reads = SuiteReads(root=root, start_directory=root)
    reads.paths |= under(
        root,
        "packages/hub/tests/test_a.py",
        "plugin/skills/a/SKILL.md",
        "plugin/skills/a/reference.md",
        "AGENTS.md",
    )

    report = reads.record_of(
        suite=PurePosixPath("packages/hub/tests"), ran_every_test=True
    ).report(own_areas=(PurePosixPath("packages/hub"),), declared=DeclaredReads())

    assert (
        report.splitlines()[2],
        [line for line in report.splitlines() if line.startswith("| `")],
    ) == (
        "4 repository paths, 3 of them outside the suite's own areas.",
        ["| `AGENTS.md` | 1 |", "| `plugin/skills/a` | 2 |"],
    )


def test_the_reads_outside_are_folded_so_the_summary_stays_short(repository: Path):
    """
    A suite reading thousands of paths would bury the reports after it.
    """
    root = PurePosixPath(repository.as_posix())
    reads = SuiteReads(root=root, start_directory=root)
    reads.paths |= under(root, "AGENTS.md")

    report = reads.record_of(
        suite=PurePosixPath("packages/hub/tests"), ran_every_test=True
    ).report(own_areas=(), declared=DeclaredReads())

    assert (
        report.splitlines()[4].startswith("<details>"),
        report.split()[-1],
    ) == (True, "</details>")


# %% the lookups tools make whatever a suite reads


def test_the_lookups_tools_make_are_told_apart_from_the_suites_reads():
    """
    Each line of the trace beside whether it is a tool's probe::

        - ``openat AGENTS.md``: no, it was opened, though the scan also looked it up
        - ``AGENTS.md/pyvenv.cfg``, ``docs/pyvenv.cfg``, ``docs/conda-meta/history``: yes,
          the environment scan
        - ``docs``: yes, an entry the scan looked up
        - ``packages/.pytest.ini``, ``packages/pyproject.toml``: yes, pytest's
          configuration search
        - ``packages``: yes, a directory that search looked in
        - ``auto``: yes, a word pytest was called with
        - ``2``: yes, a number a test gave a child process as an option's value
        - ``.pdbrc``: yes, the debugger's settings, which no call could open
        - ``HEAD..0123abcd``: yes, a revision range git checks is no path
        - ``pytest-cache-files-ab12cd34`` and a file in it: yes, pytest's cache
        - ``plugin/skills/a/SKILL.md``: no, a lookup of a file the suite needs
        - ``/workspace``: yes, the root itself
    """
    reads = reads_of(StraceTrace.TOOL_PROBES, frozenset({"auto"}))

    assert reads.tool_probes == under(
        TRACED_ROOT,
        "AGENTS.md/pyvenv.cfg",
        "docs",
        "docs/pyvenv.cfg",
        "docs/conda-meta/history",
        "packages",
        "packages/.pytest.ini",
        "packages/pyproject.toml",
        "auto",
        "2",
        ".pdbrc",
        f"{SymbolicReference.HEAD}..0123abcd",
        "pytest-cache-files-ab12cd34",
        "pytest-cache-files-ab12cd34/README.md",
        ".",
    )


def test_the_record_holds_no_probe(repository: Path):
    """
    The scan's lookups of ``docs`` and of git's records are no reads to declare;
    ``README.md``, which a test opened, is.
    """
    root = PurePosixPath(repository.as_posix())
    reads = SuiteReads(root=root, start_directory=root)
    reads.paths |= under(
        root,
        "README.md",
        "docs",
        "docs/pyvenv.cfg",
        ".git",
        ".git/pyvenv.cfg",
        ".git/conda-meta/history",
    )
    reads.opened_texts.add(str(root / "README.md"))

    record = reads.record_of(
        suite=PurePosixPath("packages/hub/tests"), ran_every_test=True
    )

    assert (record.repository_paths, record.git_record_paths) == (
        frozenset({PurePosixPath("README.md")}),
        frozenset(),
    )


# %% what a suite declares it reads


HUB_SUITE = PurePosixPath("packages/hub/tests")
"""
The suite of the records these tests check against declarations.
"""


def record_reading(*paths: str, git_record_paths: frozenset = frozenset()):
    """
    :return: A record of the hub suite having read *paths*.
    """
    return SuiteRecord(
        suite=HUB_SUITE,
        repository_paths=frozenset(map(PurePosixPath, paths)),
        git_record_paths=git_record_paths,
        unplaced_path_count=0,
        ran_every_test=True,
    )


def test_a_directory_holding_an_own_area_is_no_undeclared_read():
    """
    ``packages`` holds ``packages/hub``, so the suite reaches its own files through it.
    """
    record = record_reading("packages", "packages/hub/tests/test_a.py")

    assert (
        DeclaredReads().undeclared_paths(
            record=record, own_areas=(PurePosixPath("packages/hub"),)
        )
        == []
    )


def test_a_read_outside_every_declared_path_and_own_area_is_undeclared():
    """
    With ``plugin/skills`` and ``AGENTS.md`` declared and ``packages/hub`` its own::

        - ``plugin/skills/a/SKILL.md``: declared, under a declared directory
        - ``AGENTS.md``: declared
        - ``packages/hub/tests/test_a.py``: its own
        - ``plugin/hooks/hooks.json``: undeclared
        - ``docs/index.md``: undeclared
    """
    declared = DeclaredReads(
        paths=(PurePosixPath("plugin/skills"), PurePosixPath("AGENTS.md"))
    )
    record = record_reading(
        "plugin/skills/a/SKILL.md",
        "AGENTS.md",
        "packages/hub/tests/test_a.py",
        "plugin/hooks/hooks.json",
        "docs/index.md",
    )

    assert declared.undeclared_paths(
        record=record, own_areas=(PurePosixPath("packages/hub"),)
    ) == [
        PurePosixPath("docs/index.md"),
        PurePosixPath("plugin/hooks/hooks.json"),
    ]


@pytest.mark.parametrize(("declares_git", "undeclared"), [(False, True), (True, False)])
def test_a_read_through_git_is_undeclared_unless_the_suite_declares_it(
    declares_git, undeclared
):
    """
    ``.git/HEAD`` is how a suite reads the repository's history.
    """
    record = record_reading(git_record_paths=frozenset({PurePosixPath(".git/HEAD")}))

    assert (
        DeclaredReads(git=declares_git).reads_git_undeclared(record=record)
        == undeclared
    )


def test_the_report_lists_each_undeclared_read(repository: Path):
    """
    ``docs/index.md`` is outside what the suite declares, ``AGENTS.md`` is not.
    """
    record = record_reading("docs/index.md", "AGENTS.md")
    declared = DeclaredReads(paths=(PurePosixPath("AGENTS.md"),))

    report = record.report(own_areas=(), declared=declared)

    assert [line for line in report.splitlines() if line.startswith("- `")] == [
        "- `docs/index.md`"
    ]


# %% the record of one suite, joined over the shards that ran it


def test_a_record_holds_the_repository_paths_and_the_reads_through_git(
    repository: Path,
):
    """
    ``README.md`` is a repository path, ``.git/HEAD`` a read of git's own records, and
    ``run.log`` neither.
    """
    root = PurePosixPath(repository.as_posix())
    reads = SuiteReads(root=root, start_directory=root)
    reads.paths |= under(
        root,
        "README.md",
        "run.log",
        WorkspaceLocation.GIT_DIRECTORY / SymbolicReference.HEAD,
    )

    record = reads.record_of(
        suite=PurePosixPath("packages/hub/tests"), ran_every_test=True
    )

    assert (record.repository_paths, record.git_record_paths) == (
        frozenset(reads.repository_paths()),
        frozenset(reads.git_record_paths),
    )


def test_the_records_of_two_shards_join_into_the_reads_of_both():
    """
    Shard 0 read ``README.md`` and ``.git/HEAD``, shard 1 ``README.md`` and
    ``AGENTS.md`` and left one path unplaced; the suite read all three.
    """
    suite = PurePosixPath("packages/hub/tests")
    first = SuiteRecord(
        suite=suite,
        repository_paths=frozenset({PurePosixPath("README.md")}),
        git_record_paths=frozenset({PurePosixPath(".git/HEAD")}),
        unplaced_path_count=0,
        ran_every_test=True,
    )
    second = SuiteRecord(
        suite=suite,
        repository_paths=frozenset(
            {PurePosixPath("README.md"), PurePosixPath("AGENTS.md")}
        ),
        git_record_paths=frozenset(),
        unplaced_path_count=1,
        ran_every_test=True,
    )

    assert first.merged_with(other=second) == SuiteRecord(
        suite=suite,
        repository_paths=frozenset(
            {PurePosixPath("README.md"), PurePosixPath("AGENTS.md")}
        ),
        git_record_paths=frozenset({PurePosixPath(".git/HEAD")}),
        unplaced_path_count=1,
        ran_every_test=True,
    )


@pytest.mark.parametrize(
    ("first_ran_every_test", "second_ran_every_test", "joined_ran_every_test"),
    [(True, True, True), (True, False, False), (False, True, False)],
)
def test_two_shards_ran_every_test_only_when_both_did(
    first_ran_every_test, second_ran_every_test, joined_ran_every_test
):
    """
    A shard whose pytest stopped early leaves the suite's reads incomplete.
    """
    suite = PurePosixPath("packages/hub/tests")
    first = SuiteRecord(
        suite=suite,
        repository_paths=frozenset(),
        git_record_paths=frozenset(),
        unplaced_path_count=0,
        ran_every_test=first_ran_every_test,
    )
    second = SuiteRecord(
        suite=suite,
        repository_paths=frozenset(),
        git_record_paths=frozenset(),
        unplaced_path_count=0,
        ran_every_test=second_ran_every_test,
    )

    assert first.merged_with(other=second).ran_every_test == joined_ran_every_test


def test_a_record_written_into_a_directory_reads_back_the_same(tmp_path: Path):
    """
    A shard writes its records for the run that joins them.
    """
    record = SuiteRecord(
        suite=PurePosixPath("packages/hub/tests"),
        repository_paths=frozenset({PurePosixPath("README.md")}),
        git_record_paths=frozenset({PurePosixPath(".git/HEAD")}),
        unplaced_path_count=2,
        ran_every_test=True,
    )

    record.write(directory=tmp_path)

    assert [SuiteRecord.read(path=path) for path in tmp_path.iterdir()] == [record]


# %% a traced run


@pytest.mark.skipif(CANNOT_TRACE, reason="this run cannot start a tracer")
def test_a_traced_program_reports_its_status_and_the_files_it_read(repository: Path):
    """
    ``cat README.md`` run in the repository reads ``README.md`` and passes.
    """
    TextFile(path=repository / "README.md").write(text="read me\n")
    call = ProgramCall(program="cat", arguments=("README.md",))

    traced = ReadTracer(root=repository).run(
        call=call, variables=dict(os.environ), directory=repository
    )

    assert (traced.exit_status, traced.reads.repository_paths()) == (
        0,
        [PurePosixPath("README.md")],
    )


@pytest.mark.skipif(CANNOT_TRACE, reason="this run cannot start a tracer")
def test_a_word_the_traced_program_was_called_with_is_a_probe(repository: Path):
    """
    ``stat auto`` looks up ``auto`` only because it was given the word.
    """
    call = ProgramCall(program="stat", arguments=("auto",))

    traced = ReadTracer(root=repository).run(
        call=call, variables=dict(os.environ), directory=repository
    )

    assert PurePosixPath(repository.as_posix(), "auto") in traced.reads.tool_probes
