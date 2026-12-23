"""
Draws the two mixed, unlabelled lists the readers judge, and the key that says where each
line came from.
"""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

DATA = Path(__file__).parent / "data"
"""
The experiment's raw data.
"""

SEED = 20261223
"""
The seed every draw uses, committed with the hypotheses.
"""


class Origin(StrEnum):
    """
    Where a line of a list came from.
    """

    FINDER = "finder"
    """
    ``basstler find-work`` on the test half.
    """

    PLAIN_AGENT = "plain-agent"
    """
    An agent asked only to find something worth improving.
    """

    PLAN_ITEM = "plan-item"
    """
    A plan item of basstler that is not started.
    """

    CODE_RULE = "code-rule"
    """
    A violation ``basstler code-rules check`` reports.
    """


@dataclass(frozen=True, kw_only=True)
class ListedLine:
    """
    One proposal as the readers see it, and where it came from.
    """

    origin: Origin
    """
    Where it came from.
    """

    source: str
    """
    What it is named there.
    """

    text: str
    """
    What the readers see.
    """


def read_lines(*, name: str) -> list[dict[str, Any]]:
    """
    :param name: A file of the data, one JSON object a line.
    :return: The objects.
    """
    text = (DATA / name).read_bytes().decode("utf-8")
    return [json.loads(line) for line in text.splitlines()]


def write_list(*, name: str, lines: list[ListedLine], draw: random.Random) -> None:
    """
    Write a list in a drawn order, and its key.

    :param name: What the list asks the readers.
    :param lines: What it holds.
    :param draw: What draws the order.
    """
    shuffled = draw.sample(lines, len(lines))
    numbered = "\n".join(
        f"{number}. {line.text}" for number, line in enumerate(shuffled, start=1)
    )
    key = "\n".join(
        json.dumps({"number": number, **asdict(line)})
        for number, line in enumerate(shuffled, start=1)
    )
    (DATA / f"list_{name}.txt").write_bytes(f"{numbered}\n".encode())
    (DATA / f"key_{name}.jsonl").write_bytes(f"{key}\n".encode())


def draw_follow_up(*, worth: list[ListedLine]) -> None:
    """
    Mix the follow-up's proposals with as many plan items and finders' pieces of work.

    :param worth: The lines of the list already judged.
    """
    draw = random.Random(SEED)
    proposals = [
        ListedLine(
            origin=Origin.PLAIN_AGENT,
            source=answer["proposal"],
            text=answer["improvement"],
        )
        for answer in read_lines(name="follow_up_agents.jsonl")
        if answer["project"] == "basstler"
    ]
    others = [
        line
        for origin in (Origin.PLAN_ITEM, Origin.FINDER)
        for line in draw.sample(
            [line for line in worth if line.origin == origin], len(proposals)
        )
    ]
    write_list(name="follow_up", lines=[*proposals, *others], draw=draw)


def main() -> None:
    """
    Draw both lists from the data.
    """
    draw = random.Random(SEED)
    pieces = read_lines(name="pieces.jsonl")
    findings = [
        (piece["path"], finding) for piece in pieces for finding in piece["findings"]
    ]
    plain: dict[str, dict[str, Any]] = {}
    for answer in read_lines(name="plain_agents.jsonl"):
        if answer["project"] == "basstler":
            plain.setdefault(answer["proposal"], answer)
    real = [
        ListedLine(
            origin=Origin.FINDER,
            source=finding["id"],
            text=f"{finding['task']} (`{path}`). Evidence: {finding['evidence']}.",
        )
        for path, finding in draw.sample(findings, min(30, len(findings)))
    ] + [
        ListedLine(
            origin=Origin.PLAIN_AGENT,
            source=proposal,
            text=f"{answer['improvement']}. Evidence: {answer['evidence']}",
        )
        for proposal, answer in plain.items()
    ]
    write_list(name="real", lines=real, draw=draw)
    items = json.loads((DATA / "plan_items.json").read_bytes())["drawn"]
    violations = read_lines(name="code_rule_violations.jsonl")
    worth = [
        *(
            ListedLine(
                origin=Origin.FINDER,
                source=f"{piece['finder']}:{piece['path']}",
                text="; ".join(finding["task"] for finding in piece["findings"])
                + f", in `{piece['path']}`",
            )
            for piece in pieces
        ),
        *(
            ListedLine(
                origin=Origin.PLAN_ITEM,
                source=f"{item['plan']}/{item['item']}",
                text=item["title"],
            )
            for item in items
        ),
        *(
            ListedLine(
                origin=Origin.PLAIN_AGENT, source=proposal, text=answer["improvement"]
            )
            for proposal, answer in plain.items()
        ),
        *(
            ListedLine(
                origin=Origin.CODE_RULE,
                source=violation["place"],
                text=f"In `{violation['place']}`: {violation['message']}",
            )
            for violation in draw.sample(violations, 10)
        ),
    ]
    write_list(name="worth", lines=worth, draw=draw)
    draw_follow_up(worth=worth)


if __name__ == "__main__":
    main()
