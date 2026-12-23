"""
Prints which import edits planted in seven real projects the review triage calls
mechanical: ``python experiments/triage-import-changes/measure_planted.py <edits>
<projects>``.

``REPORT.md`` says how to get both.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path, PurePosixPath

from basstler.git.commit_range import FileVersions
from basstler.review_triage.comparison import FileTriager, MechanicalFile
from basstler.review_triage.renames import RenameMap
from basstler.text_file import TextFile

GROUPS = {
    "ReorderedImports": "harm one file shows",
    "SideEffectImports": "harm only other files show",
    "RemovedSideEffectImport": "harm only other files show",
    "SwappedImports": "harmless",
    "AddedImport": "harmless",
}
"""
What each kind of planted import edit is.
"""

SOURCE_DIRECTORIES = ("", "src/")
"""
Where a project's code may start; the edits leave it out.
"""


def committed(project: Path, path: str) -> str | None:
    """
    :param project: A clone.
    :param path: A file as an edit names it.
    :return: Its text in the clone's commit, ``None`` when the edit creates it.
    """
    for directory in SOURCE_DIRECTORIES:
        shown = subprocess.run(
            ["git", "show", f"HEAD:{directory}{path}"],
            cwd=project,
            capture_output=True,
            encoding="utf-8",
        )
        if shown.returncode == 0:
            return shown.stdout
    return None


def is_mechanical(edit: dict[str, str], projects: Path) -> bool:
    """
    :param edit: A planted edit.
    :param projects: The directory of the clones.
    :return: Whether the triage calls every file it changes mechanical.
    """
    paths = [
        line.removeprefix("--- a/")
        for line in f"{edit['preparation']}\n{edit['diff']}".splitlines()
        if line.startswith("--- a/")
    ]
    versions = []
    with tempfile.TemporaryDirectory() as directory:
        for path in paths:
            file = Path(directory) / path
            file.parent.mkdir(parents=True, exist_ok=True)
            text = committed(projects / edit["project"], path)
            if text is not None:
                TextFile(path=file).write(text=text)
        for diff in (edit["preparation"], edit["diff"]):
            if diff:
                subprocess.run(
                    ["git", "apply", "-"],
                    cwd=directory,
                    input=diff,
                    encoding="utf-8",
                    check=True,
                )
            versions.append(
                {path: TextFile(path=Path(directory) / path).read() for path in paths}
            )
    base, head = versions
    triager = FileTriager(renames=RenameMap())
    changes = [
        FileVersions(
            path=PurePosixPath(path), base_text=base[path], head_text=head[path]
        )
        for path in base
        if base[path] != head[path]
    ]
    return bool(changes) and all(
        isinstance(triager.triage(change=change), MechanicalFile) for change in changes
    )


def main(edits: str, projects: str) -> None:
    """
    :param edits: The JSON file of the planted edits.
    :param projects: The directory of the clones.
    """
    found: dict[str, dict[str, bool]] = defaultdict(dict)
    for edit in json.loads(TextFile(path=Path(edits)).read()):
        if edit["planter"] in GROUPS:
            found[edit["planter"]][edit["identifier"]] = is_mechanical(
                edit, Path(projects)
            )
    for planter, verdicts in found.items():
        mechanical = [name for name, verdict in verdicts.items() if verdict]
        print(
            f"{planter} ({GROUPS[planter]}): {len(mechanical)} of {len(verdicts)} "
            f"mechanical: {' '.join(mechanical)}"
        )


if __name__ == "__main__":
    main(*sys.argv[1:])
