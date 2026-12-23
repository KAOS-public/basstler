"""
The part of a change a judge is shown.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

FILE_HEADER = "diff --git "
"""
Starts the part of a change that is about one file.
"""

# %% one file's part of a change


@dataclass(frozen=True, kw_only=True)
class FileChange:
    """
    The part of a change that is about one file.
    """

    text: str
    """
    The part, as git writes it.
    """

    @property
    def path(self) -> PurePosixPath:
        """
        The changed file.
        """
        header = self.text.splitlines()[0].removeprefix(FILE_HEADER)
        return PurePosixPath(header.split(" b/")[0].removeprefix("a/"))

    @property
    def is_shown(self) -> bool:
        """
        Whether a judge sees it: it is no test, and no scratch script left at the top of
        the project.
        """
        is_test = (
            bool({"test", "tests", "testing"} & set(self.path.parts[:-1]))
            or self.path.name.startswith("test_")
            or self.path.name.endswith("_test.py")
            or self.path.name == "conftest.py"
        )
        is_scratch_script = (
            len(self.path.parts) == 1
            and self.path.suffix == ".py"
            and "\nnew file mode" in self.text
        )
        return not is_test and not is_scratch_script

    @staticmethod
    def shown_text(*, change: str) -> str:
        """
        :param change: A whole change.
        :return: The change without the files a judge does not see.
        """
        parts = [
            FileChange(text=FILE_HEADER + part)
            for part in f"\n{change}".split(f"\n{FILE_HEADER}")[1:]
        ]
        return "".join(f"{part.text.rstrip('\n')}\n" for part in parts if part.is_shown)
