"""
Prints which of the written import cases the review triage calls mechanical.

Run from the repository's root with the Python whose ``basstler`` is to be measured:
``python experiments/triage-import-changes/measure_cases.py``.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path, PurePosixPath

from basstler.git.commit_range import FileVersions
from basstler.review_triage.comparison import FileTriager, MechanicalFile
from basstler.review_triage.renames import RenameMap
from basstler.text_file import TextFile

CASES = Path(__file__).parent / "cases"
"""
The directory of the written cases.
"""


class ImportCase:
    """
    One written change: a few small files before and after it.
    """

    def __init__(self, text: str) -> None:
        """
        :param text: The case as written: its name, then ``=== <side> <path>`` sections.
        """
        self.name, _, body = text.partition("\n")
        self.name = self.name.strip()
        self.sides: dict[str, dict[str, str]] = defaultdict(dict)
        self.probe = ""
        for section in f"\n{body}".split("\n=== ")[1:]:
            title, _, content = section.partition("\n")
            side, _, path = title.partition(" ")
            if side == "probe":
                self.probe = content
            else:
                self.sides[side][path] = content.rstrip("\n") + "\n"

    def is_mechanical(self) -> bool:
        """
        :return: Whether the triage calls every changed file mechanical.
        """
        base, head = self.sides["base"], self.sides["head"]
        triager = FileTriager(renames=RenameMap())
        return all(
            isinstance(
                triager.triage(
                    change=FileVersions(
                        path=PurePosixPath(path),
                        base_text=base[path],
                        head_text=head[path],
                    )
                ),
                MechanicalFile,
            )
            for path in base
            if base[path] != head[path]
        )

    def printed(self, side: str) -> str:
        """
        :param side: ``base`` or ``head``.
        :return: What the probe prints on that side's files.
        """
        with tempfile.TemporaryDirectory() as directory:
            for path, content in self.sides[side].items():
                file = Path(directory) / path
                file.parent.mkdir(exist_ok=True)
                TextFile(path=file).write(text=content)
            done = subprocess.run(
                [sys.executable, "-B", "-c", self.probe],
                cwd=directory,
                capture_output=True,
                encoding="utf-8",
            )
            return done.stdout or done.stderr.strip().splitlines()[-1]


def main() -> None:
    """
    Print, for each file of cases, those still called mechanical and those that are not.
    """
    for path in sorted(CASES.glob("*.txt")):
        text = TextFile(path=path).read()
        cases = [ImportCase(part) for part in text.split("##### ")[1:]]
        mechanical = [case.name for case in cases if case.is_mechanical()]
        reviewed = [case.name for case in cases if case.name not in mechanical]
        print(f"{path.stem}: {len(mechanical)} of {len(cases)} mechanical")
        is_harmless = path.stem == "harmless"
        for name in reviewed if is_harmless else mechanical:
            print(f"    {'sent to review' if is_harmless else 'mechanical'}: {name}")
        probed = [case for case in cases if case.probe]
        changed = [c for c in probed if c.printed("base") != c.printed("head")]
        if probed:
            print(
                f"    probes that print something else: {len(changed)} of {len(probed)}"
            )


if __name__ == "__main__":
    main()
