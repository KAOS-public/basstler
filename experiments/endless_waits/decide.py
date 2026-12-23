"""
Prints the numbers of the report, from the committed data alone.

Run from the repository's root::

    .venv/bin/python experiments/endless_waits/decide.py
"""

from __future__ import annotations

import json
from typing import Any

from public_files import DATA

from basstler.text_file import TextFile


def read(*, name: str) -> Any:
    """
    :param name: A file of the measured data.
    :return: What it holds.
    """
    return json.loads(TextFile(path=DATA / name).read())


def share(*, entries: list[dict[str, Any]], key: str) -> float:
    """
    :param entries: Measured pairs.
    :param key: One of their yes-or-no answers.
    :return: How many percent of them answer yes.
    """
    return round(100 * sum(entry[key] for entry in entries) / len(entries), 1)


def method_errors(*, pairs: list[dict[str, Any]], unused_key: str) -> list[str]:
    """
    :param pairs: The declared pairs.
    :param unused_key: The answer that calls a pair unused when it is yes.
    :return: The sampled pairs on which the check and the reader disagree.
    """
    unused = {(pair["later"], pair["earlier"]): pair[unused_key] for pair in pairs}
    return [
        f"{read_pair['later']}/{read_pair['earlier']}"
        for read_pair in read(name="sample_verdicts.json")["verdicts"]
        if unused[read_pair["later"], read_pair["earlier"]] == read_pair["needed"]
    ]


def with_looser_answer(*, pairs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    :param pairs: Measured pairs.
    :return: The same pairs, each also answering whether it is unused by the looser
        count.
    """
    return [pair | {"is_not_direct": not pair["is_direct"]} for pair in pairs]


def shares(*, pairs: list[dict[str, Any]]) -> str:
    """
    :param pairs: Measured pairs with their looser answer.
    :return: How many percent are unused, by the strict and by the looser count.
    """
    return (
        f"{share(entries=pairs, key='is_absent')}% of {len(pairs)}, looser "
        f"{share(entries=pairs, key='is_not_direct')}%"
    )


def end_lines() -> list[str]:
    """
    :return: What the ends as they were read say.
    """
    ends = read(name="ends_summary.json")["corrected"]
    ranked = read(name="waits.json")["ends"]
    return [
        f"H1 (>= 0.2): {ends['share_with_an_end_nobody_works_on']}; with an end that "
        f"stopped: {ends['share_with_an_end_that_stopped']}",
        f"H2 (>= 0.5): {ends['share_held_by_the_largest_five_ends']}",
        f"Ends by kind: {ends['ends_by_kind']}, holding {ends['held_items_by_kind']}",
        *(
            f"Frees {len(end['freed_items'])}, holds {len(end['held_items'])}: "
            f"{end['title']}"
            for end in ranked[:5]
        ),
        f"Freed by one end each: {ends['items_freed_by_one_end']} of "
        f"{ends['held_items']}; ends freeing nothing: {ends['ends_freeing_nothing']} of "
        f"{ends['ends']}",
        f"Could be begun: {ends['buildable_items']}, on a clean branch "
        f"{ends['buildable_items_merging_cleanly']}; for review: {ends['review_queue']}",
        f"Not started with a caveat: {ends['not_started_ends_with_a_caveat']}",
    ]


def use_lines() -> list[str]:
    """
    :return: What the pairs of merged pull requests say.
    """
    pairs = with_looser_answer(pairs=read(name="declared_uses.json")["pairs"])
    withdrawn = with_looser_answer(pairs=read(name="withdrawn_uses.json"))
    return [
        f"H3 (>= 30%): {shares(pairs=pairs)}",
        f"H3, dropped before the merge: {shares(pairs=withdrawn)}",
        f"H3, both together: {shares(pairs=[*pairs, *withdrawn])}",
        f"H4 (<= 4 of 20): {method_errors(pairs=pairs, unused_key='is_absent')}, "
        f"looser {method_errors(pairs=pairs, unused_key='is_not_direct')}",
        *(
            f"H5 (>= 20 points), unused among {drawn}: "
            f"{shares(pairs=with_looser_answer(pairs=read(name=file_name)))}"
            for drawn, file_name in (
                ("random pairs", "random_uses.json"),
                ("undeclared pairs merged close together", "close_uses.json"),
            )
        ),
    ]


def main() -> None:
    """
    Print the numbers of the report.
    """
    lengths = read(name="wait_lengths.json")
    for line in (
        *end_lines(),
        *use_lines(),
        *(
            f"H6 (precision >= 0.7, recall >= 0.3), {name}: {found['newer half']}"
            for name, found in read(name="prediction.json").items()
        ),
        *(
            f"H7 (>= twice), {kind}: median counting unfinished waits "
            f"{lengths[kind]['median_counting_unfinished']} days, of the "
            f"{lengths[kind]['finished']} finished alone "
            f"{lengths[kind]['median_of_finished']}, of {lengths[kind]['waits']}"
            for kind in ("on an item with a pull request", "on an item not started")
        ),
    ):
        print(line)


if __name__ == "__main__":
    main()
