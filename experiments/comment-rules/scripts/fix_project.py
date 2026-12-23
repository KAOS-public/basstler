"""
Fixes everything one rule's checker reports in a project, to see whether the project's
tests still pass.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules.fixes import SourceFixer
from basstler.text_file import TextFile

from measurement import ExperimentFile, Finding, Record, measured_checkers

# %% what is written


class FixedFile(Record):
    """
    A file of a project that was fixed.
    """

    project_name: str
    """
    The project's name.
    """

    rule: str
    """
    The rule whose fix was applied.
    """

    path: str
    """
    The file.
    """

    fixed_places: int
    """
    How many places the checker reported in it before that the fix does not leave.
    """


# %% the command


def main() -> None:
    """
    Fix a project's clone in place.
    """
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("clone", type=Path, help="a clone named as the project")
    parser.add_argument("--rule", default="nested-main-branch")
    arguments = parser.parse_args()
    clone = arguments.clone.resolve()
    checker, _ = measured_checkers()[arguments.rule]
    fixer = SourceFixer(checkers=(checker,))
    found = [
        finding.path
        for finding in Finding.read_all(path=ExperimentFile.FINDINGS)
        if (finding.project_name, finding.rule) == (clone.name, arguments.rule)
    ]
    output = ExperimentFile.DATA / "fixed-files.jsonl"
    records = [
        record
        for record in FixedFile.read_all(path=output)
        if (record.project_name, record.rule) != (clone.name, arguments.rule)
    ]
    for path in dict.fromkeys(found):
        source_file = EditablePythonSourceFile(path=clone / path)
        places = fixer.places(module=source_file.parse(), path=source_file.path)
        fixed = fixer.fix_module(source_file=source_file).result
        TextFile(path=source_file.path).write(text=fixed.code)
        records.append(
            FixedFile(
                project_name=clone.name,
                rule=arguments.rule,
                path=path,
                fixed_places=len(places),
            )
        )
    Record.write_all(records=records, path=output)


if __name__ == "__main__":
    main()
