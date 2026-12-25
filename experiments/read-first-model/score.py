"""
Compare the answers with the truth.

``python score.py {match|check|measure} <clone> <results of read-first> <results>``
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from ask import RUNS, Question, RankedFunction
from follow import Origin
from history import History
from measure import CHANCE, Measurement, ReadPullRequest
from records import Case, PullRequest, RepairedFunction, StoredRecord, Verdict
from truth import READERS, Reading

from basstler.text_file import TextFile

MODEL = "model"
"""The name of the average over the runs."""

COMPLEX = "e complex"
"""The simple order the model is compared with."""

LETTERS_OF_PART = 60_000
"""When a prompt for a reader is long enough."""

CHECKED_COUNT = 60
"""How many sentences about functions never repaired are checked."""

CHECKED_TOGETHER = 6
"""How many of them one reader checks."""


class Match(StoredRecord):
    """What one reader says about the two sentences about a repaired function."""

    item: int
    """The number of the function in the stored truth, from 1."""
    first: str
    """Whether the sentence of the first run names the mistake: ``yes`` or ``no``."""
    second: str
    """Whether the sentence of the second run does."""
    reason: str
    """Why, in a sentence."""


class Drawn(StoredRecord):
    """A sentence about a function never repaired, drawn to be checked."""

    sentence: int
    """Its number, from 1."""
    run: int
    """The run it comes from."""
    pull_request_number: int
    """The pull request it is about."""
    path: str
    """The file of the function after the merge."""
    qualified_name: str
    """The function."""
    mistake: str
    """What the model wrote."""


class Checked(StoredRecord):
    """What the reader who checked the code says about a drawn sentence."""

    sentence: int
    """The number of the sentence."""
    real: str
    """Whether it names a real mistake: ``yes``, ``no`` or ``unclear``."""
    on_main: str
    """Whether the mistake is still there."""
    why: str
    """What the code shows."""


@dataclass(frozen=True)
class AnsweredPullRequest(ReadPullRequest):
    """A pull request with the orders the model gave, one a run."""

    answered: tuple[tuple[int, ...], ...]
    """The places of the functions in the order of reading, by run."""

    def reached(self, *, wholly: bool = False) -> dict[str, float]:
        """:return: As :meth:`ReadPullRequest.reached`, with the runs and their average."""
        by_run = {
            f"{MODEL}, run {run}": sum(
                shares[it] // 1 if wholly else shares[it] for it in self.repaired
            )
            for run, order in zip(RUNS, self.answered, strict=True)
            for shares in [self.shares_read(list(order))]
        }
        average = sum(by_run.values()) / len(by_run)
        return super().reached(wholly=wholly) | by_run | {MODEL: average}


@dataclass(frozen=True)
class Experiment:
    """The stored truth, questions and answers."""

    clone: Path
    """The repository."""
    earlier: Path
    """The results of the earlier experiment."""
    folder: Path
    """The results of this one."""

    @cached_property
    def pull_requests(self) -> list[PullRequest]:
        """:return: The pull requests of the sample."""
        return PullRequest.read_all(self.earlier / "pull_requests.jsonl")

    @cached_property
    def tuning(self) -> list[int]:
        """:return: The orders of the pull requests the wording was tuned on."""
        return json.loads(TextFile(path=self.folder / "tuning.json").read())

    @cached_property
    def repaired(self) -> dict[int, RepairedFunction]:
        """:return: The repaired functions that count, by their number in the truth."""
        every = RepairedFunction.read_all(self.folder / "repaired.jsonl")
        return {
            number: it
            for number, it in enumerate(every, start=1)
            if it.writer not in self.tuning
        }

    @cached_property
    def ranked(self) -> dict[tuple[int, int], list[RankedFunction]]:
        """:return: What was answered, by run and pull request."""
        questions = Question.read_all(self.folder / "questions.jsonl")
        return {
            (it.run, it.order): it.ranked(self.folder)
            for it in questions
            if it.order not in self.tuning
        }

    @cached_property
    def sentences(self) -> dict[tuple[int, int, int], str]:
        """:return: The sentences by run, pull request and place of the function."""
        return {
            (*question, it.function): it.mistake
            for question, functions in self.ranked.items()
            for it in functions
        }

    def answered(self) -> list[AnsweredPullRequest]:
        """:return: The pull requests that count, with their repaired functions."""
        positions: dict[int, list[int]] = defaultdict(list)
        for it in self.repaired.values():
            positions[it.writer].append(it.position)
        return [
            AnsweredPullRequest(
                functions=self.pull_requests[order].functions,
                repaired=tuple(repaired),
                answered=tuple(
                    tuple(it.function for it in self.ranked[run, order]) for run in RUNS
                ),
            )
            for order, repaired in positions.items()
        ]

    def matching_items(self) -> Iterator[str]:
        """:return: Each repaired function with its repairs and its two sentences."""
        reading = Reading(History(self.clone), self.pull_requests, {}, [])
        cases = {it.number: it for it in Case.read_all(self.earlier / "cases.jsonl")}
        told = Verdict.read_all(self.earlier / "reader_1.jsonl")
        reasons = {it.case: it.reason for it in told}
        origins = Origin.read_all(self.folder / "origins.jsonl")
        for number, it in self.repaired.items():
            text = f"\n# Item {number}\n"
            for origin in origins:
                if (origin.writer, origin.position) != (it.writer, it.position):
                    continue
                merge = self.pull_requests[origin.repair].merge
                title, *_ = reading.history.git(
                    "log", "-1", "--format=%b", merge
                ).split("\n")
                text += f"\n## Repair: {title}\n\nWrong was: {reasons[origin.case]}\n"
                text += f"\n```diff\n{reading.shown(cases[origin.case])}\n```\n"
            for letter, run in zip("AB", RUNS, strict=True):
                sentence = self.sentences[run, it.writer, it.position]
                text += f"\nSentence {letter}: {sentence or '(empty)'}\n"
            yield text

    def draw(self) -> list[Drawn]:
        """:return: The sentences to check, drawn from all about functions never repaired."""
        known = {
            (it.writer, it.position)
            for folder in (self.earlier, self.folder)
            for it in RepairedFunction.read_all(folder / "repaired.jsonl")
        }
        never = [
            place
            for place, sentence in sorted(self.sentences.items())
            if sentence.strip() and place[1:] not in known
        ]
        drawn = random.Random("sentences").sample(never, CHECKED_COUNT)
        return [
            Drawn(
                sentence=number,
                run=run,
                pull_request_number=self.pull_requests[order].number,
                path=self.pull_requests[order].functions[position].path,
                qualified_name=self.pull_requests[order]
                .functions[position]
                .qualified_name,
                mistake=self.sentences[run, order, position],
            )
            for number, (run, order, position) in enumerate(drawn, start=1)
        ]

    def read_answers[Kind: StoredRecord](
        self, kind: type[Kind], name: str
    ) -> list[Kind]:
        """:return: The answers of every part of one reader, whose files start with a name."""
        return [
            kind.from_json(data=json.loads(line))
            for path in sorted((self.folder / "answers").glob(f"{name}_*.jsonl"))
            for line in TextFile(path=path).read().splitlines()
            if line.startswith("{")
        ]

    def matches(self) -> dict[str, float | int]:
        """:return: How often a sentence names the repaired mistake."""
        readers = [
            {
                (it.item, run): verdict == "yes"
                for it in self.read_answers(Match, f"match_{reader}")
                for run, verdict in zip(RUNS, (it.first, it.second), strict=True)
            }
            for reader in READERS
        ]
        pairs = [
            (tuple(it[number, run] for it in readers), run)
            for number in self.repaired
            for run in RUNS
        ]
        both = Counter(run for said, run in pairs if all(said))
        return {
            "sentences": len(pairs),
            "empty": sum(
                not self.sentences[run, it.writer, it.position].strip()
                for it in self.repaired.values()
                for run in RUNS
            ),
            "both readers say yes, percent": 100 * both.total() / len(pairs),
            **{
                f"run {run}, percent": 100 * both[run] / len(self.repaired)
                for run in RUNS
            },
            "in at least one run, percent": 100
            * sum(
                any(all(it[number, run] for it in readers) for run in RUNS)
                for number in self.repaired
            )
            / len(self.repaired),
            "readers agree, percent": 100
            * sum(len(set(said)) == 1 for said, _ in pairs)
            / len(pairs),
        }

    def steadiness(self) -> dict[str, float]:
        """
        :return: How alike the orders are, as the average over the pull requests of the
            correlation of places: 1 the same, 0 nothing in common.
        """
        questions = Question.read_all(self.folder / "questions.jsonl")
        shown = {(it.run, it.order): it.positions for it in questions}
        orders = sorted({order for _, order in self.ranked})
        many = [it for it in orders if len(self.pull_requests[it].functions) > 2]
        given = {
            place: [it.function for it in functions]
            for place, functions in self.ranked.items()
        }
        compared = {
            "run 1 with run 2": [(given[1, it], given[2, it]) for it in many],
            "run 1 with its list": [(given[1, it], shown[1, it]) for it in many],
            "run 2 with its list": [(given[2, it], shown[2, it]) for it in many],
            "run 2 with the diff": [(given[2, it], shown[1, it]) for it in many],
        }
        return {
            name: sum(place_correlation(*it) for it in pairs) / len(pairs)
            for name, pairs in compared.items()
        }


def place_correlation(first: list[int], second: list[int]) -> float:
    """:return: Spearman's correlation of two orders of the same things."""
    places = {it: place for place, it in enumerate(second)}
    count = len(first)
    apart = sum((place - places[it]) ** 2 for place, it in enumerate(first))
    return 1 - 6 * apart / (count * (count**2 - 1))


def grouped(items: list[str]) -> Iterator[str]:
    """:return: Items put together until a prompt is long enough."""
    part = ""
    for item in items:
        part += item
        if len(part) > LETTERS_OF_PART:
            yield part
            part = ""
    if part:
        yield part


if __name__ == "__main__":
    step = sys.argv[1]
    experiment = Experiment(*map(Path, sys.argv[2:]))
    prompts: dict[str, str] = {}
    if step == "match":
        items = list(experiment.matching_items())
        for reader in READERS:
            shuffled = random.Random(reader).sample(items, len(items))
            for part, text in enumerate(grouped(shuffled)):
                prompts[f"match_{reader}_{part:02}"] = text
    if step == "check":
        drawn = experiment.draw()
        Drawn.write_all(drawn, path=experiment.folder / "drawn.jsonl")
        for start in range(0, CHECKED_COUNT, CHECKED_TOGETHER):
            prompts[f"check_{start // CHECKED_TOGETHER:02}"] = "\n".join(
                f"Sentence {it.sentence}, `{it.qualified_name}` in "
                f"pull_request_{it.pull_request_number}/{it.path}: {it.mistake}\n"
                for it in drawn[start : start + CHECKED_TOGETHER]
            )
    for name, text in prompts.items():
        TextFile(path=experiment.folder / "prompts" / f"{name}.md").write(text=text)
    if step in {"control", "measure"}:
        measurement = Measurement(experiment.answered())
        report = {
            "labels swapped by line": measurement.swapped(by_line=True),
            "labels swapped by function": measurement.swapped(by_line=False),
        }
        if step == "measure":
            pairs = [(MODEL, COMPLEX), (MODEL, CHANCE), (COMPLEX, CHANCE)]
            report = measurement.report(compared=pairs)
            report["sentences about repaired functions"] = experiment.matches()
            report["likeness of the orders"] = experiment.steadiness()
            checked = experiment.read_answers(Checked, "check")
            report["sentences about functions never repaired"] = {
                "real": Counter(it.real for it in checked),
                "real and still on main": Counter(
                    it.on_main for it in checked if it.real == "yes"
                ),
            }
        TextFile(path=experiment.folder / f"{step}.json").write(
            text=f"{json.dumps(report, indent=1)}\n"
        )
