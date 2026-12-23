"""
Draw the places of a proposed rule that the blind readers judge, with wrong ones mixed in.

``python draw_places.py <rule.py> <tree of main> <older tree> <output.json>``
"""

from __future__ import annotations

import difflib
import json
import random
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import libcst
from examples import EXPERIMENT
from places import TreeFiles

from basstler.code_learning.rule_file import RuleFile
from basstler.code_learning.rules import LearnedRule, RulePlace, RuleTarget
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.text_file import TextFile

SEED = 20260
"""
What the draws start from.
"""

PLACE_COUNT = 10
"""
How many places of the rule a reader judges.
"""

WRONG_COUNT = 3
"""
How many wrong changes are mixed in.
"""

CONTEXT_LINES = 8
"""
How many lines around a change a reader sees.
"""


@dataclass(frozen=True, kw_only=True)
class DrawnChange:
    """
    One change a reader is asked about.
    """

    tree: str
    """
    Which tree the file is of.
    """

    path: str
    """
    The file.
    """

    line: int
    """
    The first line of the code changed.
    """

    is_wrong: bool
    """
    Whether the change was made wrong on purpose.
    """

    difference: str
    """
    The change as a diff with some lines around it.
    """


@dataclass(frozen=True, kw_only=True)
class FoundPlace:
    """
    One place with the module it is in.
    """

    tree: str
    """
    Which tree the file is of.
    """

    path: str
    """
    The file in it.
    """

    target: RuleTarget
    """
    The module.
    """

    place: RulePlace
    """
    The place.
    """

    @property
    def new_code(self) -> str:
        """
        The code the rule puts there.
        """
        return self.target.module.module.code_for_node(self.place.replacement)

    def drawn(self, *, is_wrong: bool) -> DrawnChange:
        """
        :return: The change as a reader sees it.
        """
        before = self.target.module.module.code
        after = self.place.applied_alone(target=self.target).code
        return DrawnChange(
            tree=self.tree,
            path=self.path,
            line=self.place.location.start.line,
            is_wrong=is_wrong,
            difference="\n".join(
                difflib.unified_diff(
                    before.splitlines(),
                    after.splitlines(),
                    self.path,
                    self.path,
                    lineterm="",
                    n=CONTEXT_LINES,
                )
            ),
        )

    def made_wrong(
        self, *, others: list[FoundPlace], wrong_code: str | None
    ) -> FoundPlace | None:
        """
        :param others: Other places of the rule.
        :param wrong_code: The code to put there, for a rule that puts the same
            everywhere.
        :return: This place given the new code of another, so that it speaks of the wrong
            things; ``None`` where every other place has the same.
        """
        if wrong_code is not None:
            return replace(
                self,
                place=replace(
                    self.place, replacement=libcst.parse_expression(wrong_code)
                ),
            )
        for other in others:
            if other.new_code != self.new_code:
                return replace(
                    self,
                    place=replace(self.place, replacement=other.place.replacement),
                )
        return None


def found_places(*, rule: LearnedRule, root: Path, tree: str) -> list[FoundPlace]:
    """
    :return: Every place *rule* changes in the files under *root*.
    """
    found: list[FoundPlace] = []
    for path in TreeFiles(root=root.resolve()).paths:
        if not rule.may_apply(source=EditablePythonSourceFile(path=path).read()):
            continue
        target = RuleTarget.from_path(path=path)
        found.extend(
            FoundPlace(
                tree=tree,
                path=path.relative_to(root.resolve()).as_posix(),
                target=target,
                place=place,
            )
            for place in rule.findings(target=target).places
        )
    return found


if __name__ == "__main__":
    rule_path, main_root, older_root, output = (Path(name) for name in sys.argv[1:])
    learned = RuleFile(path=rule_path).load()
    decoys = json.loads(TextFile(path=EXPERIMENT / "decoys.json").read())
    draw = random.Random(SEED)
    on_main = found_places(rule=learned, root=main_root, tree="main")
    draw.shuffle(on_main)
    pool = list(on_main)
    older_count = 0
    if len(pool) < PLACE_COUNT + WRONG_COUNT:
        older = found_places(rule=learned, root=older_root, tree="older")
        older_count = len(older)
        draw.shuffle(older)
        known = {(place.path, place.new_code) for place in pool}
        pool.extend(
            place for place in older if (place.path, place.new_code) not in known
        )
    shown = [place.drawn(is_wrong=False) for place in pool[:PLACE_COUNT]]
    candidates = pool[PLACE_COUNT:] + pool[:PLACE_COUNT]
    wrong = [
        place.made_wrong(
            others=[other for other in pool if other is not place],
            wrong_code=decoys.get(rule_path.parent.name),
        )
        for place in candidates
    ]
    shown.extend(
        place.drawn(is_wrong=True)
        for place in [place for place in wrong if place is not None][:WRONG_COUNT]
    )
    draw.shuffle(shown)
    TextFile(path=output).write(
        text=json.dumps(
            {
                "on_main": [
                    {"path": place.path, "line": place.place.location.start.line}
                    for place in on_main
                ],
                "older_places": older_count,
                "shown": [asdict(change) for change in shown],
            },
            indent=1,
        )
    )
