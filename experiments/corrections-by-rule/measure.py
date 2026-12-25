"""
Run the prototypes on the drawn corrections and on main, and write what the readers of
the places see.

``python measure.py <full clone> <main commit> <results folder>``
"""

from __future__ import annotations

import ast
import json
import random
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory

from collect import History
from prototypes import PROTOTYPES
from readers import SEED

from basstler.code_rules.checker import CodeRuleChecker
from basstler.text_file import TextFile


@dataclass(frozen=True, kw_only=True)
class CodePlace:
    """
    Neighbouring lines of a file at one commit.
    """

    name: str
    """
    What the place is called in the results.
    """

    path: str
    """
    The file.
    """

    text: str
    """
    The text of the file.
    """

    lines: frozenset[int]
    """
    The lines.
    """

    def reported(self, *, checker: CodeRuleChecker) -> list[CodePlace]:
        """
        :return: The places touching this one that a checker reports.
        """
        with TemporaryDirectory() as folder:
            file = TextFile(path=Path(folder) / "module.py")
            file.write(text=self.text)
            return [
                replace(self, lines=frozenset(range(it.first_line, it.last_line + 1)))
                for it in checker.violations(path=file.path)
                if it.touches(lines=set(self.lines))
            ]

    def render(self, *, beside: int = 25) -> str:
        """
        :param beside: How many lines are shown on each side.
        :return: The place with its first 30 lines marked.
        """
        first = min(self.lines)
        start = max(1, first - beside)
        shown = self.text.split("\n")[start - 1 : first + 30 + beside]
        marked = "\n".join(
            f"{'>' if line in self.lines and line < first + 30 else ' '} {text}"
            for line, text in enumerate(shown, start)
        )
        return f"`{self.path}`\n\n```python\n{marked}\n```"


if __name__ == "__main__":
    history = History(root=Path(sys.argv[1]), branch=sys.argv[2])
    results = Path(sys.argv[3])

    # %% the places: old lines of drawn corrections, and functions and files of main

    drawn = [
        CodePlace(
            name=it["name"],
            path=it["path"],
            text=history.git("show", f"{it['commit']}^:{it['path']}"),
            lines=frozenset(it["lines"]),
        )
        for it in json.loads(TextFile(path=results / "sample.json").read())
    ]
    files = [
        CodePlace(name=f"file {path}", path=path, text=text, lines=frozenset(lines))
        for path in history.git(
            "ls-tree", "-r", "--name-only", history.branch
        ).splitlines()
        if path.endswith(".py")
        and {"experiments", "dataset"}.isdisjoint(path.split("/"))
        for text in [history.git("show", f"{history.branch}:{path}")]
        for lines in [range(1, text.count("\n") + 2)]
    ]
    functions = [
        replace(
            file,
            name=f"function {file.path}:{node.lineno}",
            lines=frozenset(range(node.lineno, node.end_lineno + 1)),
        )
        for file in files
        for node in ast.walk(ast.parse(file.text))
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    ]
    places = drawn + random.Random(SEED).sample(functions, 200)

    # %% what a reader judges: reported places, mixed with as many others

    rules = json.loads(TextFile(path=results / "rules.json").read())
    for rule, checker in PROTOTYPES.items():
        reports = {it.name: it.reported(checker=checker)[:1] for it in places}
        others = [it for it in places if not reports[it.name]]
        whole = [found for it in files for found in it.reported(checker=checker)]
        for kind, found in (
            ("fixed", [report for it in reports.values() for report in it]),
            ("whole", whole),
        ):
            draw = random.Random(SEED)
            judged = draw.sample(found, min(40, len(found)))
            shown = judged + draw.sample(others, len(judged))
            draw.shuffle(shown)
            folder = results / "places" / f"{rule}-{kind}"
            folder.mkdir(parents=True, exist_ok=True)
            TextFile(path=folder / "1_prompt.md").write(
                text=f"# The rule\n\n{rules[rule - 1]['statement']}\n\n"
                + "\n\n".join(
                    f"## Place {number}\n\n{it.render()}"
                    for number, it in enumerate(shown, 1)
                )
            )
            TextFile(path=folder / "places.json").write(
                text=json.dumps(
                    {
                        "reported": [it.name for it in found],
                        "judged": [[it.name, it in judged] for it in shown],
                    },
                    indent=1,
                )
            )
