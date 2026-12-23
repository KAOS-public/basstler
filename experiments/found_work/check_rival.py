"""
Puts the rival's commits through the check the loop's findings went through, and writes
what came out into ``data/rival_checks.json``.
"""

from __future__ import annotations

import json
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.commit_range import CommitRange
from basstler.text_file import TextFile
from accept import (
    AlreadyInWork,
    Finding,
    FindingKind,
    NotProven,
    RecordedFinding,
    TransplantedTests,
)
from draw_list import DATA


def check() -> None:
    """
    Run each commit's tests on main and on the open pull requests changing its sources.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    main = git.commit_at(reference="origin/main")
    commits = json.loads(TextFile(path=DATA / "rival_commits.json").read())
    checks: dict[str, list[str]] = {}
    for number, commit in commits.items():
        tests = TransplantedTests(git=git, commit=git.commit_at(reference=commit))
        changes = CommitRange(
            git=git,
            base_commit=GitCommit(object_hash=git.commit_at(reference=f"{commit}^")),
            head_commit=GitCommit(object_hash=git.commit_at(reference=commit)),
        ).file_changes()
        sources = [
            path
            for path in (change.path.as_posix() for change in changes)
            if path not in tests.paths and path.endswith((".py", ".sh"))
        ]
        reasons = []
        for refusal, places in ((NotProven, sources[:1]), (AlreadyInWork, sources)):
            for place in places:
                recorded = RecordedFinding(
                    path=DATA / "rival_checks.json",
                    finding=Finding(
                        title=commit,
                        kind=FindingKind.DEFECT,
                        today="",
                        place=place,
                        test_commit=tests.commit,
                        tests=tests.test_modules,
                        expected_failure="",
                    ),
                )
                asked = refusal(git=git, main=main, tests=tests)
                reasons.append(asked.reason(recorded=recorded))
        checks[number] = [reason for reason in reasons if reason]
        print(number, commit, checks[number])
        TextFile(path=DATA / "rival_checks.json").write(
            text=json.dumps(checks, indent=1) + "\n"
        )


if __name__ == "__main__":
    check()
