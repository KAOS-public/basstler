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
from basstler.review_triage.definitions import DefinitionIndex, SourceDefinitions
from basstler.text_file import TextFile

from basstler.locations import PathEnumeration

from basstler_testing.constants.paths import DatasetLocation

# %% one file in two versions


class FileSample(StrEnum):
    """
    A file in a base and a head version, by the directory holding both.
    """

    BEHAVIOUR_CHANGED = "behaviour-changed"
    CODE_REFORMATTED = "code-reformatted"
    DOCSTRING_REFLOWED = "docstring-reflowed"
    DOCSTRING_REWORDED = "docstring-reworded"
    DOCUMENTATION_IMPORT_MOVED = "documentation-import-moved"
    DOCUMENTATION_REFLOWED = "documentation-reflowed"
    DOCUMENTATION_RENAMED = "documentation-renamed"
    IDENTIFIER_RENAMED = "identifier-renamed"
    IMPORT_SOURCE_CHANGED = "import-source-changed"
    IMPORTS_REORDERED = "imports-reordered"
    MODULE_DOCUMENTATION_AND_CODE_CHANGED = "module-documentation-and-code-changed"
    MODULE_DOCUMENTATION_REWORDED = "module-documentation-reworded"
    RELATIVE_IMPORT_MOVED = "relative-import-moved"
    STRING_LITERAL_RENAMED = "string-literal-renamed"
    TEMPLATE_RENAMED = "template-renamed"

    @property
    def directory(self) -> Path:
        """
        The directory holding both versions.
        """
        return DatasetLocation.REVIEW_TRIAGE / self

    def change(self) -> FileVersions:
        """
        :return: The change from the base to the head version, at a path with their
            suffix.
        """
        base = next(self.directory.glob("base.*"))
        head = next(self.directory.glob("head.*"))
        return FileVersions(
            path=PurePosixPath(f"sample{base.suffix}"),
            base_text=TextFile(path=base).read(),
            head_text=TextFile(path=head).read(),
        )

    def base_definitions(self) -> DefinitionIndex:
        """
        :return: What the base version defines, as the base commit's definitions.
        """
        base = next(self.directory.glob("base.*"))
        return DefinitionIndex(
            search=SourceDefinitions(texts=(TextFile(path=base).read(),))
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
        return TextFile(path=DatasetLocation.REVIEW_TRIAGE / self).read()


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

    def payload(self) -> Any:
        """
        :return: The part's JSON, parsed.
        """
        return json.loads(TextFile(path=self.path).read())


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


# %% the module move


class ModuleMoveSample(SampleTrees):
    """
    A pull request moving a module into a subpackage and importing it from there.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "module-move"


# %% the definition move


class DefinitionMoveSample(SampleTrees):
    """
    A pull request moving classes out of a module that stays, into one that exists and
    one it adds, and importing them from there.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move"


class DefinitionMoveSameModulePathSample(SampleTrees):
    """
    A pull request moving a module's function into a module of the same dotted path that
    it adds in a package kept under ``packages/``.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-same-module-path"


class DocumentedConstantMoveSample(SampleTrees):
    """
    A pull request moving a constant and the docstring below it into a module it adds.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "documented-constant-move"


class DefinitionMoveFromMovedModuleSample(SampleTrees):
    """
    A pull request moving a module and, out of it, one class into a module it adds.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-from-moved-module"


class DefinitionMoveConstantDiffersSample(SampleTrees):
    """
    A pull request moving a function, unchanged, into a module that gives the constant
    it reads another value.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-constant-differs"


class DefinitionMoveImportDiffersSample(SampleTrees):
    """
    A pull request moving a function, unchanged, into a module that imports another
    class under the name it uses.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-import-differs"


class DefinitionMoveNameMissingSample(SampleTrees):
    """
    A pull request moving a function, unchanged, into a module that does not define the
    constant it reads.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-name-missing"


class DefinitionMoveRelativeImportInsideSample(SampleTrees):
    """
    A pull request moving a function, unchanged, into another package that has its own
    module of the name the function imports relatively.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-relative-import-inside"


class SubclassSubstitutionSample(SampleTrees):
    """
    A pull request moving a property of a class down into a new subclass, one caller
    switching to the subclass and another keeping the class.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "subclass-substitution"


class SubclassSubstitutionTypeCheckSample(SampleTrees):
    """
    A pull request moving a property of a class down into a new subclass, a caller that
    checks whether a value is of the class now checking for the subclass.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "subclass-substitution-type-check"


# %% the base branch merged after a review


class BaseBranchMergeSample(SampleTrees):
    """
    A pull request reviewed once, then merging an update of its base branch and changing
    one file again.
    """

    BASE_TREE = SampleTreeSide.BASE
    """
    The files of the base branch the pull request started from.
    """

    REVIEWED_TREE = "reviewed"
    """
    The files the pull request had changed when it was reviewed.
    """

    BASE_BRANCH_UPDATE = "base-branch-update"
    """
    The files the base branch changed after the review.
    """

    HEAD_TREE = SampleTreeSide.HEAD
    """
    The files the pull request changed after merging the update.
    """

    REVIEWS = "reviews.json"
    """
    The pull request's reviews as REST lists them, each ``commit_id`` naming a
    :class:`ReviewedHistory` commit by its field.
    """

    AUTHENTICATED_USER = "authenticated-user.json"
    """
    The account the credential belongs to, as REST describes it.
    """

    @classproperty
    def directory_name(cls) -> str:
        return "base-branch-merge"


class ReviewTriageDataset(PathEnumeration):
    """
    The files and directories of the review triage dataset that are no sample's trees.
    """

    SECTIONED_BOARD = DatasetLocation.REVIEW_TRIAGE / "definition-move-sectioned"
    """
    Versions of the definition-move sample's board module that hold section headers.
    """

    TEMPLATE_REINDENTED = (
        DatasetLocation.REVIEW_TRIAGE / "template-renamed" / "reindented.py.jinja"
    )
    """
    The renamed template's head version, its renamed line also indented.
    """

    RULE_SETTINGS = DatasetLocation.REVIEW_TRIAGE / "rules"
    """
    The checkouts, each holding a ``pyproject.toml``, the rule settings are read from.
    """
