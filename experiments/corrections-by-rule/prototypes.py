"""
Prototypes of checkers for the rules that stand behind most self-corrections.

``python prototypes.py <file>...`` prints what each prototype reports in Python files.
"""

from __future__ import annotations

import ast
import sys
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import override

from basstler.code_rules.checker import CodeRuleChecker, CodeRuleViolation
from basstler.text_file import TextFile


class UnfrozenDataclassChecker(CodeRuleChecker):
    """
    Finds dataclasses that are not frozen though their file never changes a field.
    """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        nodes = list(ast.walk(ast.parse(TextFile(path=path).read())))
        changed = {
            name.attr
            for node in nodes
            for name in ast.walk(node)
            if isinstance(name, ast.Attribute)
            and (
                isinstance(name.ctx, ast.Store | ast.Del)
                or (isinstance(node, ast.Subscript) and node.value is name)
                and isinstance(node.ctx, ast.Store | ast.Del)
                or (isinstance(node, ast.Attribute) and node.value is name)
                and node.attr in ("append", "extend", "add", "update", "pop", "clear")
            )
        }
        for node in nodes:
            if not isinstance(node, ast.ClassDef) or any(
                ast.unparse(base).endswith(("Error", "Exception"))
                for base in node.bases
            ):
                continue
            fields = {
                it.target.id
                for it in node.body
                if isinstance(it, ast.AnnAssign) and isinstance(it.target, ast.Name)
            }
            for decorator in node.decorator_list:
                text = ast.unparse(decorator)
                if (
                    text.partition("(")[0].endswith("dataclass")
                    and "frozen=True" not in text
                    and fields.isdisjoint(changed)
                ):
                    yield CodeRuleViolation(
                        path=path,
                        first_line=decorator.lineno,
                        last_line=node.lineno,
                        description=f"{node.name} can be frozen",
                    )


class RepeatedFieldChecker(CodeRuleChecker):
    """
    Finds a field that classes of one file declare alike though none inherits another.
    """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        declared: dict[tuple[str, str], list[tuple[ast.ClassDef, ast.AnnAssign]]] = (
            defaultdict(list)
        )
        for node in ast.walk(ast.parse(TextFile(path=path).read())):
            for it in node.body if isinstance(node, ast.ClassDef) else ():
                if isinstance(it, ast.AnnAssign):
                    key = ast.unparse(it.target), ast.unparse(it.annotation)
                    declared[key].append((node, it))
        for (name, _), places in declared.items():
            bases = {ast.unparse(base) for owner, _ in places for base in owner.bases}
            unrelated = [it for owner, it in places if owner.name not in bases]
            for it in unrelated if len(unrelated) > 1 else ():
                yield CodeRuleViolation(
                    path=path,
                    first_line=it.lineno,
                    last_line=it.end_lineno,
                    description=f"{name} is declared alike in {len(unrelated)} classes",
                )


class RepeatedStatementsChecker(CodeRuleChecker):
    """
    Finds neighbouring statements that stand in one file twice.
    """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        places: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for node in ast.walk(ast.parse(TextFile(path=path).read())):
            if not isinstance(node, ast.FunctionDef):
                continue
            body = node.body[ast.get_docstring(node) is not None :]
            for start in range(len(body)):
                for stop in range(start + 1, len(body) + 1):
                    part = body[start:stop]
                    if sum(1 for it in part for _ in ast.walk(it)) >= 30:
                        key = " ".join(ast.dump(it) for it in part)
                        places[key].append((part[0].lineno, part[-1].end_lineno))
                        break
        for spans in places.values():
            for first_line, last_line in spans if len(spans) > 1 else ():
                yield CodeRuleViolation(
                    path=path,
                    first_line=first_line,
                    last_line=last_line,
                    description=f"the same statements stand here {len(spans)} times",
                )


PROTOTYPES = {
    29: RepeatedStatementsChecker(),
    56: RepeatedFieldChecker(),
    75: UnfrozenDataclassChecker(),
}
"""
The prototypes by the number of their rule.
"""

if __name__ == "__main__":
    for path in map(Path, sys.argv[1:]):
        for rule, prototype in PROTOTYPES.items():
            for violation in prototype.violations(path=path):
                print(rule, violation.render())
