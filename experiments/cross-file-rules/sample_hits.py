"""
Lists what every rule reports in a commit, and draws the sample a reader judges.
"""

from __future__ import annotations

import json
import random
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from cyclopts import App

from basstler.code_catalogue.definitions import AnyDefinition
from basstler.cross_file_rules.calls import CallSite
from basstler.cross_file_rules.repeated_field import RepeatedField
from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.cross_file_rules.rule import CrossFileRule, Hit, HitPlace
from basstler.cross_file_rules.rules import CROSS_FILE_RULES
from basstler.cross_file_rules.unused_method import FunctionUse
from basstler.text_file import TextFile

SEED = 20261223
"""
What the counted samples are drawn with.
"""

app = App(help="List and sample what the cross-file rules report.")
"""
The command line.
"""


@dataclass(frozen=True)
class ReportedHit:
    """
    A hit with the code a reader needs to judge it.
    """

    code: RepositoryCode
    """
    The repository.
    """

    found: object
    """
    What the rule found.
    """

    hit: Hit
    """
    How the rule reports it.
    """

    most_places: int = 5
    """
    How many places the reader is shown.
    """

    most_lines: int = 60
    """
    How many lines of one place the reader is shown.
    """

    @property
    def key(self) -> str:
        """
        What tells the hit apart within its rule and repository.
        """
        first = self.hit.places[0]
        return f"{first.file.as_posix()}:{first.lines.first} {first.name}"

    def line(self) -> str:
        """
        :return: The hit as one JSON line.
        """
        places = [
            {
                "file": place.file.as_posix(),
                "first_line": place.lines.first,
                "last_line": place.lines.last,
                "name": place.name,
            }
            for place in self.hit.places
        ]
        return json.dumps({"subject": self.hit.subject, "places": places})

    def shown(self) -> str:
        """
        :return: The hit as the reader sees it.
        """
        places = self.hit.places[: self.most_places]
        parts = [f"Reported: {self.hit.subject}", *map(self.surroundings, places)]
        left = len(self.hit.places) - len(places)
        if left:
            others = self.hit.places[self.most_places :]
            names = ", ".join(place.name for place in others[:20])
            parts.append(f"... and {left} more places: {names}")
        if isinstance(self.found, CallSite):
            parts.append(self.definition("What is called", self.found.callee))
        if isinstance(self.found, RepeatedField) and self.found.mixin:
            parts.append(self.definition("Exists already", self.found.mixin.owner))
        if isinstance(self.found, FunctionUse):
            parts.append(
                f"Its name is written {self.found.in_tests} times in the tests and "
                "nowhere else in the repository."
            )
        return "\n\n".join(parts)

    def surroundings(self, place: HitPlace) -> str:
        """
        :param place: A place of the hit.
        :return: The code of the innermost definition around it.
        """
        around = [
            one
            for one in (*self.code.functions, *self.code.classes)
            if one.file == place.file
            and one.lines.first <= place.lines.first
            and one.lines.last >= place.lines.last
        ]
        first, last = place.lines.first - 5, place.lines.last + 5
        if around:
            inner = min(around, key=lambda one: one.lines.last - one.lines.first)
            first, last = inner.lines.first, inner.lines.last
        if last - first > self.most_lines:
            first = max(first, place.lines.first - self.most_lines // 2)
            last = min(last, first + self.most_lines)
        return self.excerpt(place.name, place.file, first, last)

    def definition(self, heading: str, definition: AnyDefinition) -> str:
        """
        :param heading: Why it is shown.
        :param definition: A definition.
        :return: Its first lines.
        """
        last = min(definition.lines.last, definition.lines.first + self.most_lines)
        name = f"{heading}: {definition.qualified_name}"
        return self.excerpt(name, definition.file, definition.lines.first, last)

    def excerpt(self, name: str, file: PurePosixPath, first: int, last: int) -> str:
        """
        :param name: What the lines hold.
        :param file: The file.
        :param first: The first line shown.
        :param last: The last line shown.
        :return: The lines with their numbers.
        """
        source = self.code.reader.sources[file].text.splitlines()
        numbered = [
            f"{number:5} {source[number - 1]}"
            for number in range(max(first, 1), min(last, len(source)) + 1)
        ]
        return "\n".join([f"{name} ({file.as_posix()})", *numbered])


def reported_hits(rule: CrossFileRule, code: RepositoryCode) -> list[ReportedHit]:
    """
    :param rule: A rule.
    :param code: A repository.
    :return: Everything it reports, by file and line.
    """
    found = rule.found_in_python(rule.records(code))
    reported = [ReportedHit(code, one, rule.hit(one)) for one in found]
    return sorted(reported, key=lambda one: one.hit.order)


def write_lines(path: Path, lines: Iterable[str]) -> None:
    """
    :param path: A file to write.
    :param lines: Its lines.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    TextFile(path).write("".join(f"{line}\n" for line in lines))


@app.default
def sample(
    checkout: Path,
    commit: str,
    repository: str,
    *,
    sizes: int = 30,
    leave_out: tuple[PurePosixPath, ...] = (),
    seen: Path | None = None,
    packets: Path,
) -> None:
    """
    Write every hit and the sampled ones to :file:`hits/`, and what the reader gets.

    :param checkout: The repository.
    :param commit: The commit read.
    :param repository: The name its files are written under.
    :param sizes: How many hits of each rule are drawn.
    :param leave_out: A directory whose code is not the repository's own.
    :param seen: A file naming, by line, hits read while the rules were made.
    :param packets: Where the texts for the reader are written.
    """
    code = RepositoryCode.at_revision(checkout, commit, leave_out)
    known = set(TextFile(seen).read().splitlines()) if seen else set()
    here = Path(__file__).parent
    for name, rule in CROSS_FILE_RULES.items():
        reported = reported_hits(rule, code)
        unseen = [one for one in reported if f"{name} {one.key}" not in known]
        drawn = random.Random(SEED).sample(unseen, min(sizes, len(unseen)))
        hits = here / "hits" / repository
        write_lines(hits / f"{name}.jsonl", (one.line() for one in reported))
        write_lines(hits / f"{name}.sample.jsonl", (one.line() for one in drawn))
        shown = [
            f"=== HIT {number} ===\n{one.shown()}\n"
            for number, one in enumerate(drawn, 1)
        ]
        write_lines(packets / repository / f"{name}.txt", shown)
        print(repository, name, len(reported), len(unseen), len(drawn))


if __name__ == "__main__":
    app()
