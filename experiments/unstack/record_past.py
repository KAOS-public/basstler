"""
Record the merged pull requests that once held another open one, each with what landed
on the default branch from that one to itself.

Usage: ``python record_past.py CLONE PILE``, where ``CLONE`` holds ``refs/pull/*/head``
and ``PILE`` is ``experiments/open_pile`` of the branch ``experiment/open-pile``, whose
``data/`` says where every branch was when. Writes ``data/past_stacks.json``.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

DEFAULT_BRANCH_NAME = "main"
"""
The branch everything lands on.
"""

KEPT_KEYS = ("number", "title", "state", "merged_at", "html_url", "base", "head")
"""
What is kept of a recorded pull request.
"""

# %% the recording


@dataclass(frozen=True, kw_only=True)
class PastStacks:
    """
    The pull requests and branch moves another experiment recorded.
    """

    clone: GitCommandRunner
    """
    A clone holding the commits.
    """

    data: Path
    """
    The directory holding the recording.
    """

    def entries(self, *, name: str) -> list[dict[str, Any]]:
        """
        :param name: A file of the recording.
        :return: The object on each of its lines.
        """
        lines = TextFile(path=self.data / name).read().splitlines()
        return [json.loads(line) for line in lines]

    @cached_property
    def pull_requests(self) -> dict[int, dict[str, Any]]:
        """
        Every pull request, by number.
        """
        return {
            entry["number"]: entry for entry in self.entries(name="pull_requests.jsonl")
        }

    @cached_property
    def moves(self) -> dict[str, list[tuple[str, str]]]:
        """
        When each branch moved and to which commit, the first move first.
        """
        moves = defaultdict(list)
        for entry in self.entries(name="branch_moves.jsonl"):
            moves[entry["branch_name"]].append((entry["moved_at"], entry["commit"]))
        return {name: sorted(found) for name, found in moves.items()}

    @cached_property
    def landings(self) -> list[str]:
        """
        The commits of the default branch itself, the first one first.
        """
        return self.clone.run(
            "rev-list", "--first-parent", "--reverse", DEFAULT_BRANCH_NAME
        ).splitlines()

    @cached_property
    def by_landing(self) -> dict[str, dict[str, Any]]:
        """
        The pull request each landing merged.
        """
        return {
            entry["merge_commit_sha"]: entry
            for entry in self.pull_requests.values()
            if entry["merged_at"] is not None
        }

    def commit_at(self, *, branch_name: str, moment: str) -> str | None:
        """
        :param branch_name: A branch.
        :param moment: A moment, as GitHub writes it.
        :return: The commit it was at, ``None`` before its first recorded move.
        """
        earlier = [
            commit
            for moved_at, commit in self.moves.get(branch_name, [])
            if moved_at <= moment
        ]
        return earlier[-1] if earlier else None

    def held_by(self, *, pull_request: dict[str, Any]) -> set[int]:
        """
        :param pull_request: A merged pull request.
        :return: The others that were open while its branch held all their commits, as
            far as the clone still has the commits its branch was at.
        """
        held = set()
        head_name = pull_request["head"]["ref"]
        for moved_at, commit in self.moves.get(head_name, []):
            moment = max(moved_at, pull_request["created_at"])
            default_branch = self.commit_at(
                branch_name=DEFAULT_BRANCH_NAME, moment=moment
            )
            is_lost = (
                self.clone.commit_or_none(reference=f"{commit}^{{commit}}") is None
            )
            if moved_at > pull_request["merged_at"] or default_branch is None:
                continue
            if is_lost:
                continue
            commits = set(
                self.clone.run("rev-list", commit, f"^{default_branch}").splitlines()
            )
            held |= {
                other["number"]
                for other in self.pull_requests.values()
                if other["created_at"] <= moment
                and (other["closed_at"] or "9") > moment
                and other["number"] != pull_request["number"]
                and self.commit_at(branch_name=other["head"]["ref"], moment=moment)
                in commits - {commit}
            }
        return held

    def stacks(self) -> list[dict[str, Any]]:
        """
        :return: Each merged pull request that held an open one which landed on the
            default branch before it, with the landings from that one on.
        """
        places = {commit: place for place, commit in enumerate(self.landings)}
        stacks = []
        for pull_request in self.by_landing.values():
            place = places.get(pull_request["merge_commit_sha"])
            if place is None:
                continue
            earlier = [
                places[commit]
                for number in self.held_by(pull_request=pull_request)
                if (commit := self.pull_requests[number]["merge_commit_sha"]) in places
                and places[commit] < place
            ]
            if earlier:
                stacks.append(
                    {
                        "landed_as": self.landings[place],
                        "pull_request": self.kept(entry=pull_request),
                        "landed_since_parent": [
                            {
                                "landed_as": commit,
                                "pull_request": self.kept(entry=self.by_landing[commit])
                                if commit in self.by_landing
                                else None,
                            }
                            for commit in self.landings[max(earlier) : place]
                        ],
                    }
                )
        return stacks

    @staticmethod
    def kept(*, entry: dict[str, Any]) -> dict[str, Any]:
        """
        :param entry: A recorded pull request.
        :return: What is kept of it.
        """
        return {key: entry[key] for key in KEPT_KEYS}


def main() -> None:
    """
    Write the stacks of the past.
    """
    stacks = PastStacks(
        clone=GitCommandRunner(working_directory=Path(sys.argv[1])),
        data=Path(sys.argv[2]) / "data",
    ).stacks()
    TextFile(path=Path(__file__).parent / "data" / "past_stacks.json").write(
        text=json.dumps(stacks, indent=1)
    )
    print(len(stacks))


if __name__ == "__main__":
    main()
