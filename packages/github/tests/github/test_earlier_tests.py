"""
Tests for :mod:`basstler.github.earlier_tests`: what a run of a pull request's tests may
leave out because an earlier one passed it, and the check that nothing was left
untested.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import Any

import pytest

from basstler.affected_tests import Resolution, SuiteRun
from basstler.environment import GitHubActionsVariable
from basstler.git.commit import GitCommit
from basstler.github import earlier_tests
from basstler.github.earlier_tests import EarlierTestsOutput, ShardedRun
from basstler.github.environment import GitHubActionsOutputVariable
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.locations import SuiteWorkflowLocation
from basstler.github.repository import Repository
from basstler.github.run_listing import RunListing
from basstler.github.workflow_run import RunJobPage
from basstler.package_map import Workspace
from basstler.text_file import TextFile
from basstler_testing.constants.paths import RepositoryLocation
from basstler_testing.github.recorded_client import RecordedGitHubClient

REPOSITORY = Repository(owner="owner", name="project")
HEAD = "a" * 40
BASE = "b" * 40
TESTED = f"Tests {HEAD} on {BASE} in 4 shard(s): packages/core/tests"
READY_RUN = 50
DRAFT_RUN = 40

# %% runs as GitHub lists them


@dataclass(frozen=True, kw_only=True)
class ListedShards:
    """
    A run of the tests, listed the way GitHub does.
    """

    run: int
    """
    The run's number.
    """

    conclusions: Mapping[tuple[Resolution, int], str | None] = field(
        default_factory=dict
    )
    """
    How each shard it ran ended, by the versions it installed and its number.
    """

    further_shards: tuple[tuple[tuple[Resolution, int], str], ...] = ()
    """
    How each further job of a shard already listed ended.
    """

    tested: str = TESTED
    """
    The name of the step recording what it tests.
    """

    commit: str = HEAD
    """
    Its head commit.
    """

    workflow: Path = SuiteWorkflowLocation.TESTS
    """
    The workflow it is a run of.
    """

    def end_shard(
        self, *, resolution: Resolution, shard: int, conclusion: str | None
    ) -> ListedShards:
        """
        :return: This run with one shard ended as *conclusion*.
        """
        return replace(
            self,
            conclusions={**self.conclusions, (resolution, shard): conclusion},
        )

    def leave_shard_out(self, *, resolution: Resolution, shard: int) -> ListedShards:
        """
        :return: This run with one shard never listed.
        """
        return replace(
            self,
            conclusions={
                key: conclusion
                for key, conclusion in self.conclusions.items()
                if key != (resolution, shard)
            },
        )

    def list_again(
        self, *, resolution: Resolution, shard: int, conclusion: str
    ) -> ListedShards:
        """
        :return: This run with a further job of one shard's name, ended as *conclusion*.
        """
        return replace(
            self,
            further_shards=(*self.further_shards, ((resolution, shard), conclusion)),
        )

    def listing_entry(self) -> dict[str, Any]:
        """
        :return: Its entry in the listing of runs.
        """
        return {
            "id": self.run,
            "head_sha": self.commit,
            "conclusion": "success",
            "html_url": REPOSITORY.workflow_run_url(run=self.run),
            "path": self.workflow.as_posix(),
            "created_at": "2026-12-24T13:19:28Z",
        }

    def jobs_page(self) -> dict[str, Any]:
        """
        :return: The listing of its jobs.
        """
        usage = {
            "id": 1,
            "name": "Actions usage",
            "conclusion": "success",
            "steps": [{"name": "Set up job"}, {"name": self.tested}],
        }
        shards = [
            {
                "id": number,
                "name": "pytest on Python 3.99"
                + ShardedRun.shard_job_name_ending(resolution=resolution, shard=shard),
                "conclusion": conclusion,
            }
            for number, ((resolution, shard), conclusion) in enumerate(
                (*self.conclusions.items(), *self.further_shards), start=2
            )
        ]
        return {"jobs": [usage, *shards]}


def passed(*resolutions: Resolution, run: int, shard_count: int = 4) -> ListedShards:
    """
    :return: A run in which every shard of *resolutions* passed.
    """
    return ListedShards(
        run=run,
        conclusions={
            (resolution, shard): "success"
            for resolution in resolutions
            for shard in range(shard_count)
        },
    )


DRAFT = passed(Resolution.LOCKED, run=DRAFT_RUN)
"""
A draft's run, which leaves the lowest versions out.
"""

READY = ListedShards(run=READY_RUN)
"""
The run of the draft marked ready, before any shard started.
"""


@pytest.fixture
def written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TextFile:
    """
    :return: The file the step's outputs go to, in a checkout of this repository.
    """
    output = TextFile(path=tmp_path / "output.txt")
    output.write(text="")
    summary = TextFile(path=tmp_path / "summary.md")
    summary.write(text="")
    monkeypatch.setenv(GitHubActionsOutputVariable.OUTPUT, output.path.as_posix())
    monkeypatch.setenv(GitHubActionsVariable.STEP_SUMMARY, summary.path.as_posix())
    monkeypatch.chdir(RepositoryLocation.ROOT.value)
    return output


def answer_with(monkeypatch: pytest.MonkeyPatch, *runs: ListedShards) -> None:
    """
    Have the commands read *runs*, newest first, instead of calling GitHub.
    """
    listing = RunListing.pull_request_runs_path(
        repository=REPOSITORY, commit=GitCommit(object_hash=HEAD)
    )
    client = RecordedGitHubClient(
        responses={
            listing: {"workflow_runs": [run.listing_entry() for run in runs]},
            **{
                RunJobPage.path(repository=REPOSITORY, run=run.run): run.jobs_page()
                for run in runs
            },
        }
    )
    monkeypatch.setattr(earlier_tests, "GitHubRestClient", lambda: client)


def find(*, tested: str = TESTED, one_shard: bool = False) -> None:
    """
    Look for an earlier run as the run of the draft marked ready does.
    """
    earlier_tests.find(
        repository=REPOSITORY,
        run=READY_RUN,
        commit=GitCommit(object_hash=HEAD),
        tested=tested,
        one_shard=one_shard,
    )


def relying_on(run: int, *resolutions: Resolution) -> str:
    """
    :return: The outputs leaving *resolutions* to *run*.
    """
    names = " ".join(resolution.command_line_name for resolution in resolutions)
    return f"{EarlierTestsOutput.RUN}={run}\n{EarlierTestsOutput.RESOLUTIONS}={names}\n"


# %% what an earlier run leaves out


def test_a_draft_marked_ready_with_nothing_changed_leaves_out_what_it_passed(
    written: TextFile, monkeypatch: pytest.MonkeyPatch
):
    """
    The draft's run left the lowest versions out, so they are all that is left.
    """
    answer_with(monkeypatch, READY, DRAFT)

    find()

    assert written.read() == relying_on(DRAFT_RUN, Resolution.LOCKED)


def test_a_draft_that_ran_both_leaves_both_out(
    written: TextFile, monkeypatch: pytest.MonkeyPatch
):
    """
    A draft changing a requirement runs both, and nothing is left when both passed.
    """
    answer_with(monkeypatch, passed(*Resolution, run=DRAFT_RUN))

    find()

    assert written.read() == relying_on(DRAFT_RUN, *Resolution)


def test_only_the_resolution_whose_every_shard_passed_is_left_out(
    written: TextFile, monkeypatch: pytest.MonkeyPatch
):
    """
    One failed shard has every shard of its resolution run again.
    """
    draft = passed(*Resolution, run=DRAFT_RUN)
    answer_with(
        monkeypatch,
        draft.end_shard(resolution=Resolution.LOCKED, shard=3, conclusion="failure"),
    )

    find()

    assert written.read() == relying_on(DRAFT_RUN, Resolution.LOWEST_DIRECT)


@pytest.mark.parametrize(
    "runs",
    [
        pytest.param((), id="no earlier run"),
        pytest.param((replace(DRAFT, commit="c" * 40),), id="another head"),
        pytest.param(
            (replace(DRAFT, tested=TESTED.replace(BASE, "c" * 40)),),
            id="another base",
        ),
        pytest.param((replace(DRAFT, tested=f"{TESTED} more"),), id="more suites"),
        pytest.param((replace(DRAFT, tested=TESTED[:-6]),), id="fewer suites"),
        pytest.param((replace(DRAFT, tested="Set up job"),), id="no record"),
        pytest.param(
            (replace(DRAFT, workflow=Path(".github/workflows/other.yml")),),
            id="another workflow",
        ),
        pytest.param((replace(DRAFT, run=READY_RUN),), id="this run itself"),
        pytest.param((replace(DRAFT, run=READY_RUN + 1),), id="a later run"),
        pytest.param(
            (replace(READY, run=DRAFT_RUN + 1), DRAFT),
            id="a run in between passed nothing",
        ),
        pytest.param(
            (DRAFT.leave_shard_out(resolution=Resolution.LOCKED, shard=2),),
            id="a missing shard",
        ),
        pytest.param(
            (
                DRAFT.list_again(
                    resolution=Resolution.LOCKED, shard=2, conclusion="failure"
                ),
            ),
            id="a failed shard under the name of one that passed",
        ),
        *(
            pytest.param(
                (
                    DRAFT.end_shard(
                        resolution=Resolution.LOCKED, shard=2, conclusion=conclusion
                    ),
                ),
                id=f"a shard ended as {conclusion}",
            )
            for conclusion in (
                "failure",
                "cancelled",
                "timed_out",
                "skipped",
                "neutral",
                None,
            )
        ),
    ],
)
def test_anything_short_of_a_pass_on_the_same_code_leaves_nothing_out(
    written: TextFile,
    monkeypatch: pytest.MonkeyPatch,
    runs: tuple[ListedShards, ...],
):
    """
    Every shard runs when no output is written.
    """
    answer_with(monkeypatch, *runs)

    find()

    assert written.read() == ""


def test_a_run_that_could_not_say_what_it_tests_leaves_nothing_out(
    written: TextFile, monkeypatch: pytest.MonkeyPatch
):
    """
    Two runs without a description do not match each other.
    """
    answer_with(monkeypatch, replace(DRAFT, tested=""))

    find(tested="")

    assert written.read() == ""


def test_an_answer_github_refuses_writes_nothing(
    written: TextFile, monkeypatch: pytest.MonkeyPatch
):
    """
    The step fails, and every shard runs.
    """
    monkeypatch.setattr(earlier_tests, "GitHubRestClient", RecordedGitHubClient)

    with pytest.raises(GitHubRequestFailed):
        find()

    assert written.read() == ""


@pytest.mark.parametrize(
    ("one_shard", "outputs"),
    [(True, relying_on(DRAFT_RUN, Resolution.LOCKED)), (False, "")],
)
def test_one_shard_is_enough_only_where_one_runs_every_suite(
    written: TextFile, monkeypatch: pytest.MonkeyPatch, one_shard: bool, outputs: str
):
    """
    A lone first shard is a pass only where the others are not needed.
    """
    answer_with(monkeypatch, passed(Resolution.LOCKED, run=DRAFT_RUN, shard_count=1))

    find(one_shard=one_shard)

    assert written.read() == outputs


# %% the check that nothing was left untested


def confirm(*, tested: str = TESTED, one_shard: bool = False) -> None:
    """
    Check the run of the draft marked ready, which relies on the draft's.
    """
    earlier_tests.confirm(
        repository=REPOSITORY,
        run=READY_RUN,
        earlier_run=DRAFT_RUN,
        tested=tested,
        one_shard=one_shard,
    )


LOWEST_NOW = passed(Resolution.LOWEST_DIRECT, run=READY_RUN)
"""
The run of the draft marked ready, having run what the draft left out.
"""


def test_the_summary_names_the_run_that_passed_each_resolution(
    written: TextFile, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    A pass that relies on an earlier run says which.
    """
    answer_with(monkeypatch, LOWEST_NOW, DRAFT)

    confirm()

    assert TextFile(path=tmp_path / "summary.md").read() == (
        f"- The locked versions: {REPOSITORY.workflow_run_url(run=DRAFT_RUN)}\n"
        f"- The lowest-direct versions: {REPOSITORY.workflow_run_url(run=READY_RUN)}\n"
    )


@pytest.mark.parametrize(
    ("ready", "draft"),
    [
        pytest.param(READY, DRAFT, id="the lowest versions never ran"),
        pytest.param(
            LOWEST_NOW.leave_shard_out(resolution=Resolution.LOWEST_DIRECT, shard=0),
            DRAFT,
            id="a shard is missing now",
        ),
        pytest.param(
            LOWEST_NOW,
            DRAFT.end_shard(
                resolution=Resolution.LOCKED, shard=1, conclusion="failure"
            ),
            id="a shard failed earlier",
        ),
        pytest.param(
            LOWEST_NOW,
            DRAFT.end_shard(
                resolution=Resolution.LOCKED, shard=1, conclusion="cancelled"
            ),
            id="a shard was cancelled earlier",
        ),
        pytest.param(
            LOWEST_NOW,
            DRAFT.list_again(
                resolution=Resolution.LOCKED, shard=1, conclusion="failure"
            ),
            id="a failed shard under the name of one that passed earlier",
        ),
        pytest.param(
            LOWEST_NOW,
            replace(DRAFT, tested=TESTED.replace(BASE, "c" * 40)),
            id="the earlier run tested another base",
        ),
        pytest.param(
            LOWEST_NOW.end_shard(
                resolution=Resolution.LOCKED, shard=0, conclusion="success"
            ),
            DRAFT.leave_shard_out(resolution=Resolution.LOCKED, shard=0),
            id="a resolution is split over both runs",
        ),
    ],
)
def test_a_shard_that_neither_ran_nor_passed_before_fails_the_check(
    written: TextFile,
    monkeypatch: pytest.MonkeyPatch,
    ready: ListedShards,
    draft: ListedShards,
):
    """
    Each resolution needs every one of its shards passed within one run.
    """
    answer_with(monkeypatch, ready, draft)

    with pytest.raises(SystemExit) as ended:
        confirm()

    assert ended.value.code not in (None, 0)


def test_a_run_that_could_not_say_what_it_tests_relies_on_none(
    written: TextFile, monkeypatch: pytest.MonkeyPatch
):
    """
    Two runs without a description do not match each other.
    """
    answer_with(monkeypatch, LOWEST_NOW, replace(DRAFT, tested=""))

    with pytest.raises(SystemExit):
        confirm(tested="")


ONE_SHARD_EACH = (
    passed(Resolution.LOWEST_DIRECT, run=READY_RUN, shard_count=1),
    passed(Resolution.LOCKED, run=DRAFT_RUN, shard_count=1),
)
"""
The two runs where one shard is enough for the chosen suites.
"""


def test_one_shard_of_each_resolution_passes_the_check_where_one_is_enough(
    written: TextFile, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    The other shards were never started, so none is asked for.
    """
    answer_with(monkeypatch, *ONE_SHARD_EACH)

    confirm(one_shard=True)

    assert "not passed" not in TextFile(path=tmp_path / "summary.md").read()


def test_one_shard_of_each_resolution_fails_the_check_where_every_one_is_needed(
    written: TextFile, monkeypatch: pytest.MonkeyPatch
):
    """
    The first shard's pass says nothing about the others.
    """
    answer_with(monkeypatch, *ONE_SHARD_EACH)

    with pytest.raises(SystemExit):
        confirm()


# %% what a run says it tests


@pytest.mark.parametrize(("one_shard", "shard_count"), [(True, 1), (False, 4)])
def test_a_run_says_how_many_shards_it_runs(
    written: TextFile, one_shard: bool, shard_count: int
):
    """
    A run of one shard and a run of every shard never read as the same.
    """
    earlier_tests.describe(
        head=GitCommit(object_hash=HEAD),
        base=GitCommit(object_hash=BASE),
        one_shard=one_shard,
        root=RepositoryLocation.ROOT.value,
    )

    assert f" in {shard_count} shard(s): " in written.read()


def described(written: TextFile, *, head: str, base: str, root: Path) -> str:
    """
    :return: What a run of *head* merged onto *base* writes that it tests.
    """
    written.write(text="")
    earlier_tests.describe(
        head=GitCommit(object_hash=head), base=GitCommit(object_hash=base), root=root
    )
    return written.read()


def test_a_run_names_its_commits_its_shards_and_its_suites(
    written: TextFile, monkeypatch: pytest.MonkeyPatch
):
    """
    A changed file no suite declares reading chooses only the suites reading through
    git, and a changed lock every one.
    """
    root = RepositoryLocation.ROOT.value
    run = SuiteRun(workspace=Workspace(root=root))
    chosen = [
        [suite for suite in run.suites if run.declared_reads_of(suite=suite).git],
        run.suites,
    ]
    answers = []
    for changed in ("read-by-no-suite.txt", "uv.lock"):
        monkeypatch.setattr(
            earlier_tests.SuiteSelection,
            "changed_files_since",
            staticmethod(
                lambda *, revision, root, changed=changed: (PurePosixPath(changed),)
            ),
        )
        answers.append(described(written, head=HEAD, base=BASE, root=root))

    assert answers == [
        f"{EarlierTestsOutput.TESTED}=Tests {HEAD} on {BASE} in 4 shard(s): "
        + " ".join(run.suite_directory(suite=suite).as_posix() for suite in suites)
        + "\n"
        for suites in chosen
    ]
