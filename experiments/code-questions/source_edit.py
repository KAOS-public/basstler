"""
The changes the questions suppose, each made to the source text of a throwaway copy.
"""

from __future__ import annotations

import ast
import difflib
import subprocess
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
"""
The syntax tree of a function.
"""

NEGATED_COMPARISONS: Mapping[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
    ast.Lt: ast.GtE,
    ast.GtE: ast.Lt,
    ast.Gt: ast.LtE,
    ast.LtE: ast.Gt,
}
"""
The comparison that holds exactly where each does not.
"""


@dataclass(frozen=True)
class SourceEdit:
    """
    One span of a file replaced by another text.
    """

    file: PurePosixPath
    """
    The file, from the repository's root.
    """

    start: int
    """
    The offset of the first byte replaced.
    """

    end: int
    """
    The offset after the last byte replaced.
    """

    replacement: str
    """
    The text written instead.
    """

    def result(self, source: bytes) -> bytes:
        """
        The file's text after the edit.
        """
        return source[: self.start] + self.replacement.encode() + source[self.end :]

    def compiles(self, source: bytes) -> bool:
        """
        Whether the edited file is still a different and valid Python file.
        """
        edited = self.result(source)
        if edited == source:
            return False
        return is_valid(edited)

    def apply(self, root: Path) -> None:
        """
        Make the edit in a copy.
        """
        path = root / self.file
        path.write_bytes(self.result(path.read_bytes()))

    def difference(self, root: Path) -> str:
        """
        The edit as the changed lines of a diff, without surrounding lines.
        """
        source = (root / self.file).read_bytes()
        lines = difflib.unified_diff(
            source.decode().splitlines(),
            self.result(source).decode().splitlines(),
            fromfile=str(self.file),
            tofile=str(self.file),
            n=0,
            lineterm="",
        )
        return "\n".join(lines)


def is_valid(source: bytes) -> bool:
    """
    Whether a text is valid Python, asked of a parser that reports instead of raising.
    """
    parse = "import ast, sys; ast.parse(sys.stdin.buffer.read())"
    return (
        subprocess.run(
            [sys.executable, "-c", parse],
            input=source,
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )


@dataclass(frozen=True)
class EditedFunction:
    """
    A function of the catalogue, found in the source it is written in.
    """

    file: PurePosixPath
    """
    The file holding it, from the repository's root.
    """

    source: bytes
    """
    The text of that file.
    """

    node: FunctionNode
    """
    Its syntax tree.
    """

    @classmethod
    def from_definition(
        cls, root: Path, definition: Mapping[str, Any]
    ) -> EditedFunction:
        """
        Find the function a record of the catalogue describes.
        """
        file = PurePosixPath(definition["file"])
        source = (root / file).read_bytes()
        lines = definition["lines"]
        node = next(
            node
            for node in ast.walk(ast.parse(source))
            if isinstance(node, FunctionNode)
            and node.name == definition["name"]
            and lines["first"] <= node.lineno <= lines["last"]
        )
        return cls(file=file, source=source, node=node)

    def offset(self, line: int, column: int) -> int:
        """
        The offset in the file of a syntax tree's line and column.
        """
        lines = self.source.splitlines(keepends=True)
        return sum(map(len, lines[: line - 1])) + column

    def replaced(self, node: ast.expr | ast.stmt, replacement: str) -> SourceEdit:
        """
        The edit that writes another text in place of a part of the function.
        """
        return SourceEdit(
            file=self.file,
            start=self.offset(node.lineno, node.col_offset),
            end=self.offset(node.end_lineno or node.lineno, node.end_col_offset or 0),
            replacement=replacement,
        )

    def renamed(self) -> SourceEdit:
        """
        The edit that renames the definition and none of its uses.
        """
        keyword = (
            "async def " if isinstance(self.node, ast.AsyncFunctionDef) else "def "
        )
        start = self.offset(self.node.lineno, self.node.col_offset) + len(keyword)
        return SourceEdit(
            file=self.file,
            start=start,
            end=start + len(self.node.name.encode()),
            replacement=f"{self.node.name}_renamed",
        )

    def raising(self) -> SourceEdit:
        """
        The edit that makes the function raise before it does anything.
        """
        body = self.node.body
        first = body[1] if ast.get_docstring(self.node) and len(body) > 1 else body[0]
        start = self.offset(first.lineno, first.col_offset)
        indentation = " " * first.col_offset
        return SourceEdit(
            file=self.file,
            start=start,
            end=start,
            replacement=f'raise RuntimeError("replaced body")\n{indentation}',
        )

    def without_default(self, parameter: ast.arg, default: ast.expr) -> SourceEdit:
        """
        The edit that makes a parameter required.
        """
        return SourceEdit(
            file=self.file,
            start=self.offset(
                parameter.end_lineno or parameter.lineno, parameter.end_col_offset or 0
            ),
            end=self.offset(default.end_lineno or 0, default.end_col_offset or 0),
            replacement="",
        )

    def required_parameters(self) -> Iterator[SourceEdit]:
        """
        Every edit that makes one parameter with a default required.
        """
        arguments = self.node.args
        positional = [*arguments.posonlyargs, *arguments.args]
        defaulted = positional[len(positional) - len(arguments.defaults) :]
        for parameter, default in zip(defaulted, arguments.defaults, strict=True):
            yield self.without_default(parameter, default)
        for parameter, default in zip(
            arguments.kwonlyargs, arguments.kw_defaults, strict=True
        ):
            if default is not None:
                yield self.without_default(parameter, default)

    def small_changes(self) -> Iterator[SourceEdit]:
        """
        Every edit of the body a mutation test would make: one comparison or condition
        negated, one operator swapped, one number raised, one result dropped or one call
        left out.
        """
        for statement in self.node.body:
            for node in ast.walk(statement):
                replacement = self.changed_text(node)
                if replacement is not None and isinstance(node, ast.expr | ast.stmt):
                    yield self.replaced(node, replacement)

    def changed_text(self, node: ast.AST) -> str | None:
        """
        What a mutation test writes in place of a part, ``None`` when it leaves it alone.
        """
        match node:
            case ast.Compare(ops=[operator]):
                negated = NEGATED_COMPARISONS[type(operator)]()
                return ast.unparse(
                    ast.Compare(
                        left=node.left, ops=[negated], comparators=node.comparators
                    )
                )
            case ast.BoolOp():
                swapped = ast.Or() if isinstance(node.op, ast.And) else ast.And()
                return f"({ast.unparse(ast.BoolOp(op=swapped, values=node.values))})"
            case ast.Constant(value=int() as number) if type(number) is int:
                return str(number + 1)
            case ast.Return(value=ast.expr() as value) if not (
                isinstance(value, ast.Constant) and value.value is None
            ):
                return "return None"
            case ast.Expr(value=ast.Call()):
                return "pass"
            case _:
                return None
