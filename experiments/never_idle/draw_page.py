"""
Writes ``loop.html``, the page that shows the rounds, from the raw data and
``loop_template.html``: ``python experiments/never_idle/draw_page.py``.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from string import Template
from typing import Any

from draw_lists import DATA, Origin, read_lines
from measure import (
    FOLLOW_UP_READERS,
    WORTH_READERS,
    ReaderAnswers,
    Share,
    piece_source,
    share_of,
)

HERE = Path(__file__).parent
"""
The experiment's directory.
"""


def round_shown(*, entry: dict[str, Any], worth: ReaderAnswers) -> dict[str, Any]:
    """
    :param entry: A round as recorded.
    :param worth: What the readers said is worth a pull request.
    :return: The round as the page shows it.
    """
    judge = entry.get("judge", {"reason": "", "weakness": ""})
    state = "rejected"
    if "judge" in entry:
        state = "kept" if judge["keep"] else "thrown"
    patch = DATA / "rounds" / f"{entry['number']:02}.patch"
    yes = Counter(
        answer["number"]
        for reader in WORTH_READERS
        for answer in read_lines(name=f"{reader}.jsonl")
        if answer["worth"]
    )
    numbers = {
        (line["origin"], line["source"]): line["number"]
        for line in read_lines(name="key_worth.jsonl")
    }
    return {
        "number": entry["number"],
        "path": entry["path"],
        "tasks": [finding["task"] for finding in entry["findings"]],
        "evidence": [finding["evidence"] for finding in entry["findings"]],
        "what_happened": entry["what_happened"],
        "state": state,
        "reason": judge["reason"],
        "weakness": judge["weakness"],
        "worth": worth.verdicts[piece_source(entry)],
        "readers": yes[numbers[piece_source(entry)]],
        "patch": patch.read_bytes().decode("utf-8") if patch.exists() else "",
    }


def bar(*, name: str, share: Share, noun: str) -> dict[str, Any]:
    """
    :param name: Who proposed the work.
    :param share: How much of it is worth a pull request.
    :param noun: What is counted.
    :return: One bar of the chart.
    """
    low, high = share.interval
    return {
        "name": name,
        "share": share.fraction,
        "words": f"{share.count} of {share.total} {noun}",
        "interval": f"{low:.0%} to {high:.0%}",
    }


def main() -> None:
    """
    Write the page.
    """
    worth = ReaderAnswers(
        list_name="worth", question="worth", readers=WORTH_READERS, needed=2
    )
    rounds = [
        round_shown(entry=entry, worth=worth)
        for entry in read_lines(name="rounds.jsonl")
    ]
    kept = [entry for entry in rounds if entry["state"] == "kept"]
    both = [entry for entry in kept if entry["worth"]]
    content = json.loads((HERE / "loop_words.json").read_bytes())
    shares = [
        (Origin.PLAIN_AGENT, "problems"),
        (Origin.PLAN_ITEM, "items"),
        (Origin.FINDER, "pieces of work"),
        (Origin.CODE_RULE, "violations"),
    ]
    follow_up = ReaderAnswers(
        list_name="follow_up", question="worth", readers=FOLLOW_UP_READERS, needed=2
    )
    data = {
        "answer": content["answer"],
        "explanation": Template(content["explanation"]).substitute(
            rounds=len(rounds), kept=len(kept), both=len(both)
        ),
        "rounds": rounds,
        "bars": [
            bar(
                name=content["follow_up"],
                share=share_of(follow_up.by_origin(origin=Origin.PLAIN_AGENT)),
                noun="problems",
            ),
            *(
                bar(
                    name=content["origins"][origin],
                    share=share_of(worth.by_origin(origin=origin)),
                    noun=noun,
                )
                for origin, noun in shares
            ),
        ],
        "stops": content["stops"],
    }
    template = Template((HERE / "loop_template.html").read_bytes().decode("utf-8"))
    embedded = json.dumps(data).replace("</", "<\\/")
    page = template.safe_substitute(data=embedded)
    (HERE / "loop.html").write_bytes(page.encode())


if __name__ == "__main__":
    main()
