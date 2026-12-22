"""
Counts, for each of the last merged pull requests, the tests that run a function it
changed, beside the tests of every distribution its files can affect.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

from copies import basstler_copy
from pilot import Pilot, PilotFolder
from questions import QuestionDraw


@dataclass(frozen=True)
class PullRequestReach:
    """
    How many tests one merged pull request concerns.
    """

    pull_request_number: int
    """
    Its number.
    """

    changed_functions: tuple[str, ...]
    """
    The source functions it added or changed that the measured commit still names.
    """

    functions_no_test_runs: tuple[str, ...]
    """
    Those none of the recorded tests ran.
    """

    groups: tuple[str, ...]
    """
    The groups with a test that ran one of them.
    """

    tests_running_them: int
    """
    How many recorded tests ran one of them.
    """

    tests_of_affected_distributions: int
    """
    How many tests the distributions hold that its files can affect, by basstler's own
    rule.
    """

    all_tests: int
    """
    How many tests were recorded.
    """


@dataclass(frozen=True)
class MergedPullRequests:
    """
    The last pull requests merged into the measured commit.
    """

    draw: QuestionDraw
    """
    The recorded copy.
    """

    comparisons: Path
    """
    The folder holding the catalogue's comparison of each, named by its merge commit.
    """

    count: int
    """
    How many merges are read.
    """

    def git(self, *arguments: str) -> str:
        """
        What a git command prints in the copy.
        """
        return subprocess.run(
            ["git", *arguments],
            cwd=self.draw.copy.root,
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout

    def measure(self) -> Iterator[PullRequestReach]:
        """
        The reach of each, the newest first.
        """
        merges = self.git(
            "log",
            "--first-parent",
            "--merges",
            f"-{self.count}",
            "--format=%H %P %s",
        )
        for merge in merges.splitlines():
            head, base, *_ = merge.split(" ")
            number = merge.partition("#")[2].partition(" ")[0]
            yield self.reach(int(number), base=base, head=head)

    def reach(self, number: int, *, base: str, head: str) -> PullRequestReach:
        """
        The reach of one pull request.
        """
        comparison = json.loads(
            (self.comparisons / f"cmp-{head[:8]}.json").read_text(encoding="utf-8")
        )
        changed = {
            change["qualified_name"]
            for change in comparison["changes"]
            if change["head"]
            and change["kind"] in ("function", "method")
            and self.draw.is_in_sources(change["head"])
        }
        functions = self.draw.record.functions_by_test
        ran = frozenset().union(*functions.values())
        running = {
            group: [
                test for test in tests if functions.get(test, frozenset()) & changed
            ]
            for group, tests in self.draw.passing.items()
        }
        affected = subprocess.run(
            [self.draw.copy.python, "-m", "basstler.affected_tests"],
            cwd=self.draw.copy.root,
            input=self.git("diff", "--name-only", base, head),
            capture_output=True,
            encoding="utf-8",
            check=True,
        )
        directories = (affected.stdout + affected.stderr).split()
        return PullRequestReach(
            pull_request_number=number,
            changed_functions=tuple(sorted(changed)),
            functions_no_test_runs=tuple(sorted(changed - ran)),
            groups=tuple(sorted(group for group, tests in running.items() if tests)),
            tests_running_them=sum(map(len, running.values())),
            tests_of_affected_distributions=sum(
                len(tests)
                for group, tests in self.draw.passing.items()
                if any(name.startswith(f"packages/{group}/") for name in directories)
            ),
            all_tests=sum(map(len, self.draw.passing.values())),
        )


def main() -> None:
    """
    Print the reach of the last merged pull requests of basstler as JSON.
    """
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("copy", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("comparisons", type=Path)
    parser.add_argument("--count", type=int, default=24)
    options = parser.parse_args()
    draw = Pilot(
        copy=basstler_copy(options.copy), folder=PilotFolder(options.folder)
    ).draw()
    pull_requests = MergedPullRequests(
        draw=draw, comparisons=options.comparisons, count=options.count
    )
    print(json.dumps([asdict(reach) for reach in pull_requests.measure()], indent=2))


if __name__ == "__main__":
    main()
