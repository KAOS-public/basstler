"""
The file versions and pull requests the review triage suites read.
"""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any

from basstler.class_property import classproperty
from basstler.git.commit_range import FileVersions
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation

# %% one file in two versions


class FileSample(StrEnum):
    """
    A file in a base and a head version, by the directory holding both.
    """

    BEHAVIOUR_CHANGED = "behaviour-changed"
    CODE_REFORMATTED = "code-reformatted"
    CONDITIONAL_IMPORT_MOVED = "conditional-import-moved"
    DOCSTRING_REFLOWED = "docstring-reflowed"
    DOCSTRING_REWORDED = "docstring-reworded"
    DOCUMENTATION_REFLOWED = "documentation-reflowed"
    DOCUMENTATION_RENAMED = "documentation-renamed"
    EXPORTED_IMPORT_REMOVED = "exported-import-removed"
    GUARDED_IMPORT_REMOVED = "guarded-import-removed"
    IDENTIFIER_RENAMED = "identifier-renamed"
    IMPORT_HIDING_BUILTIN_ADDED = "import-hiding-builtin-added"
    IMPORT_HIDING_DEFINITION_ADDED = "import-hiding-definition-added"
    IMPORT_MOVED_ABOVE_CLASS_DOCSTRING = "import-moved-above-class-docstring"
    IMPORT_MOVED_ABOVE_DOCSTRING = "import-moved-above-docstring"
    IMPORT_MOVED_ABOVE_FUTURE = "import-moved-above-future"
    IMPORT_MOVED_BELOW_CALL = "import-moved-below-call"
    IMPORT_MOVED_BELOW_USE = "import-moved-below-use"
    IMPORT_MOVED_BETWEEN_ASSIGNMENTS = "import-moved-between-assignments"
    IMPORT_MOVED_BETWEEN_LOCAL_NAMES = "import-moved-between-local-names"
    IMPORT_MOVED_INTO_CONDITION = "import-moved-into-condition"
    IMPORT_MOVED_PAST_ASSIGNMENT = "import-moved-past-assignment"
    IMPORT_MOVED_PAST_UNRELATED_CODE = "import-moved-past-unrelated-code"
    IMPORT_OF_ASSIGNED_NAME_MOVED_OUT_OF_CONDITION = (
        "import-of-assigned-name-moved-out-of-condition"
    )
    IMPORT_REPLACING_ASSIGNMENT_REMOVED = "import-replacing-assignment-removed"
    IMPORT_SOURCE_CHANGED = "import-source-changed"
    IMPORTS_REORDERED = "imports-reordered"
    REEXPORT_REMOVED = "reexport-removed"
    REPEATED_IMPORT_ADDED_ABOVE_CALL = "repeated-import-added-above-call"
    REPEATED_IMPORT_ADDED_ABOVE_USE = "repeated-import-added-above-use"
    REPEATED_IMPORT_MOVED_ABOVE_USE = "repeated-import-moved-above-use"
    SAME_NAME_IMPORTS_SWAPPED = "same-name-imports-swapped"
    STAR_AND_NAMED_IMPORT_SWAPPED = "star-and-named-import-swapped"
    STAR_IMPORTS_SWAPPED = "star-imports-swapped"
    STAR_IMPORT_ADDED_AFTER_DEFINITION = "star-import-added-after-definition"
    STAR_IMPORT_ADDED_AFTER_NAMED = "star-import-added-after-named"
    STAR_IMPORT_KEPT = "star-import-kept"
    STAR_IMPORT_MOVED_PAST_DEFINITION = "star-import-moved-past-definition"
    STAR_IMPORT_REPLACED_BY_NAMED = "star-import-replaced-by-named"
    STRING_LITERAL_RENAMED = "string-literal-renamed"
    SUBMODULE_IMPORTS_REORDERED = "submodule-imports-reordered"
    SUBMODULE_IMPORT_ALIASED = "submodule-import-aliased"
    SUPPRESSED_IMPORT_MOVED_OUT = "suppressed-import-moved-out"
    UNREAD_IMPORT_MOVED_OUT_OF_CONDITION = "unread-import-moved-out-of-condition"
    UNREAD_IMPORT_MOVED_OUT_OF_ELSE = "unread-import-moved-out-of-else"
    UNREAD_IMPORT_MOVED_OUT_OF_FINALLY_TRY = "unread-import-moved-out-of-finally-try"
    UNREAD_IMPORT_MOVED_OUT_OF_HANDLER = "unread-import-moved-out-of-handler"
    UNUSED_IMPORT_REMOVED = "unused-import-removed"
    USED_IMPORT_REMOVED = "used-import-removed"

    @property
    def directory(self) -> Path:
        """
        The directory holding both versions.
        """
        return DatasetLocation.REVIEW_TRIAGE / self

    def change(self) -> FileVersions:
        """
        :return: The change from the base to the head version, at a path with their
            first suffix: a Python file ruff would refuse ends in ``.py.txt``.
        """
        base = next(self.directory.glob("base.*"))
        head = next(self.directory.glob("head.*"))
        return FileVersions(
            path=PurePosixPath(f"sample{base.suffixes[0]}"),
            base_text=TextFile(path=base).read(),
            head_text=TextFile(path=head).read(),
        )


# %% pull request descriptions


class DescriptionSample(StrEnum):
    """
    A pull request description, by its file name.
    """

    DECLARING = "description.md"
    WITHOUT_DECLARATION = "description-without-declaration.md"
    REJECTING_RENAME = "description-rejecting-rename.md"

    def read(self) -> str:
        """
        :return: The description.
        """
        return (DatasetLocation.REVIEW_TRIAGE / self).read_text(encoding="utf-8")


# %% the pull request


class SampleTreeSide(StrEnum):
    """
    The directory of a sample pull request holding one of its two trees.
    """

    BASE = "base"
    HEAD = "head"


class SampleTrees(StrEnum):
    """
    The parts of a sample pull request kept in one directory, its two trees among them.
    """

    @classproperty
    def directory_name(cls) -> str:
        """
        The name of the directory holding the parts.
        """
        raise NotImplementedError

    @classproperty
    def base_tree(cls) -> SampleTrees:
        """
        The sample's base tree.
        """
        return cls(SampleTreeSide.BASE)

    @classproperty
    def head_tree(cls) -> SampleTrees:
        """
        The sample's head tree.
        """
        return cls(SampleTreeSide.HEAD)

    @property
    def path(self) -> Path:
        """
        Where the part is.
        """
        return DatasetLocation.REVIEW_TRIAGE / self.directory_name / self

    def files(self) -> dict[Path, str]:
        """
        :return: The content of each file of this tree, by its path in the tree.
        """
        return {
            file.relative_to(self.path): TextFile(path=file).read()
            for file in self.path.rglob("*")
            if file.is_file()
        }


class PullRequestSample(SampleTrees):
    """
    The parts of the sample pull request: its two trees, its REST payload and its
    report.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD
    PAYLOAD = "pull-request.json"
    REPORT = "report.md"

    @classproperty
    def directory_name(cls) -> str:
        return "pull-request"

    def payload(self) -> dict[str, Any]:
        """
        :return: The REST payload, parsed.
        """
        return json.loads(TextFile(path=self.path).read())


# %% an import respelled to another module that still exists


class ModuleNameKeptSample(SampleTrees):
    """
    A pull request respelling an import to another module binding another object of the
    same name, while the module it imported from stays.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "module-name-kept"
