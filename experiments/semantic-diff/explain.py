"""
Finds the actions of pull requests of a sample and writes them down as JSON.

``python explain.py <directory of clones> <sample file> <directory to write to>``, with
the harmless-edits experiment's directory on the import path.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from basstler.text_file import UTF_8, TextFile

from sample import DrawnPullRequest, Sample
from semantic_diff.action import Recognition
from semantic_diff.change import PythonChange
from semantic_diff.explanation import ExplanationSearch
from semantic_diff.records import ExplainedPullRequest
from semantic_diff.repository import CommittedRepository
from semantic_diff.unexplained import Unexplained

# %% one pull request


def explained(pull_request: DrawnPullRequest, clones: Path) -> ExplainedPullRequest:
    """
    :param pull_request: A pull request.
    :param clones: The directory holding a clone of each project.
    :return: Its actions and what is new.
    """
    started = time.perf_counter()
    commits = pull_request.commits(clones)
    change = PythonChange(commits)
    repository = CommittedRepository(commits)
    explanation = ExplanationSearch(change.base, change.head, repository).explanation()
    reached = explanation.replay(change.base)
    rest = Unexplained(Recognition(reached, change.head))
    return ExplainedPullRequest(
        pull_request.identifier,
        round(time.perf_counter() - started, 2),
        explanation.record,
        rest.new_definitions,
    )


# %% all of them


@dataclass(frozen=True)
class SampleRun:
    """
    A run over a whole sample, each pull request in a process of its own so that a crash
    of one is recorded and stops no other.
    """

    clones: Path
    """
    The directory holding a clone of each project.
    """

    sample_path: Path
    """
    The file listing the pull requests.
    """

    output: Path
    """
    The directory to write to.
    """

    longest_seconds: int = 3600
    """
    How long one pull request may take before it counts as a crash.
    """

    process_count: int = 2
    """
    How many pull requests are explained at the same time.
    """

    longest_failure: int = 3000
    """
    How many characters of a crash are kept.
    """

    @property
    def sample(self) -> Sample:
        """
        The pull requests.
        """
        return Sample.from_json(json.loads(TextFile(self.sample_path).read()))

    def explain_one(self, identifier: str) -> None:
        """
        Explain one pull request in this process.

        :param identifier: The pull request.
        """
        for pull_request in self.sample.pull_requests:
            if pull_request.identifier == identifier:
                explained(pull_request, self.clones).write_to(self.output)

    def explain_apart(self, identifier: str) -> str:
        """
        Explain one pull request in a new process, and record it when that crashes.

        :param identifier: The pull request.
        :return: One line saying how it went.
        """
        started = time.perf_counter()
        completed = subprocess.run(
            [
                "timeout",
                str(self.longest_seconds),
                sys.executable,
                __file__,
                str(self.clones),
                str(self.sample_path),
                str(self.output),
                "--only",
                identifier,
            ],
            capture_output=True,
            encoding=UTF_8,
        )
        seconds = round(time.perf_counter() - started, 2)
        if completed.returncode == 0:
            return f"{identifier}: {seconds} s"
        failure = (
            f"exit status {completed.returncode}\n"
            f"{completed.stderr[-self.longest_failure :]}"
        )
        ExplainedPullRequest(identifier, seconds, failure=failure).write_to(self.output)
        return f"{identifier}: CRASH after {seconds} s"

    def explain_all(self) -> None:
        """
        Explain every pull request of the sample.
        """
        identifiers = [one.identifier for one in self.sample.pull_requests]
        with ThreadPoolExecutor(self.process_count) as pool:
            for line in pool.map(self.explain_apart, identifiers):
                print(line, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("clones", type=Path)
    parser.add_argument("sample", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--only", metavar="IDENTIFIER")
    arguments = parser.parse_args()
    run = SampleRun(arguments.clones, arguments.sample, arguments.output)
    if arguments.only:
        run.explain_one(arguments.only)
    else:
        run.explain_all()
