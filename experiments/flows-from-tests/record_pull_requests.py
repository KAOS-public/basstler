"""
Run the tool's steps on merged pull requests and keep what each recorded, so that every
number of the report can be computed again without running a test.

Usage: python experiments/flows-from-tests/record_pull_requests.py <directory> <number>...
"""

from __future__ import annotations

import pickle
import sys
import time
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from basstler.flows_from_tests.changed_functions import FunctionChangeKind
from basstler.flows_from_tests.pull_request_flows import (
    ComparedFlow,
    Observation,
    PullRequestFlows,
)
from basstler.flows_from_tests.test_choice import (
    CandidateTest,
    CoverageFirst,
    EntryFirst,
)
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit

# %% what is kept


@dataclass(frozen=True, kw_only=True)
class PullRequestRecord:
    """
    Everything one pull request's measures are computed from.
    """

    number: int
    """
    The pull request's number.
    """

    base: str
    """
    The commit it starts from.
    """

    head: str
    """
    The commit it was merged as.
    """

    observation: Observation
    """
    What the surveyed tests ran.
    """

    chosen: dict[str, tuple[CandidateTest, ...]]
    """
    The tests each way of choosing picks, by the way's name.
    """

    flows: dict[str, tuple[ComparedFlow, ...]]
    """
    Their flows, by the way's name.
    """

    seconds: float
    """
    How long the tool's own steps took, with one way of choosing.
    """

    reached_by_any_test: frozenset[str]
    """
    The changed functions that any test of the whole suites runs.
    """


# %% recording


def merge_commit_of(git: GitCommandRunner, number: int) -> str:
    """
    :return: The commit on the main branch that merged the pull request.
    """
    history = git.run("log", "--first-parent", "--format=%H %s", "origin/main")
    return next(
        line.split()[0] for line in history.splitlines() if f"#{number} " in line
    )


def record(git: GitCommandRunner, number: int) -> PullRequestRecord:
    """
    :return: What the pull request's tests ran.
    """
    head = merge_commit_of(git, number)
    base = git.commit_at(reference=f"{head}^1")
    started = time.monotonic()
    flows = PullRequestFlows(
        git=git, base=GitCommit(object_hash=base), head=GitCommit(object_hash=head)
    )
    chosen, drawn = {}, {}
    with ExitStack() as removal:
        base_copy, head_copy = flows.copies(removal=removal)
        observation = flows.observation(base=base_copy, head=head_copy)
        seconds = 0.0
        for choice in (EntryFirst(), CoverageFirst()):
            name = type(choice).__name__
            chosen[name] = choice.chosen(candidates=observation.candidates)
            drawn[name] = flows.flows(
                tests=tuple(each.identifier for each in chosen[name]),
                base=base_copy,
                head=head_copy,
            )
            seconds = seconds or time.monotonic() - started
        reached = set(observation.reached_names)
        for kind, copy in (("head", head_copy), ("base", base_copy)):
            is_base = kind == "base"
            missing: set[PurePosixPath] = {
                function.path
                for name, function in flows.change.functions.items()
                if name not in reached
                and (function.kind is FunctionChangeKind.REMOVED) == is_base
            }
            paths = flows.change.base_names if is_base else {}
            for test in flows.survey(copy=copy, paths=missing, whole=True):
                reached |= test.tree.renamed(paths=paths).functions & set(
                    flows.change.functions
                )
    return PullRequestRecord(
        number=number,
        base=base,
        head=head,
        observation=observation,
        chosen=chosen,
        flows=drawn,
        seconds=seconds,
        reached_by_any_test=frozenset(reached),
    )


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    directory.mkdir(parents=True, exist_ok=True)
    for argument in sys.argv[2:]:
        kept = record(GitCommandRunner(working_directory=Path.cwd()), int(argument))
        (directory / f"{argument}.pickle").write_bytes(pickle.dumps(kept))
        print(
            argument,
            f"{kept.seconds:.0f}s",
            f"changed {len(kept.observation.change.functions)}",
            f"reached {len(kept.observation.reached_names)}",
            f"by any test {len(kept.reached_by_any_test)}",
            flush=True,
        )
