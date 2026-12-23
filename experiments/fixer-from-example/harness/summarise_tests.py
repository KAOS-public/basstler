"""
Put what the applied rules did to the repository and its tests in one file.

``python summarise_tests.py <directory of apply records> <directory of test results> <output.json>``
"""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

from basstler.text_file import TextFile


def broken_tests(*, junit_path: Path) -> list[str]:
    """
    :param junit_path: A pytest result file.
    :return: The tests in it that failed or could not run.
    """
    return sorted(
        f"{case.get('classname')}.{case.get('name')}"
        for case in ElementTree.parse(junit_path).iter("testcase")
        if case.find("failure") is not None or case.find("error") is not None
    )


def summary(*, tree: str, records: Path, results: Path) -> dict[str, object]:
    """
    :param tree: The name of a tree a rule or a hand-written fixer was applied to.
    :param records: The directory of the apply records.
    :param results: The directory of the test results.
    :return: What the rule's own check said and the tests only its changes break.
    """
    record_path = records / f"{tree}.json"
    record = (
        json.loads(TextFile(path=record_path).read()) if record_path.exists() else {}
    )
    packages: dict[str, object] = {}
    for junit_path in sorted((results / tree).glob("*.xml")):
        if junit_path.stem.endswith("-without"):
            continue
        without_path = junit_path.with_name(f"{junit_path.stem}-without.xml")
        broken = broken_tests(junit_path=junit_path)
        before = broken_tests(junit_path=without_path) if without_path.exists() else []
        packages[junit_path.stem] = {
            "run": len(list(ElementTree.parse(junit_path).iter("testcase"))),
            "broken_by_the_rule": sorted(set(broken) - set(before)),
            "broken_without_it_too": len(set(broken) & set(before)),
        }
    return {
        "changed_files": len(record["changed_files"]) if record else None,
        "refused_places": record.get("refused_places"),
        "own_check": [
            problem.partition(" lines=")[0] for problem in record.get("problems", [])
        ],
        "tests": packages,
    }


if __name__ == "__main__":
    records_directory, results_directory, output = (Path(a) for a in sys.argv[1:])
    trees = sorted(
        {path.stem for path in records_directory.glob("[AB]_*.json")}
        | {path.name for path in results_directory.iterdir() if path.is_dir()}
    )
    TextFile(path=output).write(
        text=json.dumps(
            {
                tree: summary(
                    tree=tree, records=records_directory, results=results_directory
                )
                for tree in trees
            },
            indent=1,
        )
        + "\n"
    )
