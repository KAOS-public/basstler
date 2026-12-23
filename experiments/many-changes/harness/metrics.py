"""Measure the Python code of a program folder. usage: metrics.py <folder>"""

import ast
import json
import sys
from collections import Counter
from pathlib import Path

WINDOW = 5
"""A run of this many equal statements lines counts as a copy."""


def sources(folder):
    tests, code = [], []
    for path in sorted(folder.rglob("*.py")):
        parts = path.relative_to(folder).parts
        if any(p.startswith(".") for p in parts):
            continue
        is_test = parts[0] in ("tests", "test", "statements") or parts[-1].startswith("test_") or parts[-1] == "conftest.py"
        (tests if is_test else code).append(path)
    return code, tests


def plain_lines(text):
    """The lines of code without comments, docstrings, blank lines and indentation."""
    tree = ast.parse(text)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                and isinstance(body[0].value.value, str):
            body[0] = ast.Pass()
    return [line.strip() for line in ast.unparse(tree).splitlines() if line.strip() and line.strip() != "pass"]


def duplicated(files):
    """The number of lines that stand in a run of WINDOW equal lines occurring at least twice."""
    seen = Counter()
    for lines in files:
        for i in range(len(lines) - WINDOW + 1):
            seen[tuple(lines[i:i + WINDOW])] += 1
    total = 0
    for lines in files:
        marked = set()
        for i in range(len(lines) - WINDOW + 1):
            if seen[tuple(lines[i:i + WINDOW])] > 1:
                marked.update(range(i, i + WINDOW))
        total += len(marked)
    return total


BRANCHES = (ast.If, ast.For, ast.While, ast.IfExp, ast.ExceptHandler, ast.comprehension, ast.Assert, ast.match_case)


def complexities(text):
    found = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            inside = list(ast.walk(node))
            found.append(1 + sum(isinstance(n, BRANCHES) for n in inside)
                         + sum(len(n.values) - 1 for n in inside if isinstance(n, ast.BoolOp)))
    return found


def measure(folder):
    code, tests = sources(folder)
    texts = [p.read_text(encoding="utf-8") for p in code]
    files = [plain_lines(t) for t in texts]
    functions = [c for t in texts for c in complexities(t)]
    lines = sum(map(len, files))
    copies = duplicated(files)
    return {
        "files": len(code), "lines": lines, "test_lines": sum(len(plain_lines(p.read_text(encoding="utf-8"))) for p in tests),
        "duplicated_lines": copies, "duplicated_share": round(copies / lines, 4) if lines else 0,
        "functions": len(functions), "largest_complexity": max(functions, default=0),
        "complex_functions": sum(c > 10 for c in functions),
    }


if __name__ == "__main__":
    print(json.dumps(measure(Path(sys.argv[1]))))
