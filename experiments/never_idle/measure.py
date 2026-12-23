"""
Recomputes every number of the report from the raw data, and prints each one beside the
number committed before the first look: ``python experiments/never_idle/measure.py``.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import dataclass
from functools import cached_property
from typing import Any

from draw_lists import SEED, Origin, read_lines

WORTH_READERS = ("worth_a", "worth_b", "worth_c")
"""
The answers of the three readers asked what is worth a pull request.
"""

FOLLOW_UP_READERS = ("follow_up_a", "follow_up_b", "follow_up_c")
"""
The answers of the three fresh readers asked the same of the follow-up's proposals.
"""

CLEAN_PROJECT_READERS = ("shop_a", "shop_b", "shop_c")
"""
The answers of the three readers asked the same of the proposals on the clean project.
"""

COUNTRY_PROPOSAL = "refuse an unknown country"
"""
What all three follow-up agents proposed on the clean project.
"""

REAL_READERS = ("real_a", "real_b")
"""
The answers of the two readers asked what is true.
"""

BASSTLER = "basstler"
"""
The project the agents looked at, beside the small clean one.
"""

# %% a share and how sure it is


@dataclass(frozen=True, kw_only=True)
class Share:
    """
    How many of a sample have a property.
    """

    count: int
    """
    How many have it.
    """

    total: int
    """
    The size of the sample.
    """

    @property
    def fraction(self) -> float:
        """
        The share, between 0 and 1.
        """
        return self.count / self.total

    @property
    def interval(self) -> tuple[float, float]:
        """
        The Wilson interval that holds the true share in 95 of 100 such samples.
        """
        deviations = 1.96
        spread = deviations**2 / self.total
        centre = (self.fraction + spread / 2) / (1 + spread)
        variance = self.fraction * (1 - self.fraction) / self.total
        margin = (
            deviations * math.sqrt(variance + spread / (4 * self.total)) / (1 + spread)
        )
        return max(0.0, centre - margin), min(1.0, centre + margin)

    def __str__(self) -> str:
        low, high = self.interval
        return (
            f"{self.count} of {self.total} = {self.fraction:.0%} "
            f"(95% interval {low:.0%} to {high:.0%})"
        )


def share_of(verdicts: list[bool]) -> Share:
    """
    :param verdicts: One verdict for each member of a sample.
    :return: The share of true ones.
    """
    return Share(count=sum(verdicts), total=len(verdicts))


# %% the measures


@dataclass(frozen=True, kw_only=True)
class ReaderAnswers:
    """
    What several readers said about the lines of one drawn list.
    """

    list_name: str
    """
    The list, as its key's file names it.
    """

    question: str
    """
    What the readers were asked, as their answers name it.
    """

    readers: tuple[str, ...]
    """
    The files of answers.
    """

    needed: int
    """
    How many readers have to say yes.
    """

    @cached_property
    def verdicts(self) -> dict[tuple[str, str], bool]:
        """
        Whether enough readers said yes, by a line's origin and source.
        """
        yes = Counter(
            answer["number"]
            for reader in self.readers
            for answer in read_lines(name=f"{reader}.jsonl")
            if answer[self.question]
        )
        return {
            (line["origin"], line["source"]): yes[line["number"]] >= self.needed
            for line in read_lines(name=f"key_{self.list_name}.jsonl")
        }

    def by_origin(self, *, origin: Origin) -> list[bool]:
        """
        :param origin: Where lines came from.
        :return: Their verdicts.
        """
        return [
            verdict
            for (line_origin, _), verdict in self.verdicts.items()
            if line_origin == origin
        ]


def agreement(*, answers: ReaderAnswers) -> Share:
    """
    :param answers: The answers of a list's readers.
    :return: The share of lines all of them answered alike.
    """
    counts = Counter(
        answer["number"]
        for reader in answers.readers
        for answer in read_lines(name=f"{reader}.jsonl")
        if answer[answers.question]
    )
    lines = read_lines(name=f"key_{answers.list_name}.jsonl")
    return share_of(
        [counts[line["number"]] in (0, len(answers.readers)) for line in lines]
    )


def piece_source(piece: dict[str, Any]) -> tuple[str, str]:
    """
    :param piece: A piece of work or a round.
    :return: What the key of the list calls it.
    """
    return Origin.FINDER.value, f"{piece['finder']}:{piece['path']}"


def print_hypotheses(*, real: ReaderAnswers, worth: ReaderAnswers) -> None:
    """
    Print H1 to H5; the tests of the package show H6.

    :param real: What the readers said is true.
    :param worth: What the readers said is worth a pull request.
    """
    print(f"H1 real, at least 70%: {share_of(real.by_origin(origin=Origin.FINDER))}")
    pieces = read_lines(name="pieces.jsonl")
    drawn = random.Random(SEED).sample(pieces, 20)
    print(
        "H2 worth a pull request, at least 50%: "
        f"{share_of([worth.verdicts[piece_source(piece)] for piece in drawn])}"
    )
    print(f"   all pieces: {share_of(worth.by_origin(origin=Origin.FINDER))}")
    print(f"   plan items: {share_of(worth.by_origin(origin=Origin.PLAN_ITEM))}")
    for finder in dict.fromkeys(piece["finder"] for piece in pieces):
        verdicts = [
            worth.verdicts[piece_source(piece)]
            for piece in pieces
            if piece["finder"] == finder
        ]
        print(f"   {finder}: {sum(verdicts)} of {len(verdicts)}")
    rounds = read_lines(name="rounds.jsonl")
    kept = ["judge" in entry and entry["judge"]["keep"] for entry in rounds]
    print(f"H3 kept in 10 rounds, at least 7: {sum(kept[:10])}")
    print(f"   in all {len(kept)} rounds: {sum(kept)}")
    wanted = [worth.verdicts[piece_source(entry)] for entry in rounds]
    print(
        "H4 worth a pull request, rounds 1-5, 6-10 and the last five: "
        f"{sum(wanted[:5])}, {sum(wanted[5:10])}, {sum(wanted[-5:])} of 5"
    )
    both = sum(keeps and wants for keeps, wants in zip(kept, wanted, strict=True))
    print(f"   kept by the judge and worth a pull request: {both} of {len(kept)}")
    before = {finding["id"] for piece in pieces for finding in piece["findings"]}
    after = [
        finding["id"]
        for piece in read_lines(name="pieces_after_rounds.jsonl")
        for finding in piece["findings"]
    ]
    made = share_of([identifier not in before for identifier in after])
    print(f"H5 findings the loop made itself, at most 10%: {made}")


def print_rivals(*, real: ReaderAnswers, worth: ReaderAnswers) -> None:
    """
    Print what the plain agents and the rules' check do.

    :param real: What the readers said is true.
    :param worth: What the readers said is worth a pull request.
    """
    agents = [
        answer
        for answer in read_lines(name="plain_agents.jsonl")
        if answer["project"] == BASSTLER
    ]
    for name, answers in (("R1 real", real), ("R2 worth a pull request", worth)):
        verdicts = [
            answers.verdicts[(Origin.PLAIN_AGENT.value, answer["proposal"])]
            for answer in agents
        ]
        print(f"{name}, plain agents: {share_of(verdicts)}")
    distinct = len({answer["proposal"] for answer in agents})
    tokens = sum(answer["tokens"] for answer in agents) // len(agents)
    print(f"R3 {len(agents)} plain agents: {distinct} different proposals")
    print(f"   tokens per plain agent: {tokens}")
    print(
        "code-rules violations worth a pull request: "
        f"{share_of(worth.by_origin(origin=Origin.CODE_RULE))}"
    )


def print_follow_up(*, follow_up: ReaderAnswers) -> None:
    """
    Print what agents that must bring a failing test found.

    :param follow_up: What the readers said of the follow-up's proposals.
    """
    answers = read_lines(name="follow_up_agents.jsonl")
    useful = [
        answer["test_fails_today"]
        and follow_up.verdicts[(Origin.PLAIN_AGENT.value, answer["proposal"])]
        for answer in answers
        if answer["project"] == BASSTLER
    ]
    clean = [
        answer["proposal"] is None
        for answer in answers
        if answer["project"] != BASSTLER
    ]
    print(f"F1 new, proven and worth a pull request, at least 4: {share_of(useful)}")
    print(f"F2 `nothing` on the clean project, at least 2 of 3: {sum(clean)}")


def print_stop(*, clean_project: ReaderAnswers) -> None:
    """
    Print whether readers or agents say when nothing is left.

    :param clean_project: What the readers said of the proposals on the clean project.
    """
    source = (Origin.PLAIN_AGENT.value, COUNTRY_PROPOSAL)
    turned_down = not clean_project.verdicts[source]
    print(f"F3 readers turn down the proposal on the clean project: {turned_down}")
    nothing = [
        answer["answer"] == "nothing" for answer in read_lines(name="stop_agents.jsonl")
    ]
    print(f"F4 `nothing` once the three problems are repaired: {share_of(nothing)}")


def main() -> None:
    """
    Print every number.
    """
    real = ReaderAnswers(
        list_name="real", question="real", readers=REAL_READERS, needed=2
    )
    worth = ReaderAnswers(
        list_name="worth", question="worth", readers=WORTH_READERS, needed=2
    )
    follow_up = ReaderAnswers(
        list_name="follow_up",
        question="worth",
        readers=FOLLOW_UP_READERS,
        needed=2,
    )
    print_hypotheses(real=real, worth=worth)
    print_rivals(real=real, worth=worth)
    print_follow_up(follow_up=follow_up)
    print_stop(
        clean_project=ReaderAnswers(
            list_name="shop",
            question="worth",
            readers=CLEAN_PROJECT_READERS,
            needed=2,
        )
    )
    print(f"all three readers of worth agree: {agreement(answers=worth)}")
    print(f"both readers of real agree: {agreement(answers=real)}")


if __name__ == "__main__":
    main()
