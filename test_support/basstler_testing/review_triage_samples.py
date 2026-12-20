"""
The file versions the review triage suites and the experiments read, each a file in a
base and a head version.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path, PurePosixPath

from basstler.git.commit_range import FileVersions
from basstler.review_triage.definitions import DefinitionIndex, SourceDefinitions
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation

# %% one file in two versions


class FileSample(StrEnum):
    """
    A file in a base and a head version, by the directory holding both.
    """

    BEHAVIOUR_CHANGED = "behaviour-changed"
    CODE_REFORMATTED = "code-reformatted"
    CONFLICT_MARKERS = "conflict-markers"
    DOCSTRING_REFLOWED = "docstring-reflowed"
    DOCSTRING_REWORDED = "docstring-reworded"
    DOCUMENTATION_IMPORT_MOVED = "documentation-import-moved"
    DOCUMENTATION_REFLOWED = "documentation-reflowed"
    DOCUMENTATION_RENAMED = "documentation-renamed"
    IDENTIFIER_RENAMED = "identifier-renamed"
    IDENTITY_DECORATOR_ADDED = "identity-decorator-added"
    IMPORT_ADDED_FROM_OTHER_MODULE = "import-added-from-other-module"
    IMPORT_ADDED_UNDER_STAR_IMPORT = "import-added-under-star-import"
    IMPORT_ADDED_UNUSED = "import-added-unused"
    IMPORT_REMOVED_UNUSED = "import-removed-unused"
    IMPORT_SOURCE_CHANGED = "import-source-changed"
    IMPORTS_REORDERED = "imports-reordered"
    KEYWORD_ARGUMENTS_ADDED = "keyword-arguments-added"
    KEYWORD_ARGUMENTS_ADDED_THROUGH_IMPORT_ALIAS = (
        "keyword-arguments-added-through-import-alias"
    )
    KEYWORD_ARGUMENTS_REORDERED = "keyword-arguments-reordered"
    KEYWORD_ARGUMENTS_SWAPPED = "keyword-arguments-swapped"
    KEYWORD_ARGUMENTS_UNKNOWN_CALLEE = "keyword-arguments-unknown-callee"
    KEYWORD_ONLY_PARAMETERS = "keyword-only-parameters"
    MODULE_DOCUMENTATION_AND_CODE_CHANGED = "module-documentation-and-code-changed"
    MODULE_DOCUMENTATION_REWORDED = "module-documentation-reworded"
    RECEIVER_BINDS_DIFFERENTLY = "receiver-binds-differently"
    RECEIVER_OVERRIDES_INCOMPATIBLE = "receiver-overrides-incompatible"
    RECEIVER_REBOUND_OUT_OF_ORDER = "receiver-rebound-out-of-order"
    RECEIVER_TYPE_AMBIGUOUS = "receiver-type-ambiguous"
    RECEIVER_TYPE_FOLLOWED = "receiver-type-followed"
    RECEIVER_TYPE_INFERRED = "receiver-type-inferred"
    RECEIVER_TYPE_REASSIGNED = "receiver-type-reassigned"
    RECEIVER_TYPE_UNKNOWN = "receiver-type-unknown"
    RELATIVE_IMPORT_MOVED = "relative-import-moved"
    STRING_LITERAL_RENAMED = "string-literal-renamed"
    TEMPLATE_RENAMED = "template-renamed"
    UTF_8_AND_TREE_REMOVAL_FIXES = "utf-8-and-tree-removal-fixes"
    BASH_AND_UTF_8_FIXES = "bash-and-utf-8-fixes"
    POSIX_PATH_AND_UTF_8_FIXES = "posix-path-and-utf-8-fixes"
    BASH_POSIX_PATH_AND_UTF_8_FIXES = "bash-posix-path-and-utf-8-fixes"
    FILE_URI_AND_UTF_8_FIXES = "file-uri-and-utf-8-fixes"
    UTF_8_FIX_AND_CODE_CHANGED = "utf-8-fix-and-code-changed"
    UTF_8_FIX_PARTIAL = "utf-8-fix-partial"
    UTF_8_FIX_REFORMATTED = "utf-8-fix-reformatted"

    @property
    def directory(self) -> Path:
        """
        The directory holding both versions.
        """
        return DatasetLocation.REVIEW_TRIAGE / self

    def change(self) -> FileVersions:
        """
        :return: The change from the base to the head version, at a path with the head
            version's suffix.
        """
        base = next(self.directory.glob("base.*"))
        head = next(self.directory.glob("head.*"))
        return FileVersions(
            PurePosixPath(f"sample{head.suffix}"),
            base_text=TextFile(base).read(),
            head_text=TextFile(head).read(),
        )

    def base_definitions(self) -> DefinitionIndex:
        """
        :return: What the base version and the sample's ``other_*.py`` files define, as
            the base commit's definitions.
        """
        files = [
            next(self.directory.glob("base.*")),
            *sorted(self.directory.glob("other_*.py")),
        ]
        return DefinitionIndex(
            SourceDefinitions(tuple(TextFile(file).read() for file in files))
        )
