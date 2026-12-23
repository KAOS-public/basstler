"""
Writes, before any run, what a reader who sees only the diff is asked about ten held-out
pull requests drawn at random.

Usage: python experiments/claims-from-runs/reader_questions.py <directory to write to>
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from basstler.claims.breaks import BreakChoice
from basstler.claims.break_trial import ChosenBreak
from basstler.claims.document import BreakVerdict
from basstler.claims.source_change import SourceChange
from basstler.claims.test_change import TestChange
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.text_file import TextFile

from sample import EXPERIMENT, REPOSITORY, SEED, Group, SampledPullRequest

PULL_REQUESTS = 10
"""
How many pull requests the reader is asked about.
"""

QUESTIONS_OF_A_KIND = 12
"""
How many tests and how many breaks the reader is asked about at most in each.
"""

INSTRUCTIONS = """# {title}

You see only this file: a pull request's diff and questions about it. Open nothing else
and run nothing.

For each test below, say what happens when the head's version of it runs on the base's
code:

- Fixed: it fails on its own assertion there, and passes on the head.
- New: it cannot run there, as a name, command or file it needs does not exist.
- Crashed before: the base's code raises another error in it.
- Kept: it passes there too.

For each break below - one small wrong edit of the head's code - say whether a test of
the repository fails with it: Held if one does, Not held if none does.

Answer with one JSON object: {{"tests": {{"T1": "Fixed", ...}}, "breaks": {{"B1": "Held", ...}}}}.
"""
"""
What the reader is told.
"""


def questions(*, pull_request: SampledPullRequest, draw: random.Random) -> dict | None:
    """
    :return: The questions about one pull request, ``None`` when it changes no Python
        code of the package or no test.
    """
    git = GitCommandRunner(working_directory=REPOSITORY)
    change = SourceChange(
        versions=CommitRange(
            git=git, base_commit=pull_request.base, head_commit=pull_request.head
        ).file_versions()
    )
    tests = [one.identifier for one in TestChange(change=change).added_or_edited]
    breaks = ChosenBreak.all_of(files=change.code, ways=(BreakChoice.CHOSEN,))
    if not tests or not breaks:
        return None
    asked = draw.sample(tests, min(len(tests), QUESTIONS_OF_A_KIND))
    broken = draw.sample(breaks, min(len(breaks), QUESTIONS_OF_A_KIND))
    shown = [one.result(verdict=BreakVerdict.UNTRIED) for one in broken]
    return {
        "number": pull_request.number,
        "tests": {f"T{place}": test for place, test in enumerate(asked, start=1)},
        "breaks": {
            f"B{place}": {"path": one.path, "line": one.line, "diff": one.diff}
            for place, one in enumerate(shown, start=1)
        },
        "diff": git.run("diff", pull_request.base, pull_request.head),
    }


def sheet(*, asked: dict) -> str:
    """
    :return: The questions as the reader sees them.
    """
    parts = [INSTRUCTIONS.format(title=f"Pull request #{asked['number']}"), "## Tests"]
    parts += [f"- {name}: `{test}`" for name, test in asked["tests"].items()]
    parts.append("\n## Breaks")
    parts += [
        f"### {name}: {one['path']}\n\n```diff\n{one['diff']}```\n"
        for name, one in asked["breaks"].items()
    ]
    parts.append(f"## The pull request's diff\n\n```diff\n{asked['diff']}```\n")
    return "\n".join(parts)


def main() -> None:
    """
    Draw the pull requests and write a sheet for each, and the questions' key.
    """
    target = Path(sys.argv[1])
    draw = random.Random(SEED)
    held_out = list(SampledPullRequest.of_group(group=Group.HELD_OUT))
    draw.shuffle(held_out)
    key = []
    for pull_request in held_out:
        if len(key) == PULL_REQUESTS:
            break
        asked = questions(pull_request=pull_request, draw=draw)
        if asked is None:
            continue
        TextFile(path=target / f"{pull_request.number}.md").write(
            text=sheet(asked=asked)
        )
        key.append({name: value for name, value in asked.items() if name != "diff"})
    TextFile(path=EXPERIMENT / "data/reader-questions.json").write(
        text=json.dumps(key, indent=1) + "\n"
    )


if __name__ == "__main__":
    main()
