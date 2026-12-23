"""
Prints the number that decides each hypothesis, from the committed data alone.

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


def main() -> None:
    """
    Print one line a hypothesis.
    """
    ends = read(name="ends_summary.json")
    pairs = [
        pair | {"is_not_direct": not pair["is_direct"]}
        for pair in read(name="declared_uses.json")["pairs"]
    ]
    drawn = [
        pair | {"is_not_direct": not pair["is_direct"]}
        for pair in read(name="random_uses.json")
    ]
    lengths = read(name="wait_lengths.json")
    for line in (
        f"H1 (>= 0.2): {ends['corrected']['share_with_an_end_nobody_works_on']}, as "
        f"committed {ends['as committed']['share_with_an_end_nobody_works_on']}",
        f"H2 (>= 0.5): {ends['corrected']['share_held_by_the_first_five_ends']}",
        f"H3 (>= 30%): {share(entries=pairs, key='is_absent')}% of {len(pairs)}, "
        f"looser {share(entries=pairs, key='is_not_direct')}%",
        f"H4 (<= 4 of 20): {method_errors(pairs=pairs, unused_key='is_absent')}, "
        f"looser {method_errors(pairs=pairs, unused_key='is_not_direct')}",
        f"H5 (>= 20 points): {share(entries=drawn, key='is_absent')}% of {len(drawn)} "
        f"random pairs unused, looser {share(entries=drawn, key='is_not_direct')}%",
        *(
            f"H6 (precision >= 0.7, recall >= 0.3), {name}: {found['newer half']}"
            for name, found in read(name="prediction.json").items()
        ),
        *(
            f"H7 (>= twice), {kind}: median {lengths[kind]['median_of_finished']} days "
            f"of {lengths[kind]['finished']} finished"
            for kind in ("on an item with a pull request", "on an item not started")
        ),
    ):
        print(line)


if __name__ == "__main__":
    main()
