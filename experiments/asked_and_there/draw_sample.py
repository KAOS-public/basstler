"""
The items of basstler's plans that count as done, read from every plan ever saved on the
notes branch, and the 60 of them drawn to be tried.

A finished item leaves its plan at the next save, so today's plans no longer name one.
"""

from __future__ import annotations

import json
import random
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from basstler.git.commands import GitCommandRunner
from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

NOTES_COMMIT = "873e496857df1dd83a205888449669b671a7d310"
"""
The commit of the notes branch the plans are read up to.
"""

SAMPLE_SEED = 20261223
"""
The seed of the draw, fixed before any item was tried.
"""

HALF_SIZE = 30
"""
The number of items in each half of the sample.
"""

# %% the files


class RecordedData(StrEnum):
    """
    The files of ``data/`` the draw reads and writes.
    """

    MERGED_PULL_REQUESTS = "merged_pull_requests.jsonl"
    """
    The repository's merged pull requests, as GitHub listed them.
    """

    DONE_ITEMS = "done_items.jsonl"
    """
    Every done item.
    """

    SAMPLE = "sample.jsonl"
    """
    The drawn items.
    """

    def read(self) -> list[dict[str, Any]]:
        """
        :return: The object on each line.
        """
        return [json.loads(line) for line in self.file.read().splitlines()]

    def write(self, *, rows: list[dict[str, Any]]) -> None:
        """
        :param rows: The object of each line.
        """
        self.file.write(
            text="".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
        )

    @property
    def file(self) -> TextFile:
        """
        The file itself.
        """
        return TextFile(path=Path(__file__).parent / "data" / self.value)


# %% what is read


class MergedPullRequest(ValidatedJSONModel):
    """
    A merged pull request.
    """

    number: int
    """
    Its number.
    """

    branch: str
    """
    The branch it merged.
    """

    merged_at: str
    """
    When it merged.
    """


class DoneItem(ValidatedJSONModel):
    """
    An item that counts as done, as its plan last named it.
    """

    plan: str
    """
    The plan's id.
    """

    id: str
    """
    The item's id.
    """

    title: str
    """
    Its last title.
    """

    pull_request_number: int | None
    """
    The merged pull request, ``None`` for an item a person marked done without one.
    """

    merged_at: str | None
    """
    When that pull request merged.
    """


# %% the plans' history


@dataclass(frozen=True, kw_only=True)
class PlanHistory:
    """
    Every plan manifest saved on the notes branch.
    """

    runner: GitCommandRunner
    """
    Runs git in the checkout that holds the branch.
    """

    merged: Mapping[int, MergedPullRequest]
    """
    The merged pull requests by number.
    """

    def saved_manifests(self) -> Iterator[tuple[str, dict[str, Any]]]:
        """
        :return: Each plan's id with a manifest saved for it, the oldest first.
        """
        changes = self.runner.run(
            "log", "--reverse", "--first-parent", "-m", "--no-renames", "--raw",
            "--no-abbrev", "--format=", "--diff-filter=d", NOTES_COMMIT, "--",
            ":/.claude/personal/plans/*/plan.yaml",
        )  # fmt: skip
        for change in changes.splitlines():
            if not change:
                continue
            description, path = change.split("\t")
            text = self.runner.run("cat-file", "blob", description.split()[3])
            plan = PurePosixPath(path).parent.name
            yield plan, yaml.load(text, Loader=yaml.CSafeLoader)

    def last_entries(self) -> dict[tuple[str, str], dict[str, Any]]:
        """
        :return: Each basstler item as last saved, by its plan's id and its own.
        """
        entries: dict[tuple[str, str], dict[str, Any]] = {}
        for plan, manifest in self.saved_manifests():
            for item in manifest.get("items") or ():
                repository = item.get("repository") or manifest["default_repository"]
                if PurePosixPath(repository).name == "basstler":
                    entries[plan, item.get("id") or item["branch"]] = item
        return entries

    def merged_pull_request(self, *, item: dict[str, Any]) -> MergedPullRequest | None:
        """
        :param item: An item as a manifest holds it.
        :return: The merged pull request of the item's number and branch.
        """
        found = self.merged.get(item.get("pull_request_number") or 0)
        if found is None or item.get("branch") not in (None, found.branch):
            return None
        return found

    def done_items(self) -> list[DoneItem]:
        """
        :return: Each done item once, under the plan that named it last.
        """
        done: dict[tuple[str, int | None], DoneItem] = {}
        for (plan, identifier), item in self.last_entries().items():
            merged = self.merged_pull_request(item=item)
            if merged is None and item["status"] != "done":
                continue
            number = merged.number if merged else None
            done[identifier, number] = DoneItem(
                plan=plan,
                id=identifier,
                title=" ".join(item["title"].split()),
                pull_request_number=number,
                merged_at=merged.merged_at if merged else None,
            )
        return sorted(done.values(), key=lambda item: (item.id, item.plan))


# %% the draw


def main() -> None:
    """
    Write the done items and the sample drawn from them.
    """
    merged = [
        MergedPullRequest.from_json(data=row)
        for row in RecordedData.MERGED_PULL_REQUESTS.read()
    ]
    history = PlanHistory(
        runner=GitCommandRunner(working_directory=Path(__file__).parent),
        merged={pull_request.number: pull_request for pull_request in merged},
    )
    items = [item.to_json() for item in history.done_items()]
    RecordedData.DONE_ITEMS.write(rows=items)
    drawn = random.Random(SAMPLE_SEED).sample(items, 2 * HALF_SIZE)
    RecordedData.SAMPLE.write(
        rows=[
            {"case": case, "half": "method" if case <= HALF_SIZE else "count", **item}
            for case, item in enumerate(drawn, start=1)
        ]
    )
    print(f"{len(items)} done items, {len(drawn)} drawn")


if __name__ == "__main__":
    main()
