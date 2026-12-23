"""
Runs another measuring script with the rule's other form, *A-late*: a name read inside a
function finds every import of the file, wherever it stands.

``python experiments/triage-import-changes/measure_late_reading.py measure_cases.py``,
followed by the arguments of the script it names.
"""

from __future__ import annotations

import ast
import runpy
import sys
from dataclasses import replace
from pathlib import Path

from basstler.review_triage.python_source import (
    NameBindings,
    NameReading,
    PythonSource,
)
from basstler.review_triage.renames import RenameMap

name_bindings_by_order = PythonSource.name_bindings
"""
The method as the commit has it.
"""


def readings_in_functions(source: PythonSource, renames: RenameMap) -> list[bool]:
    """
    :param source: One version of a file.
    :param renames: The renames to apply first.
    :return: For each reading, in the order the triage lists them, whether it is in the
        body of a function.
    """
    tree = source.renamed_tree(renames=renames)
    for statement in ast.walk(tree):
        if source.is_documentation(statement=statement):
            statement.value.value = ""
    inside = {
        inner
        for function in ast.walk(tree)
        if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
        for part in (
            function.body if isinstance(function.body, list) else [function.body]
        )
        for inner in ast.walk(part)
    }
    return [
        node in inside
        for node in source.nodes_in_order(tree=tree)
        for _ in source.names_read_by(node=node)
    ]


def name_bindings_read_late(
    source: PythonSource, *, renames: RenameMap
) -> NameBindings:
    """
    :param source: One version of a file.
    :param renames: The renames to apply first.
    :return: Its names, each reading in a function moved below every binding.
    """
    found = name_bindings_by_order(source, renames=renames)
    readings: list[NameReading] = [
        replace(reading, bindings_above=len(found.bindings)) if is_late else reading
        for reading, is_late in zip(
            found.readings, readings_in_functions(source, renames), strict=True
        )
    ]
    return replace(found, readings=tuple(readings))


if __name__ == "__main__":
    PythonSource.name_bindings = name_bindings_read_late
    sys.argv = sys.argv[1:]
    runpy.run_path(
        (Path(__file__).parent / sys.argv[0]).as_posix(), run_name="__main__"
    )
