"""
Makes the claims about every pull request of a group, one at a time, trying the chosen
breaks first and then those only the usual tools make.

The held-out ones are taken in the order of the seeded draw, and only the reader's ten with
both ways, so that those measured when the time is up are a random part.

Usage: python experiments/claims-from-runs/measure.py <tuning|held-out|bug>
[<number>...]
"""

from __future__ import annotations

import json
import random
import sys
from dataclasses import replace
from pathlib import Path

from basstler.claims.breaks import BreakChoice
from basstler.claims.command_line import summary_of, write_document
from basstler.claims.document import ClaimsDocument
from basstler.claims.investigation import Investigation, Step
from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

from sample import EXPERIMENT, REPOSITORY, SEED, Group, SampledPullRequest


def default_part(*, document: ClaimsDocument) -> ClaimsDocument:
    """
    :return: *document* as the command alone writes it, with the chosen breaks only.
    """
    way = BreakChoice.CHOSEN.value
    seconds = {
        step: spent
        for step, spent in document.seconds.items()
        if step not in (Step.FURTHER_BREAKS, "all")
    }
    return replace(
        document,
        way=way,
        functions=tuple(
            replace(
                function,
                breaks=tuple(one for one in function.breaks if way in one.ways),
            )
            for function in document.functions
        ),
        seconds={**seconds, "all": round(sum(seconds.values()), 1)},
    )


def measure(*, pull_request: SampledPullRequest, results: Path) -> None:
    """
    Write the claims about one pull request, both ways and as the command writes them.
    """
    is_compared = pull_request.group is Group.TUNING or pull_request.number in {
        asked["number"]
        for asked in json.loads(
            TextFile(path=EXPERIMENT / "data/reader-questions.json").read()
        )
    }
    document = Investigation(
        git=GitCommandRunner(working_directory=REPOSITORY),
        title=f"Pull request #{pull_request.number}",
        base=pull_request.base,
        head=pull_request.head,
        ways=tuple(BreakChoice) if is_compared else (BreakChoice.CHOSEN,),
    ).document()
    write_document(document=document, output=results / f"{pull_request.number}-both")
    shown = default_part(document=document)
    write_document(document=shown, output=results / str(pull_request.number))
    print(summary_of(document=shown), flush=True)


def main() -> None:
    """
    Measure the group named, or those of its pull requests numbered.
    """
    group = Group(sys.argv[1])
    wanted = {int(number) for number in sys.argv[2:]}
    results = EXPERIMENT / "results" / group
    results.mkdir(parents=True, exist_ok=True)
    pull_requests = list(SampledPullRequest.of_group(group=group))
    if group is Group.HELD_OUT:
        random.Random(SEED).shuffle(pull_requests)
    for pull_request in pull_requests:
        if wanted and pull_request.number not in wanted:
            continue
        if (results / f"{pull_request.number}.json").exists():
            continue
        measure(pull_request=pull_request, results=results)


if __name__ == "__main__":
    main()
