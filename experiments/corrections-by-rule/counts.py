"""
Join the readers' answers and count the corrections and pull requests behind each rule.

``python counts.py <results folder> <reader or wide>`` prints the counts as JSON.
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from basstler.text_file import TextFile


@dataclass(frozen=True, kw_only=True)
class Readings:
    """
    What two readers answered about every item.
    """

    results: Path
    """
    The results folder.
    """

    question: str
    """
    The start of the names of the folders that hold the answers.
    """

    def read(self, *, name: str) -> Any:
        """
        :return: A result file.
        """
        return json.loads(TextFile(path=self.results / name).read())

    def answers(self, *, reader: int) -> dict[str, dict[str, Any]]:
        """
        :return: One reader's answer to each item.
        """
        order = self.read(name=f"reader_{reader}/order.json")
        found: dict[str, dict[str, Any]] = {}
        for start in range(0, len(order), 30):
            path = (
                self.results / f"{self.question}_{reader}/{start // 30 + 1}_answer.txt"
            )
            text = TextFile(path=path).read()
            batch = json.loads(text[text.index("[") : text.rindex("]") + 1])
            for name, (number, answer) in zip(
                order[start : start + 30], enumerate(batch, 1), strict=True
            ):
                if answer["number"] != number:
                    raise ValueError(path, number)
                found[name] = answer
        return found

    @staticmethod
    def interval(*, values: list[float]) -> list[float]:
        """
        :return: What the middle 95% of the values lies between.
        """
        ordered = sorted(values)
        return [ordered[int(len(ordered) * part)] for part in (0.025, 0.975)]

    @staticmethod
    def share_interval(*, hits: int, places: int) -> list[float]:
        """
        :return: The 95% Wilson interval of a share, for too few places to redraw.
        """
        share, spread = hits / places, 1.96**2 / places
        middle = share + spread / 2
        reach = 1.96 * (share * (1 - share) / places + spread / 4 / places) ** 0.5
        return [(middle - reach) / (1 + spread), (middle + reach) / (1 + spread)]

    def counts(self, *, both: bool) -> dict[str, Any]:
        """
        :param both: Whether only a rule both readers name counts, or any either names.
        :return: The first two numbers with their intervals, and each rule's places.
        """
        first, second = (self.answers(reader=reader) for reader in (1, 2))
        named = {it["number"]: it for it in self.read(name="rules.json")}
        places: dict[int, list[dict[str, Any]]] = defaultdict(list)
        by_merge: dict[str, list[set[int]]] = defaultdict(list)
        for item in self.read(name="sample.json"):
            sides = {first[item["name"]]["rule"]}, {second[item["name"]]["rule"]}
            rules = (sides[0] & sides[1] if both else sides[0] | sides[1]) - {0}
            by_merge[item["merge"]].append(rules)
            for rule in rules:
                places[rule].append(item)
        draw = random.Random(20261225)
        shares, returning = [], []
        for _ in range(10_000):
            drawn = draw.choices(list(by_merge.values()), k=len(by_merge))
            answers = [rules for many in drawn for rules in many]
            shares.append(sum(map(bool, answers)) / len(answers))
            seen = Counter(
                rule
                for many in drawn
                for rule in set().union(*many)
                if not named[rule]["has_checker"]
            )
            returning.append(sum(count >= 5 for count in seen.values()))
        with_rule = sum(bool(rules) for many in by_merge.values() for rules in many)
        ranked = [
            {
                "rule": rule,
                "name": named[rule]["name"],
                "has_checker": named[rule]["has_checker"],
                "pull_requests": len({it["merge"] for it in items}),
                "corrections": [it["name"] for it in items],
            }
            for rule, items in places.items()
        ]
        return {
            "with_rule": with_rule,
            "interval": self.interval(values=shares),
            "rules_in_5": sum(
                it["pull_requests"] >= 5 and not it["has_checker"] for it in ranked
            ),
            "rules_in_5_interval": self.interval(values=returning),
            "rules": sorted(ranked, key=lambda it: (-it["pull_requests"], it["rule"])),
        }

    def agreement(self) -> dict[str, Any]:
        """
        :return: How the readers' answers compare, and their answers to planted items.
        """
        first, second = (self.answers(reader=reader) for reader in (1, 2))
        planted = json.loads(
            TextFile(path=Path(__file__).parent / "planted.json").read()
        )
        return {
            "answers": Counter(
                " / ".join(sorted("none" if not it else "rule" for it in rules))
                + (" same" if rules[0] == rules[1] else " different")
                for name in first
                if name.startswith("drawn")
                for rules in [(first[name]["rule"], second[name]["rule"])]
            ),
            "why": Counter(
                " / ".join(sorted((first[name]["why"], second[name]["why"])))
                for name in first
                if name.startswith("drawn")
            ),
            "planted_right": [
                sum(answers[it["name"]]["rule"] == it["expected"] for it in planted)
                for answers in (first, second)
            ],
        }


if __name__ == "__main__":
    readings = Readings(results=Path(sys.argv[1]), question=sys.argv[2])
    print(
        json.dumps(
            {
                "agreement": readings.agreement(),
                "both_name_it": readings.counts(both=True),
                "either_names_it": readings.counts(both=False),
            },
            indent=1,
        )
    )
