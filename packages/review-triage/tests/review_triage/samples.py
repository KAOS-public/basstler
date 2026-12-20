"""
The pull requests, descriptions and trees the review triage suites read.
"""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path
from typing import Any

from basstler.class_property import classproperty

from basstler_testing.constants.paths import DatasetLocation
from basstler.text_file import TextFile

# %% signature definitions

SIGNATURE_DEFINITIONS = DatasetLocation.REVIEW_TRIAGE / "signatures" / "definitions.py"
"""
The file whose definitions the signature suite reads.
"""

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
        return TextFile(DatasetLocation.REVIEW_TRIAGE / self).read()


# %% scopes


class ScopeSample(StrEnum):
    """
    A module whose scopes bind names in a particular way, by its file name.
    """

    GLOBAL_IN_NESTED_FUNCTION = "global-in-nested-function.py"
    INVALID_ESCAPE_SEQUENCE = "invalid-escape-sequence.py"

    def read(self) -> str:
        """
        :return: The module's text.
        """
        return TextFile(DatasetLocation.REVIEW_TRIAGE / "scopes" / self).read()


# %% the pull request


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
            file.relative_to(self.path): TextFile(file).read()
            for file in self.path.rglob("*")
            if file.is_file()
        }

    def payload(self) -> Any:
        """
        :return: The part's JSON, parsed.
        """
        return json.loads(TextFile(self.path).read())


class PullRequestSample(SampleTrees):
    """
    The parts of the sample pull request: its two trees, its REST payload and its
    report.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"
    PAYLOAD = "pull-request.json"
    REPORT = "report.md"

    @classproperty
    def directory_name(cls) -> str:
        return "pull-request"


# %% the module move


class ModuleMoveSample(SampleTrees):
    """
    A pull request moving a module into a subpackage and importing it from there.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        return "module-move"


# %% the package root move


class PackageRootMoveSample(SampleTrees):
    """
    A pull request moving a package, ``__init__.py`` files and all, under a directory
    that is not a package, leaving its modules' dotted paths as they were.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        return "package-root-move"


# %% empty package initializers moved apart


class AmbiguousPackageInitializersSample(SampleTrees):
    """
    A pull request splitting one ``tests`` package into two, whose many identical, empty
    ``__init__.py`` files git pairs with each other in no meaningful order.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        return "ambiguous-package-initializers"


# %% the definition move


class DefinitionMoveSample(SampleTrees):
    """
    A pull request moving classes out of a module that stays, into one that exists and
    one it adds, and importing them from there.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move"


class DefinitionMovePackageRootSample(SampleTrees):
    """
    A pull request moving a class into a new module of a package moved out of ``src/``,
    a directory that is not a package, and importing it from there relatively.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-package-root"


class DefinitionMoveSameModulePathSample(SampleTrees):
    """
    A pull request moving a module's function into a module of the same dotted path that
    it adds in a package kept under ``packages/``.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-same-module-path"


class SubclassSubstitutionSourceLayoutSample(SampleTrees):
    """
    A pull request switching a caller to a new subclass in a package kept under
    ``src/``, importing both classes relatively.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        return "subclass-substitution-source-layout"


class DocumentedConstantMoveSample(SampleTrees):
    """
    A pull request moving a constant and the docstring below it into a module it adds.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        return "documented-constant-move"


class DefinitionMoveEditedSample(SampleTrees):
    """
    A pull request moving two classes into another module, which rewords its module
    docstring, gains a section header and rewords one moved class's docstring.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"
    MECHANICAL_TREE = "mechanical"
    """
    The tree making only the mechanical changes: the classes moved, unchanged, and the
    module documentation reworded.
    """

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-edited"


class RenameMixedSample(SampleTrees):
    """
    A pull request renaming two methods across two modules, rewrapping the line the
    longer name makes too long, and changing a default value.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"
    MECHANICAL_TREE = "mechanical"
    """
    The tree making only the renames and the rewrap.
    """

    @classproperty
    def directory_name(cls) -> str:
        return "rename-mixed"


class RenameSampledSample(SampleTrees):
    """
    A pull request only renaming two methods across two modules, both defined in one.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        return "rename-sampled"


class DefinitionMoveFromMovedModuleSample(SampleTrees):
    """
    A pull request moving a module and, out of it, one class into a module it adds.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-from-moved-module"


class SubclassSubstitutionSample(SampleTrees):
    """
    A pull request moving a property of a class down into a new subclass, one caller
    switching to the subclass and another keeping the class.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        return "subclass-substitution"


class BindingRenameSample(SampleTrees):
    """
    A pull request renaming a module's class, and every spelling of its old name with
    it: the class's own uses, an unrelated class of the same name, an external one and
    a string literal.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        """
        The directory holding the binding-rename sample.
        """
        return "binding-rename"


class AttributeRenameSample(SampleTrees):
    """
    A pull request renaming methods and attributes of classes, with the same names on
    unrelated objects, an override left behind and a standard library override changed
    alike.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        """
        The directory holding the attribute-rename sample.
        """
        return "attribute-rename"


# %% the base branch merged after a review


class BaseBranchMergeSample(SampleTrees):
    """
    A pull request reviewed once, then merging an update of its base branch and changing
    one file again.
    """

    BASE_TREE = "base"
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

    HEAD_TREE = "head"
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


# %% the workspace packages plan


class WorkspacePackagesSample(SampleTrees):
    """
    A pull request splitting one package into a directory per distribution, as the
    workspace packages plan does.
    """

    BASE_TREE = "base"
    HEAD_TREE = "head"

    @classproperty
    def directory_name(cls) -> str:
        return "workspace-packages"


# %% rule settings

RULE_SETTINGS = DatasetLocation.REVIEW_TRIAGE / "rules"
"""
The checkouts, each holding a ``pyproject.toml``, the rule settings are read from.
"""
