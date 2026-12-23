"""
Finds what the measured rules would have said of past pull requests before their first
review.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterator
from pathlib import Path

from basstler.code_rules.repository_source import RepositorySource
from basstler.git.commands import GitCommandRunner

from measurement import ExperimentFile, Record, measured_checkers

# %% what is read and written


class PullRequest(Record):
    """
    A merged pull request.
    """

    number: int
    """
    Its number.
    """

    reviewed_commit: str
    """
    The commit its first review was of.
    """

    merge_commit: str
    """
    The commit that merged it.
    """


class PullRequestFinding(Record):
    """
    A place in the lines a pull request added that a rule reports before the review.
    """

    number: int
    """
    The pull request's number.
    """

    rule: str
    """
    The rule it breaks.
    """

    path: str
    """
    Its file.
    """

    first_line: int
    """
    Its first line at the reviewed commit.
    """

    description: str
    """
    What the checker says.
    """

    is_gone_when_merged: bool
    """
    Whether the merged code no longer has it.
    """


# %% the lines added


def added_lines(
    *, git: GitCommandRunner, base: str, commit: str
) -> dict[str, set[int]]:
    """
    :param base: The commit a change starts from.
    :param commit: The commit it ends at.
    :return: The numbers of the lines it adds, by the Python file they are in.
    """
    difference = git.run(
        "diff", "--unified=0", "--no-color", "--no-ext-diff", base, commit, "--", "*.py"
    )
    added: dict[str, set[int]] = {}
    path = ""
    for line in difference.splitlines():
        if line.startswith("+++ "):
            path = line.removeprefix("+++ b/")
        if line.startswith("@@ "):
            start, _, count = line.split(" ")[2].removeprefix("+").partition(",")
            first = int(start)
            added.setdefault(path, set()).update(range(first, first + int(count or 1)))
    return {name: numbers for name, numbers in added.items() if numbers}


# %% the findings


def findings_at(
    *, git: GitCommandRunner, commit: str, paths: list[str]
) -> Iterator[tuple[str, str, int, str]]:
    """
    :param commit: The commit to check out.
    :param paths: The files to check.
    :return: The rule, file, first line and description of each finding in them.
    """
    git.run("checkout", "--quiet", "--detach", commit)
    RepositorySource.read_once.cache_clear()
    directory = git.working_directory
    for path in paths:
        if not (directory / path).exists() or "/dataset/" in path:
            continue
        for name, (checker, _) in measured_checkers().items():
            for violation in checker.violations(path=directory / path):
                yield name, path, violation.first_line, violation.description


def findings_of(
    *, git: GitCommandRunner, pull_request: PullRequest
) -> Iterator[PullRequestFinding]:
    """
    :param git: Runs in a clone of the repository.
    :param pull_request: The pull request.
    :return: What the rules say of the lines it had added when it was first reviewed.
    """
    git.run("fetch", "--quiet", "origin", pull_request.reviewed_commit)
    base = git.run(
        "merge-base", f"{pull_request.merge_commit}^1", pull_request.reviewed_commit
    ).strip()
    added = added_lines(git=git, base=base, commit=pull_request.reviewed_commit)
    before = [
        finding
        for finding in findings_at(
            git=git, commit=pull_request.reviewed_commit, paths=sorted(added)
        )
        if finding[2] in added[finding[1]]
    ]
    files_after = git.run("ls-tree", "-r", "--name-only", pull_request.merge_commit)
    paths = sorted({finding[1] for finding in before} & set(files_after.splitlines()))
    after = {
        (rule, path, description)
        for rule, path, _, description in (
            findings_at(git=git, commit=pull_request.merge_commit, paths=paths)
            if paths
            else ()
        )
    }
    for rule, path, line, description in before:
        yield PullRequestFinding(
            number=pull_request.number,
            rule=rule,
            path=path,
            first_line=line,
            description=description,
            is_gone_when_merged=(rule, path, description) not in after,
        )


# %% the command


def main() -> None:
    """
    Write what the rules say of each pull request before its first review.
    """
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("clone", type=Path, help="a clone of basstler to check out in")
    git = GitCommandRunner(working_directory=parser.parse_args().clone.resolve())
    findings: list[PullRequestFinding] = []
    for pull_request in PullRequest.read_all(
        path=ExperimentFile.DATA / "pull_requests.jsonl"
    ):
        findings.extend(findings_of(git=git, pull_request=pull_request))
        Record.write_all(
            records=findings,
            path=ExperimentFile.DATA / "pull_request_findings.jsonl",
        )


if __name__ == "__main__":
    main()
