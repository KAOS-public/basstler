"""
The file versions and pull requests the review triage suites read.
"""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any

from basstler.git.base_and_head import BaseAndHead
from basstler.class_property import classproperty
from basstler.git.commit_range import FileVersions
from basstler.old_and_new import OldAndNew
from basstler.review_triage.definitions import DefinitionIndex, SourceDefinitions
from basstler.text_file import TextFile

from basstler.locations import FileSuffix, PathEnumeration

from basstler_testing.constants.paths import DatasetLocation

# %% one file in two versions


class FileSample(StrEnum):
    """
    A file in a base and a head version, by the directory holding both.
    """

    BASH_AND_UTF_8_FIXES = "bash-and-utf-8-fixes"
    BASH_POSIX_PATH_AND_UTF_8_FIXES = "bash-posix-path-and-utf-8-fixes"
    BEHAVIOUR_CHANGED = "behaviour-changed"
    CODE_REFORMATTED = "code-reformatted"
    CONDITIONAL_IMPORT_MOVED = "conditional-import-moved"
    COMMENT_REWORDED = "comment-reworded"
    CONFLICT_MARKERS = "conflict-markers"
    DOCSTRING_ADDED_AND_CODE_CHANGED = "docstring-added-and-code-changed"
    DOCSTRING_ADDED_OVER_CODE = "docstring-added-over-code"
    DOCSTRING_EXAMPLE_CHANGED = "docstring-example-changed"
    DOCSTRING_EXAMPLE_IMPORT_CHANGED = "docstring-example-import-changed"
    DOCSTRING_EXAMPLE_KEYWORD_ARGUMENTS = "docstring-example-keyword-arguments"
    DOCSTRING_REFLOWED = "docstring-reflowed"
    DOCSTRING_REWORDED = "docstring-reworded"
    DOCSTRINGS_ADDED_AND_REMOVED = "docstrings-added-and-removed"
    DOCUMENTATION_IMPORT_MOVED = "documentation-import-moved"
    DOCUMENTED_RECEIVER_BINDS_DIFFERENTLY = "documented-receiver-binds-differently"
    DOCUMENTATION_REFLOWED = "documentation-reflowed"
    DOCUMENTATION_RENAMED = "documentation-renamed"
    EXPORTED_IMPORT_REMOVED = "exported-import-removed"
    FILE_URI_AND_UTF_8_FIXES = "file-uri-and-utf-8-fixes"
    GUARDED_IMPORT_REMOVED = "guarded-import-removed"
    IDENTIFIER_RENAMED = "identifier-renamed"
    IDENTITY_DECORATOR_ADDED = "identity-decorator-added"
    IDENTITY_DECORATOR_IMPORTED = "identity-decorator-imported"
    IMPORT_ADDED_FROM_OTHER_MODULE = "import-added-from-other-module"
    IMPORT_ADDED_UNDER_STAR_IMPORT = "import-added-under-star-import"
    IMPORT_ADDED_UNUSED = "import-added-unused"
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
    IMPORTED_DECORATOR_NOT_IDENTITY = "imported-decorator-not-identity"
    IMPORTED_DECORATOR_ALSO_READ = "imported-decorator-also-read"
    IMPORTS_REORDERED = "imports-reordered"
    KEYWORD_ARGUMENTS_ADDED = "keyword-arguments-added"
    KEYWORD_ARGUMENTS_ADDED_THROUGH_IMPORT_ALIAS = (
        "keyword-arguments-added-through-import-alias"
    )
    KEYWORD_ARGUMENTS_FORWARDED_BY_RAISES = "keyword-arguments-forwarded-by-raises"
    KEYWORD_ARGUMENTS_FORWARDED_BY_RAISES_SWAPPED = (
        "keyword-arguments-forwarded-by-raises-swapped"
    )
    KEYWORD_ARGUMENTS_REORDERED = "keyword-arguments-reordered"
    KEYWORD_ARGUMENTS_SWAPPED = "keyword-arguments-swapped"
    KEYWORD_ARGUMENTS_TO_FORWARDING_DECORATED = (
        "keyword-arguments-to-forwarding-decorated"
    )
    KEYWORD_ARGUMENTS_TO_FORWARDING_DECORATED_INSPECTING = (
        "keyword-arguments-to-forwarding-decorated-inspecting"
    )
    KEYWORD_ARGUMENTS_TO_FORWARDING_DECORATED_REBINDING = (
        "keyword-arguments-to-forwarding-decorated-rebinding"
    )
    KEYWORD_ARGUMENTS_TO_FORWARDING_DECORATED_RENAMING = (
        "keyword-arguments-to-forwarding-decorated-renaming"
    )
    KEYWORD_ARGUMENTS_TO_IDENTITY_DECORATED = "keyword-arguments-to-identity-decorated"
    KEYWORD_ARGUMENTS_TO_WRAPPING_DECORATED = "keyword-arguments-to-wrapping-decorated"
    KEYWORD_ARGUMENTS_UNKNOWN_CALLEE = "keyword-arguments-unknown-callee"
    KEYWORD_ARGUMENTS_UNPROVEN_CALLEE = "keyword-arguments-unproven-callee"
    KEYWORD_ONLY_PARAMETERS = "keyword-only-parameters"
    MODULE_DOCUMENTATION_AND_CODE_CHANGED = "module-documentation-and-code-changed"
    MODULE_DOCUMENTATION_REWORDED = "module-documentation-reworded"
    POSIX_PATH_AND_UTF_8_FIXES = "posix-path-and-utf-8-fixes"
    PROPERTY_READ_AS_ABSTRACT_INTERFACE_METHOD = (
        "property-read-as-abstract-interface-method"
    )
    PROPERTY_READ_AS_ABSTRACT_METHOD_OF_A_SHARED_CLASS_NAME = (
        "property-read-as-abstract-method-of-a-shared-class-name"
    )
    PROPERTY_READ_AS_METHOD_CALL = "property-read-as-method-call"
    PROPERTY_READ_AS_METHOD_CALL_UNPROVEN = "property-read-as-method-call-unproven"
    PROPERTY_READ_AS_UNENFORCED_ABSTRACT_METHOD = (
        "property-read-as-unenforced-abstract-method"
    )
    PROPERTY_READ_AS_UNIMPLEMENTED_ABSTRACT_METHOD = (
        "property-read-as-unimplemented-abstract-method"
    )
    RECEIVER_BINDS_DIFFERENTLY = "receiver-binds-differently"
    RECEIVER_OVERRIDES_INCOMPATIBLE = "receiver-overrides-incompatible"
    RECEIVER_PARAMETER_REASSIGNED = "receiver-parameter-reassigned"
    RECEIVER_PARAMETER_REBOUND_IN_LOOP = "receiver-parameter-rebound-in-loop"
    RECEIVER_REBOUND_OUT_OF_ORDER = "receiver-rebound-out-of-order"
    RECEIVER_TYPE_AMBIGUOUS = "receiver-type-ambiguous"
    RECEIVER_TYPE_FOLLOWED = "receiver-type-followed"
    RECEIVER_TYPE_INFERRED = "receiver-type-inferred"
    RECEIVER_TYPE_REASSIGNED = "receiver-type-reassigned"
    RECEIVER_TYPE_UNKNOWN = "receiver-type-unknown"
    REEXPORT_REMOVED = "reexport-removed"
    RELATIVE_IMPORT_MOVED = "relative-import-moved"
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
    STATEMENT_APPENDED = "statement-appended"
    STRING_LITERAL_RENAMED = "string-literal-renamed"
    SUBMODULE_IMPORTS_REORDERED = "submodule-imports-reordered"
    SUBMODULE_IMPORT_ALIASED = "submodule-import-aliased"
    SUPPRESSED_IMPORT_MOVED_OUT = "suppressed-import-moved-out"
    TEMPLATE_RENAMED = "template-renamed"
    UNREAD_IMPORT_MOVED_OUT_OF_CONDITION = "unread-import-moved-out-of-condition"
    UNREAD_IMPORT_MOVED_OUT_OF_ELSE = "unread-import-moved-out-of-else"
    UNREAD_IMPORT_MOVED_OUT_OF_FINALLY_TRY = "unread-import-moved-out-of-finally-try"
    UNREAD_IMPORT_MOVED_OUT_OF_HANDLER = "unread-import-moved-out-of-handler"
    UNUSED_IMPORT_REMOVED = "unused-import-removed"
    USED_IMPORT_REMOVED = "used-import-removed"
    UTF_8_AND_TREE_REMOVAL_FIXES = "utf-8-and-tree-removal-fixes"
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
        :return: The change from the base to the head version, at a path with their
            suffix, ``.txt`` aside: a Python file ruff would refuse ends in ``.py.txt``.
        """
        base = next(self.directory.glob("base.*"))
        head = next(self.directory.glob("head.*"))
        return FileVersions(
            paths=OldAndNew.from_unchanged(
                side=PurePosixPath(
                    f"sample{PurePosixPath(base.name.removesuffix(FileSuffix.TEXT)).suffix}"
                )
            ),
            texts=BaseAndHead(
                base=TextFile(path=base).read(), head=TextFile(path=head).read()
            ),
        )

    def head_line(self, code: str) -> int:
        """
        :param code: A line of the head version, without its indentation.
        :return: The number of the first line of the head version reading so.
        """
        lines = [line.strip() for line in self.change().texts.head.splitlines()]
        return lines.index(code) + 1

    def base_definitions(self) -> DefinitionIndex:
        """
        :return: What the base version and the sample's ``other_*.py`` files define, as
            the base commit's definitions.
        """
        return self.commit_definitions(version="base.*", others="other_*.py")

    def head_definitions(self) -> DefinitionIndex:
        """
        :return: What the head version and the sample's ``head_other_*.py`` files
            define, as the head commit's definitions.
        """
        return self.commit_definitions(version="head.*", others="head_other_*.py")

    def commit_definitions(self, *, version: str, others: str) -> DefinitionIndex:
        """
        :param version: The pattern of the file of one version of the sample.
        :param others: The pattern of the further files of that version's commit.
        :return: What those files define.
        """
        files = [
            next(self.directory.glob(version)),
            *sorted(self.directory.glob(others)),
        ]
        return DefinitionIndex(
            search=SourceDefinitions(
                texts=tuple(TextFile(path=file).read() for file in files)
            )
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
        return TextFile(path=DatasetLocation.REVIEW_TRIAGE / "scopes" / self).read()


# %% the pull request


class SampleTreeSide(StrEnum):
    """
    The directory of a sample pull request holding one of its two trees, or the tree
    making only its mechanical changes.
    """

    BASE = "base"
    HEAD = "head"
    MECHANICAL = "mechanical"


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
        :return: The content of each file of this tree, by its path in the tree; a
            Python file ruff would refuse ends in ``.py.txt``, read without ``.txt``.
        """
        return {
            self.path_in_tree(file=file): TextFile(path=file).read()
            for file in self.path.rglob("*")
            if file.is_file()
        }

    def path_in_tree(self, *, file: Path) -> Path:
        """
        :param file: A file of this tree.
        :return: Its path in the tree, ``.txt`` left out after ``.py``.
        """
        path = file.relative_to(self.path)
        if path.name.endswith(FileSuffix.PYTHON + FileSuffix.TEXT):
            return path.with_name(path.name.removesuffix(FileSuffix.TEXT))
        return path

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


# %% an import respelled to the module a re-export reads from


class ReexportedImportSample(SampleTrees):
    """
    A pull request respelling the imports of three callers from a module re-exporting a
    class to the module defining a class of that name, the same class for only one.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "reexported-import"


# %% the package root move


class PackageRootMoveSample(SampleTrees):
    """
    A pull request moving a package, ``__init__.py`` files and all, under a directory
    that is not a package, leaving its modules' dotted paths as they were.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "package-root-move"


# %% empty package initializers moved apart


class AmbiguousPackageInitializersSample(SampleTrees):
    """
    A pull request splitting one ``tests`` package into two, whose many identical, empty
    ``__init__.py`` files git pairs with each other in no meaningful order.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "ambiguous-package-initializers"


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


class DefinitionMoveAgainstRenameSample(SampleTrees):
    """
    A pull request renaming a class in its module and adding a different class of the
    old name to another module.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-against-rename"


class DefinitionMoveAndRenameSample(SampleTrees):
    """
    A pull request moving a class to another module under a new name, and importing it
    from there by that name.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD
    EDITED_LABELS = "variants/edited_labels.py"

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-and-rename"


class AttributeInheritedInHeadSample(SampleTrees):
    """
    A pull request dropping a method from a class that now inherits it, while the class
    adds a method of another name.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "attribute-inherited-in-head"


class DefinitionMovePackageRootSample(SampleTrees):
    """
    A pull request moving a class into a new module of a package moved out of ``src/``,
    a directory that is not a package, and importing it from there relatively.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-package-root"


class DefinitionMoveNamespacePackageSample(SampleTrees):
    """
    A pull request moving a class between two projects of the ``src`` layout that share
    a namespace package, which has no initializer, and importing it from its new module.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-namespace-package"


class ViewedStateSample(SampleTrees):
    """
    A pull request of two commits whose files the viewer viewed, never viewed, or viewed
    at its first commit before the second changed them.
    """

    BASE_TREE = SampleTreeSide.BASE
    CHECKPOINT_TREE = "checkpoint"
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "viewed-state"


class AttributeMoveSample(SampleTrees):
    """
    A pull request moving an enumeration member into a class of a module it adds, and
    reading the member from there; its variants each replace or add one file.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD
    ADDED_METHOD = "variants/added_method.py"
    FUNCTION_RESULT_READER = "variants/function_result_reader.py"
    LOCATIONS_WITH_METHOD_BASE = "variants/locations_with_method_base.py"
    LOCATIONS_WITH_METHOD_HEAD = "variants/locations_with_method_head.py"
    LOCATIONS_WITH_ROOT_BASE = "variants/locations_with_root_base.py"
    LOCATIONS_WITH_ROOT_HEAD = "variants/locations_with_root_head.py"
    MOVED_FILE_NAME_READER_BASE = "variants/moved_file_name_reader_base.py"
    MOVED_FILE_NAME_READER_HEAD = "variants/moved_file_name_reader_head.py"
    MOVED_WITH_OTHER_DIRECTORY = "variants/moved_with_other_directory.py"
    MOVED_WITH_OTHER_ROOT = "variants/moved_with_other_root.py"
    MOVED_WITHOUT_DIRECTORY = "variants/moved_without_directory.py"
    OTHER_BASE = "variants/other_base.py"
    OTHER_LOSER_BASE = "variants/other_loser_base.py"
    OTHER_LOSER_HEAD = "variants/other_loser_head.py"
    OTHER_VALUE = "variants/other_value.py"
    RE_EXPORTING_USER = "variants/re_exporting_user.py"
    UNMOVED_FILE_NAME_READER = "variants/unmoved_file_name_reader.py"

    @classproperty
    def directory_name(cls) -> str:
        return "attribute-move"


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


class SubclassSubstitutionSourceLayoutSample(SampleTrees):
    """
    A pull request switching a caller to a new subclass in a package kept under
    ``src/``, importing both classes relatively.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "subclass-substitution-source-layout"


class DocumentedConstantMoveSample(SampleTrees):
    """
    A pull request moving a constant and the docstring below it into a module it adds.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "documented-constant-move"


class DefinitionMoveEditedSample(SampleTrees):
    """
    A pull request moving two classes into another module, which rewords its module
    docstring, gains a section header and rewords one moved class's docstring.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD
    MECHANICAL_TREE = SampleTreeSide.MECHANICAL
    """
    The tree making only the mechanical changes: the classes moved, unchanged, and the
    module documentation reworded.
    """
    BOARD_SIZE_CHANGED = "variants/board_size_changed.py"
    """
    The module the classes leave, with a changed function as well.
    """

    @classproperty
    def directory_name(cls) -> str:
        """
        The directory holding the edited-move sample.
        """
        return "definition-move-edited"


class RenameMixedSample(SampleTrees):
    """
    A pull request renaming two methods across two modules, rewrapping the line the
    longer name makes too long, and changing a default value.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD
    MECHANICAL_TREE = SampleTreeSide.MECHANICAL
    """
    The tree making only the renames and the rewrap.
    """

    @classproperty
    def directory_name(cls) -> str:
        """
        The directory holding the mixed-rename sample.
        """
        return "rename-mixed"


class RenameSampledSample(SampleTrees):
    """
    A pull request only renaming two methods across two modules, both defined in one.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        """
        The directory holding the sampled-rename sample.
        """
        return "rename-sampled"


class DefinitionMoveFromMovedModuleSample(SampleTrees):
    """
    A pull request moving a module and, out of it, one class into a module it adds.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        return "definition-move-from-moved-module"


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


class BindingRenameSample(SampleTrees):
    """
    A pull request renaming a module's class, and every spelling of its old name with
    it: the class's own uses, an unrelated class of the same name, an external one and
    a string literal.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        """
        The directory holding the binding-rename sample.
        """
        return "binding-rename"


class PropertyBindingRenameSample(SampleTrees):
    """
    A pull request renaming module classes and turning their properties into methods:
    one reproducing its property under the renames, one whose body names an unrelated
    class of the renamed class's old name.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        """
        The directory holding the property-binding-rename sample.
        """
        return "property-read-renamed-by-binding"


class PropertyOfTakenNameSample(SampleTrees):
    """
    A pull request giving a class the name another module's class already has, both
    turning a property into a method, which for the other class returns something else.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        """
        The directory holding the taken-name sample.
        """
        return "property-read-of-a-name-taken-by-a-rename"


class AttributeRenameSample(SampleTrees):
    """
    A pull request renaming methods and attributes of classes, with the same names on
    unrelated objects, an override left behind and a standard library override changed
    alike.
    """

    BASE_TREE = SampleTreeSide.BASE
    HEAD_TREE = SampleTreeSide.HEAD

    @classproperty
    def directory_name(cls) -> str:
        """
        The directory holding the attribute-rename sample.
        """
        return "attribute-rename"


# %% the dataset's other files


class ReviewTriageDataset(PathEnumeration):
    """
    The files and directories of the review triage dataset that are no sample's trees.
    """

    SECTIONED_BOARD = DatasetLocation.REVIEW_TRIAGE / "definition-move-sectioned"
    """
    Versions of the definition-move sample's board module that hold section headers.
    """

    CALLS = DatasetLocation.REVIEW_TRIAGE / "callees" / "calls.py"
    """
    A module making a call of every kind of callee.
    """

    TEMPLATE_REINDENTED = (
        DatasetLocation.REVIEW_TRIAGE / "template-renamed" / "reindented.py.jinja"
    )
    """
    The renamed template's head version, its renamed line also indented.
    """

    REVIEW_REQUESTED_PULL_REQUESTS = (
        DatasetLocation.REVIEW_TRIAGE
        / "reviewed-pull-requests"
        / "review-requested.json"
    )
    """
    The issue search's page of open pull requests asking the credential's account for a
    review: numbers 12 and 7.
    """

    REVIEWED_PULL_REQUESTS = (
        DatasetLocation.REVIEW_TRIAGE / "reviewed-pull-requests" / "reviewed.json"
    )
    """
    The issue search's page of open pull requests the credential's account reviewed:
    numbers 7 and 3.
    """

    RULE_SETTINGS = DatasetLocation.REVIEW_TRIAGE / "rules"
    """
    The checkouts, each holding a ``pyproject.toml``, the rule settings are read from.
    """

    SIGNATURE_DEFINITIONS = (
        DatasetLocation.REVIEW_TRIAGE / "signatures" / "definitions.py"
    )
    """
    The file whose definitions the signature suite reads.
    """


class MarkdownSample(PathEnumeration):
    """
    The versions of a Markdown document with python code blocks, and the definitions
    their code blocks call.
    """

    BASE = DatasetLocation.REVIEW_TRIAGE / "markdown-code-blocks" / "base.md"
    """
    The base version.
    """

    HEAD = DatasetLocation.REVIEW_TRIAGE / "markdown-code-blocks" / "head.md"
    """
    A head version passing the code blocks' arguments by keyword.
    """

    HEAD_SWAPPED = (
        DatasetLocation.REVIEW_TRIAGE / "markdown-code-blocks" / "head-swapped.md"
    )
    """
    A head version naming other parameters than the ones the call bound its arguments
    to.
    """

    HEAD_PROSE_CHANGED = (
        DatasetLocation.REVIEW_TRIAGE / "markdown-code-blocks" / "head-prose-changed.md"
    )
    """
    A head version rewording the prose.
    """

    HEAD_UNPARSABLE = (
        DatasetLocation.REVIEW_TRIAGE / "markdown-code-blocks" / "head-unparsable.md"
    )
    """
    A head version whose code block does not parse.
    """

    HEAD_BLOCK_ADDED = (
        DatasetLocation.REVIEW_TRIAGE / "markdown-code-blocks" / "head-block-added.md"
    )
    """
    A head version adding a code block.
    """

    DEFINITIONS = (
        DatasetLocation.REVIEW_TRIAGE / "markdown-code-blocks" / "definitions.py"
    )
    """
    The definitions the code blocks call.
    """


# %% the workspace packages plan


class WorkspacePackagesSample(SampleTrees):
    """
    A pull request splitting one package into a directory per distribution, as the
    workspace packages plan does.
    """

    BASE_TREE = "base"
    """
    The single package.
    """

    HEAD_TREE = "head"
    """
    The package split.
    """

    @classproperty
    def directory_name(cls) -> str:
        return "workspace-packages"


# %% the receivers a type checker finds the class of


class ReceiverTypeSample(SampleTrees):
    """
    Pull requests passing an argument by keyword to a method of what a factory returns.
    """

    UNANNOTATED_BASE = "base"
    """
    The base of the pull request whose factory does not say what it returns.
    """

    UNANNOTATED_HEAD = "head"
    """
    The head of :attr:`UNANNOTATED_BASE`.
    """

    ANNOTATED_BASE = "answered-base"
    """
    The base of the pull request whose factory is annotated.
    """

    ANNOTATED_HEAD = "answered-head"
    """
    The head of :attr:`ANNOTATED_BASE`.
    """

    STANDARD_CLASS_BASE = "standard-class-base"
    """
    The base of the pull request whose factory returns a class of the standard library
    the repository defines a namesake of.
    """

    STANDARD_CLASS_HEAD = "standard-class-head"
    """
    The head of :attr:`STANDARD_CLASS_BASE`.
    """

    AMBIGUOUS_MODULE_BASE = "ambiguous-module-base"
    """
    The base of the pull request whose factory is in one of two modules of one name.
    """

    AMBIGUOUS_MODULE_HEAD = "ambiguous-module-head"
    """
    The head of :attr:`AMBIGUOUS_MODULE_BASE`.
    """

    @classproperty
    def directory_name(cls) -> str:
        return "receiver-type-checked"
