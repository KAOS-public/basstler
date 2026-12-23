"""List functions added between a snapshot and a later commit, with the snapshot's functions each calls.

usage: mine_new_functions.py REPO SNAPSHOT LATER OUT.json PREFIX [PREFIX...]
"""

import ast
import collections
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from code_reading import functions, python_sources


def called_names(node):
    """The names a function calls, in source order, attribute calls marked by a dot."""
    calls = [c for c in ast.walk(node) if isinstance(c, ast.Call)]
    calls.sort(key=lambda c: (c.end_lineno, c.end_col_offset))
    names = []
    for call in calls:
        if isinstance(call.func, ast.Name):
            names.append(call.func.id)
        elif isinstance(call.func, ast.Attribute):
            names.append("." + call.func.attr)
    return list(dict.fromkeys(names))


def main():
    repo, snapshot, later, out, *prefixes = sys.argv[1:]
    before = functions(python_sources(repo, snapshot, prefixes))
    after = functions(python_sources(repo, later, prefixes))
    by_name = collections.defaultdict(list)
    for (path, name), (node, _) in before.items():
        by_name[name.split(".")[-1]].append(f"{path}::{name}")
    rows = []
    for (path, name), (node, text) in after.items():
        last = name.split(".")[-1]
        if (path, name) in before or last in by_name:
            continue
        reused = {
            called: by_name[called.lstrip(".")]
            for called in called_names(node)
            if 0 < len(by_name[called.lstrip(".")]) <= 3
        }
        rows.append(
            {
                "function": f"{path}::{name}",
                "lines": node.end_lineno - node.lineno + 1,
                "reused": reused,
                "source": ast.get_source_segment(text, node),
            }
        )
    json.dump(rows, open(out, "w"), indent=1)
    print(
        repo.split("/")[-1], snapshot, "functions before", len(before), "public",
        sum(not n.split(".")[-1].startswith("_") for _, n in before),
        "new", len(rows), "new reusing", sum(bool(r["reused"]) for r in rows),
        "of 5+ lines", sum(bool(r["reused"]) and r["lines"] >= 5 for r in rows),
    )


main()
