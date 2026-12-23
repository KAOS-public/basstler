"""The limits that CLAUDE.md sets for the code."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = sorted(ROOT.rglob("*.py"))
BRANCHES = (
    ast.If,
    ast.For,
    ast.While,
    ast.IfExp,
    ast.ExceptHandler,
    ast.Assert,
    ast.match_case,
)


def branches(node):
    if isinstance(node, ast.BoolOp):
        return len(node.values) - 1
    if isinstance(node, ast.comprehension):
        return 1 + len(node.ifs)
    return int(isinstance(node, BRANCHES))


def test_no_function_is_too_complex():
    for path in FILES:
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                complexity = 1 + sum(map(branches, ast.walk(node)))
                assert complexity <= 10, f"{path}: {node.name}"


def test_no_five_lines_stand_twice():
    seen = {}
    for path in FILES:
        lines = [line.strip() for line in path.read_text().splitlines()]
        lines = [line for line in lines if line]
        for index in range(len(lines) - 4):
            run = tuple(lines[index : index + 5])
            assert run not in seen, f"{path} repeats {seen[run]}: {run}"
            seen[run] = path
