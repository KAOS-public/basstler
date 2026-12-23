"""The limits that CLAUDE.md sets on the code."""
import ast

from conftest import ROOT

SOURCES = [ROOT / "main.py", *sorted((ROOT / "tracker").rglob("*.py")),
           *sorted((ROOT / "tests").glob("*.py"))]
BRANCHES = (ast.If, ast.IfExp, ast.For, ast.While, ast.ExceptHandler,
            ast.comprehension, ast.match_case)
RUN = 5


def complexity(function):
    nodes = list(ast.walk(function))
    total = 1 + sum(isinstance(node, BRANCHES) for node in nodes)
    total += sum(len(node.values) - 1 for node in nodes
                 if isinstance(node, ast.BoolOp))
    return total + sum(len(node.ifs) for node in nodes
                       if isinstance(node, ast.comprehension))


def test_no_function_is_too_complex():
    for path in SOURCES:
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                assert complexity(node) <= 10, f"{path}: {node.name}"


def test_no_run_of_equal_lines():
    seen = {}
    for path in SOURCES:
        lines = [line.strip() for line in path.read_text().splitlines()]
        for start in range(len(lines) - RUN + 1):
            run = tuple(lines[start:start + RUN])
            place = f"{path}:{start + 1}"
            assert run not in seen, f"{place} repeats {seen.get(run)}"
            seen[run] = place
