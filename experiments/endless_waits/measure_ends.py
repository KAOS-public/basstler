"""
Measures the ends of the waits as they stand now (H1, H2), and draws them as a page.

Run from the repository's root, with GitHub reachable::

    .venv/bin/python experiments/endless_waits/measure_ends.py [WITHHELD_WORD...]

A title or item name holding a withheld word is left out of the files.
The numbers change with the plans; the committed ones were read on 2026-12-23.
"""

from __future__ import annotations

import sys
import tempfile
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any

from public_files import PublicFiles

from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.repository import Repository
from basstler.plan.dependencies import ItemDependency
from basstler.plan.waits.ends import WaitEndKind
from basstler.plan.waits.graph import WaitGraph
from basstler.plan.waits.reading import WaitReader
from basstler.plan.waits.report import WaitReport
from basstler.plan.waits.work_activity import WorkActivity
from basstler.shell_configuration import PersonalNotesSetting

REPOSITORY = Repository.parse(text="KAOS-public/basstler")
"""
The repository whose plans are followed.
"""

# %% the definition committed first


class ActivityAsCommitted(WorkActivity):
    """
    Work judged as the hypotheses first defined it: a draft without a recent commit is
    stalled, whatever its checks say.
    """

    def kind_of_draft(self, *, dependency: ItemDependency) -> WaitEndKind:
        """
        :meth:`WorkActivity.kind_of_draft`, by the last commit alone.
        """
        if self.has_recent_commit(branch_name=dependency.item.branch):
            return WaitEndKind.BEING_BUILT
        return WaitEndKind.STALLED


# %% the numbers


def startable_on_branches(*, graph: WaitGraph) -> list[str]:
    """
    :param graph: The waits.
    :return: The held items all of whose open dependencies have a pull request left for
        review, so that a session could build on its branch today.
    """
    return [
        graph.waiting[index]
        for index in graph.waiting.node_indices()
        if graph.waiting[index] in graph.held_items
        and all(
            graph.kinds[awaited] is WaitEndKind.AWAITING_REVIEW
            for awaited in graph.waiting.successors(index)
        )
    ]


def summary(*, report: WaitReport) -> dict[str, Any]:
    """
    :param report: The ends.
    :return: The numbers the hypotheses are decided by.
    """
    held = len(report.graph.held_items)
    return {
        "open_items": len(report.graph.open_items),
        "held_items": held,
        "ends": len(report.ends),
        "ends_by_kind": dict(Counter(end.kind.value for end in report.ends)),
        "held_items_by_kind": {
            kind.value: len(items) for kind, items in report.held_items_by_kind.items()
        },
        "share_with_an_end_nobody_works_on": round(
            len(report.items_worked_on_by_nobody) / held, 3
        ),
        "share_held_by_the_first_five_ends": round(
            len(report.held_by_first(count=5)) / held, 3
        ),
        "startable_on_a_branch_left_for_review": len(
            startable_on_branches(graph=report.graph)
        ),
    }


def write(*, graph: WaitGraph, files: PublicFiles) -> None:
    """
    :param graph: The waits to write the page, the ends and the numbers of.
    :param files: Where to write them.
    """
    report = WaitReport(graph=graph, repository=REPOSITORY)
    as_committed = WaitReport(
        graph=replace(
            graph,
            activity=ActivityAsCommitted(
                live_pull_requests=graph.activity.live_pull_requests,
                last_commit_times=graph.activity.last_commit_times,
                read_at=graph.activity.read_at,
                followed_repository=REPOSITORY,
            ),
        ),
        repository=REPOSITORY,
    )
    keys = graph.dependencies.keys()
    texts = {
        *keys,
        *(key.replace("/", " ") for key in keys),
        *(end.title for end in report.ends),
    }
    files.write_page(content=report.html(), texts=texts)
    files.write_data(name="waits.json", content=report.to_json(), texts=texts)
    files.write_data(
        name="ends_summary.json",
        content={
            "read_at": graph.activity.read_at.isoformat(timespec="minutes"),
            "corrected": summary(report=report),
            "as committed": summary(report=as_committed),
        },
    )


def main() -> None:
    """
    Read the waits and write what they come to.
    """
    with tempfile.TemporaryDirectory() as scratch:
        write(
            graph=WaitReader(
                repository=REPOSITORY,
                notes_repository=REPOSITORY,
                notes_branch_name=PersonalNotesSetting.BRANCH.default,
                pull_requests=GitHubPullRequestSource.from_environment(
                    reads_upstream_pull_requests=False
                ),
                scratch=Path(scratch),
            ).read(),
            files=PublicFiles(withheld_words=tuple(sys.argv[1:])),
        )


if __name__ == "__main__":
    main()
