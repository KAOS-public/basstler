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
from collections.abc import Iterator
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader
from public_files import DIRECTORY, PublicFiles

from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.repository import Repository
from basstler.plan.dependencies import ItemDependency
from basstler.plan_site.wait_reading import WaitReader
from basstler.recommender.wait_end import WaitEndKind
from basstler.recommender.wait_report import WaitMover, WaitReport
from basstler.recommender.work_activity import WorkActivity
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


def as_committed(*, report: WaitReport) -> WaitReport:
    """
    :param report: The ends.
    :return: The same waits, their drafts judged as the hypotheses first defined it.
    """
    activity = report.waits.activity
    return replace(
        report,
        waits=replace(
            report.waits,
            activity=ActivityAsCommitted(
                live_pull_requests=activity.live_pull_requests,
                last_commit_times=activity.last_commit_times,
                read_at=activity.read_at,
                conflict_source=activity.conflict_source,
                followed_repository=activity.followed_repository,
            ),
        ),
    )


# %% the numbers


def summary(*, report: WaitReport) -> dict[str, Any]:
    """
    :param report: The ends.
    :return: The numbers the hypotheses are decided by, and those reported beside them.
    """
    held = len(report.waits.held_items)
    return {
        "open_items": len(report.waits.open_items),
        "held_items": held,
        "ends": len(report.ends),
        "ends_by_kind": dict(Counter(end.kind.value for end in report.ends)),
        "held_items_by_kind": {
            kind.value: len(items) for kind, items in report.held_items_by_kind.items()
        },
        "share_with_an_end_nobody_works_on": round(
            len(report.items_worked_on_by_nobody) / held, 3
        ),
        "share_with_an_end_that_stopped": round(len(report.stuck_items) / held, 3),
        "share_held_by_the_largest_five_ends": round(
            len(report.held_by_the_largest(count=5)) / held, 3
        ),
        "items_freed_by_one_end": len(
            frozenset().union(*(end.freed_items for end in report.ends))
        ),
        "ends_freeing_nothing": sum(not end.freed_items for end in report.ends),
        "not_started_ends_with_a_caveat": sum(bool(end.caveats) for end in report.ends),
        "buildable_items": len(report.buildable_items),
        "buildable_items_merging_cleanly": sum(
            not item.conflicting_branch_names for item in report.buildable_items
        ),
        "review_queue": asdict(report.review_queue),
    }


# %% the files


def names_in(*, report: WaitReport) -> Iterator[str]:
    """
    :param report: The ends.
    :return: Every title, item name and branch name the files may hold.
    """
    for dependency in report.waits.dependent_items.graph.nodes():
        yield dependency.reference.text
        yield " ".join(dependency.reference.named_parts)
        if isinstance(dependency, ItemDependency):
            yield dependency.item.title
            if dependency.item.branch is not None:
                yield dependency.item.branch


def page(*, report: WaitReport) -> str:
    """
    :param report: The ends.
    :return: The page showing them.
    """
    environment = Environment(loader=FileSystemLoader(DIRECTORY), autoescape=True)
    return environment.get_template("waits_page.html").render(
        report=report,
        movers=[mover for mover in WaitMover if report.held_items_by_mover[mover]],
    )


def write(*, report: WaitReport, files: PublicFiles) -> None:
    """
    :param report: The ends to write the page, the data and the numbers of.
    :param files: Where to write them.
    """
    texts = [text for text in names_in(report=report) if text]
    files.write_page(content=page(report=report), texts=texts)
    files.write_data(name="waits.json", content=report.to_json(), texts=texts)
    files.write_data(
        name="ends_summary.json",
        content={
            "read_at": report.waits.activity.read_at.isoformat(timespec="minutes"),
            "corrected": summary(report=report),
            "as committed": summary(report=as_committed(report=report)),
        },
    )


def main() -> None:
    """
    Read the waits and write what they come to.
    """
    with tempfile.TemporaryDirectory() as scratch:
        write(
            report=WaitReader(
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
