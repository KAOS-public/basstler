"""
Tests for recording the repository paths a suite's processes open and look up.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path, PurePosixPath

import pytest

from basstler.locations import WorkspaceLocation
from basstler.program_call import ProgramCall
from basstler.suite_reads import ReadTracer, SuiteReads, SuiteRecord
from basstler.text_file import TextFile

from basstler_testing.constants.paths import StraceTrace, SystemFile

TRACED_ROOT = PurePosixPath("/workspace")
"""
The root every trace of the dataset names its paths under.
"""

TRACER_FIELD = "TracerPid:"
"""
The field of a process's status naming the process tracing it.
"""

NO_TRACER = "0"
"""
What :data:`TRACER_FIELD` holds for a process no tracer follows.
"""


def reads_of(trace: StraceTrace) -> SuiteReads:
    """
    :return: The reads recorded from *trace*, for a suite started at the root.
    """
    reads = SuiteReads(TRACED_ROOT, TRACED_ROOT)
    for line in TextFile(trace.value).read().splitlines():
        reads.record(line)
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
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    TextFile(tmp_path / ".gitignore").write("*.log\n")
    return tmp_path


def test_the_repository_paths_leave_out_what_git_ignores_and_its_own_records(
    repository: Path,
):
    """
    No change can hold ``run.log`` or ``.git/config``, so they are no reads to declare.
    """
    root = PurePosixPath(repository.as_posix())
    reads = SuiteReads(root, root)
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
    reads = SuiteReads(root, root)
    reads.paths |= {root / "README.md", root / "two\nlines.log"}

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
    reads = SuiteReads(root, root)
    reads.paths |= under(
        root,
        WorkspaceLocation.GIT_DIRECTORY / "HEAD",
        WorkspaceLocation.GIT_DIRECTORY / "index",
    )

    report = reads.record_of(
        PurePosixPath("packages/hub/tests"), ran_every_test=True
    ).report(())

    assert "2 paths in git's own records" in report.splitlines()[2]


def test_the_report_counts_the_reads_outside_the_suites_own_areas(repository: Path):
    """
    Two files of ``plugin/skills/a`` and the root's ``AGENTS.md`` are outside
    ``packages/hub``, whose own read is only counted.
    """
    root = PurePosixPath(repository.as_posix())
    reads = SuiteReads(root, root)
    reads.paths |= under(
        root,
        "packages/hub/tests/test_a.py",
        "plugin/skills/a/SKILL.md",
        "plugin/skills/a/reference.md",
        "AGENTS.md",
    )

    report = reads.record_of(
        PurePosixPath("packages/hub/tests"), ran_every_test=True
    ).report((PurePosixPath("packages/hub"),))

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
    reads = SuiteReads(root, root)
    reads.paths |= under(root, "AGENTS.md")

    report = reads.record_of(
        PurePosixPath("packages/hub/tests"), ran_every_test=True
    ).report(())

    assert (
        report.splitlines()[4].startswith("<details>"),
        report.split()[-1],
    ) == (True, "</details>")


# %% the record of one suite, joined over the shards that ran it


def test_a_record_holds_the_repository_paths_and_the_reads_through_git(
    repository: Path,
):
    """
    ``README.md`` is a repository path, ``.git/HEAD`` a read of git's own records, and
    ``run.log`` neither.
    """
    root = PurePosixPath(repository.as_posix())
    reads = SuiteReads(root, root)
    reads.paths |= under(
        root, "README.md", "run.log", WorkspaceLocation.GIT_DIRECTORY / "HEAD"
    )

    record = reads.record_of(PurePosixPath("packages/hub/tests"), ran_every_test=True)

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
        suite,
        frozenset({PurePosixPath("README.md")}),
        frozenset({PurePosixPath(".git/HEAD")}),
        0,
        True,
    )
    second = SuiteRecord(
        suite,
        frozenset({PurePosixPath("README.md"), PurePosixPath("AGENTS.md")}),
        frozenset(),
        1,
        True,
    )

    assert first.merged_with(second) == SuiteRecord(
        suite,
        frozenset({PurePosixPath("README.md"), PurePosixPath("AGENTS.md")}),
        frozenset({PurePosixPath(".git/HEAD")}),
        1,
        True,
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
    first = SuiteRecord(suite, frozenset(), frozenset(), 0, first_ran_every_test)
    second = SuiteRecord(suite, frozenset(), frozenset(), 0, second_ran_every_test)

    assert first.merged_with(second).ran_every_test == joined_ran_every_test


def test_a_record_written_into_a_directory_reads_back_the_same(tmp_path: Path):
    """
    A shard writes its records for the run that joins them.
    """
    record = SuiteRecord(
        PurePosixPath("packages/hub/tests"),
        frozenset({PurePosixPath("README.md")}),
        frozenset({PurePosixPath(".git/HEAD")}),
        2,
        True,
    )

    record.write(tmp_path)

    assert [SuiteRecord.read(path) for path in tmp_path.iterdir()] == [record]


# %% a traced run


def traced() -> bool:
    """
    :return: Whether a tracer follows this process, which keeps it from starting one.
    """
    status = TextFile(SystemFile.PROCESS_STATUS.value).read().splitlines()
    (tracer,) = (line for line in status if line.startswith(TRACER_FIELD))
    return tracer.removeprefix(TRACER_FIELD).strip() != NO_TRACER


@pytest.mark.skipif(
    shutil.which("strace") is None
    or not SystemFile.PROCESS_STATUS.value.exists()
    or traced(),
    reason="strace is not installed, the system shows no process status, or this run "
    "is traced already",
)
def test_a_traced_program_reports_its_status_and_the_files_it_read(repository: Path):
    """
    ``cat README.md`` run in the repository reads ``README.md`` and passes.
    """
    TextFile(repository / "README.md").write("read me\n")
    call = ProgramCall("cat", ("README.md",))

    traced = ReadTracer(repository).run(call, dict(os.environ), repository)

    assert (traced.exit_status, traced.reads.repository_paths()) == (
        0,
        [PurePosixPath("README.md")],
    )
