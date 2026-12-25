"""
Compare the answers with the truth.

``python score.py {match|check|control|measure|sources} <clone> <results of read-first> <results>``
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path
from typing import Any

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

BATCH = "Land "
"""How the title of a pull request begins that lands several fixes at once."""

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
    place: str
    """The function, with the folder of its pull request and its file."""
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
    repairs: frozenset[int] | None = None
    """The orders of the only repairs that count, nothing when all do."""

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
            and (self.repairs is None or it.first_repair in self.repairs)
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

    def by_source(self) -> dict[str, dict[str, Any]]:
        """
        :return: The numbers for functions first repaired by a pull request that lands
            several fixes at once, and for the others. Not planned.
        """
        history = History(self.clone)
        orders = frozenset(it.order for it in self.pull_requests)
        batches = frozenset(
            it.order
            for it in self.pull_requests
            if history.git("log", "-1", "--format=%b", it.merge).startswith(BATCH)
        )
        found: dict[str, dict[str, Any]] = {}
        for name, repairs in (("batch", batches), ("other", orders - batches)):
            part = replace(self, repairs=repairs)
            measurement = Measurement(part.answered())
            found[name] = {
                "repaired functions": len(part.repaired),
                "numbers": measurement.numbers(),
                "intervals": measurement.intervals([(MODEL, COMPLEX)]),
                "sentences": part.matches(),
            }
        return found

    def matching_items(self) -> list[str]:
        """:return: Each repaired function with its repairs and its two sentences."""
        reading = Reading(History(self.clone), self.pull_requests, {}, [])
        cases = {it.number: it for it in Case.read_all(self.earlier / "cases.jsonl")}
        told = Verdict.read_all(self.earlier / "reader_1.jsonl")
        reasons = {it.case: it.reason for it in told}
        repairs: dict[tuple[int | None, int | None], str] = defaultdict(str)
        for it in Origin.read_all(self.folder / "origins.jsonl"):
            merge = self.pull_requests[it.repair].merge
            body = reading.history.git("log", "-1", "--format=%b", merge)
            repairs[it.writer, it.position] += (
                f"\n## Repair: {body.splitlines()[0]}\n\nWrong was: {reasons[it.case]}\n"
                f"\n```diff\n{reading.shown(cases[it.case])}\n```\n"
            )
        return [
            f"\n# Item {number}\n{repairs[it.writer, it.position]}"
            + "".join(
                f"\nSentence {letter}: "
                f"{self.sentences[run, it.writer, it.position] or '(empty)'}\n"
                for letter, run in zip("AB", RUNS, strict=True)
            )
            for number, it in self.repaired.items()
        ]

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
                place=f"`{function.qualified_name}` in "
                f"pull_request_{self.pull_requests[order].number}/{function.path}",
                mistake=self.sentences[run, order, position],
            )
            for number, (run, order, position) in enumerate(drawn, start=1)
            for function in [self.pull_requests[order].functions[position]]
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
        said: dict[tuple[int, int], list[bool]] = defaultdict(list)
        for reader in READERS:
            for it in self.read_answers(Match, f"match_{reader}"):
                if it.item not in self.repaired:
                    continue
                for run, verdict in zip(RUNS, (it.first, it.second), strict=True):
                    said[run, it.item].append(verdict == "yes")
        both = Counter(run for (run, _), it in said.items() if all(it))
        agreed = sum(len(set(it)) == 1 for it in said.values())
        return {
            "sentences": len(said),
            "with two readers": sum(len(it) == 2 for it in said.values()),
            "empty": sum(
                not self.sentences[run, it.writer, it.position].strip()
                for it in self.repaired.values()
                for run in RUNS
            ),
            "both readers say yes": both.total(),
            "both readers say yes, percent": 50 * both.total() / len(self.repaired),
            **{f"run {run}, yes": both[run] for run in RUNS},
            "readers agree, percent": 100 * agreed / len(said),
        }

    def steadiness(self) -> dict[str, float]:
        """:return: The average :func:`place_correlation` of the orders given and shown."""
        questions = Question.read_all(self.folder / "questions.jsonl")
        shown = {(it.run, it.order): it.positions for it in questions}
        compared: dict[str, list[float]] = defaultdict(list)
        for order in {order for _, order in self.ranked}:
            first, second = (
                [it.function for it in self.ranked[run, order]] for run in RUNS
            )
            if len(first) < 3:
                continue
            for name, one, other in (
                ("run 1 with run 2", first, second),
                ("run 1 with its list", first, shown[1, order]),
                ("run 2 with its list", second, shown[2, order]),
                ("run 2 with the diff", second, shown[1, order]),
            ):
                compared[name].append(place_correlation(one, other))
        return {name: sum(it) / len(it) for name, it in compared.items()}


def place_correlation(first: Sequence[int], second: Sequence[int]) -> float:
    """
    :return: Spearman's correlation of two orders of the same things: 1 the same, 0 nothing
        in common, -1 the reverse.
    """
    places = {it: place for place, it in enumerate(second)}
    apart = sum((place - places[it]) ** 2 for place, it in enumerate(first))
    return 1 - 6 * apart / (len(first) * (len(first) ** 2 - 1))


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
        items = experiment.matching_items()
        for reader in READERS:
            shuffled = random.Random(reader).sample(items, len(items))
            for part, text in enumerate(grouped(shuffled)):
                prompts[f"match_{reader}_{part:02}"] = text
    if step == "check":
        drawn = experiment.draw()
        Drawn.write_all(drawn, path=experiment.folder / "drawn.jsonl")
        for start in range(0, CHECKED_COUNT, CHECKED_TOGETHER):
            prompts[f"check_{start // CHECKED_TOGETHER:02}"] = "\n".join(
                f"Sentence {it.sentence}, {it.place}: {it.mistake}\n"
                for it in drawn[start : start + CHECKED_TOGETHER]
            )
    for name, text in prompts.items():
        TextFile(path=experiment.folder / "prompts" / f"{name}.md").write(text=text)
    if step == "sources":
        TextFile(path=experiment.folder / "sources.json").write(
            text=f"{json.dumps(experiment.by_source(), indent=1)}\n"
        )
    if step in {"control", "measure"}:
        measurement = Measurement(experiment.answered())
        report = {"labels swapped by line": measurement.swapped(by_line=True)}
        if step == "measure":
            checked = experiment.read_answers(Checked, "check")
            report = measurement.report(
                compared=[(MODEL, COMPLEX), (MODEL, CHANCE), (COMPLEX, CHANCE)]
            ) | {
                "sentences about repaired functions": experiment.matches(),
                "likeness of the orders": experiment.steadiness(),
                "sentences about functions never repaired": Counter(
                    f"real {it.real}, on main {it.on_main}" for it in checked
                ),
            }
        TextFile(path=experiment.folder / f"{step}.json").write(
            text=f"{json.dumps(report, indent=1)}\n"
        )
