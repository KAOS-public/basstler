"""
Judging one file's change: mechanical when a judgment finds nothing that alters what the
file does or says, otherwise in need of review.
"""

from __future__ import annotations

import ast
import os
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from enum import Enum, StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from krrood.patterns.interface import Interface
from krrood.patterns.specificity_ranking import SpecificityRule

from basstler.git.base_and_head import BaseAndHead
from basstler.class_property import classproperty
from basstler.code_rules.ruff_rules import PytestPathPattern
from basstler.git.commit_range import FileVersions
from basstler.review_triage.commit_tree import CommitModules, PythonFileName
from basstler.review_triage.docstring_examples import SplitDocstring
from basstler.review_triage.member_renames import MemberRenamer
from basstler.review_triage.moved_definitions import MovedDefinition, MovedDefinitions
from basstler.review_triage.python_source import NameBindings, PythonSource
from basstler.review_triage.reexports import ReexportResolution
from basstler.review_triage.renames import DottedPath, RenameDecisions, RenameMap
from basstler.review_triage.rules import TriageRule
from basstler.review_triage.checked_expressions import HasCheckedExpressions
from basstler.review_triage.definitions import DefinitionIndex
from basstler.locations import FileSuffix

# %% what a mechanical change consists of


@dataclass(frozen=True)
class ChangeKind:
    """
    A kind of mechanical change; an extension declares its own as the members of an
    enumeration mixing this in.
    """

    description: str
    """
    What the report calls the change.
    """

    @classproperty
    def no_change(cls) -> frozenset[ChangeKind]:
        """
        The kinds of change of two versions that are equal: none.
        """
        return frozenset()


ChangeKinds = frozenset[ChangeKind]
"""
The kinds of change one judgment found.
"""


class ChangeKindDetector(Interface):
    """
    Finds kinds of mechanical change in a pull request's files.
    """

    @classproperty
    @abstractmethod
    def kinds(cls) -> ChangeKinds:
        """
        The kinds of mechanical change this finds.
        """


class MechanicalChange(ChangeKind, Enum):
    """
    The kinds of mechanical change the built-in detectors find.
    """

    MOVE = "move"
    """
    The file was moved to another path.
    """

    PLAN_REPLAYED = "recorded plan replayed"
    """
    Replaying the code modification plans the pull request's commits record reproduces
    the change.
    """

    IMPORTS = "imports"
    """
    Imports were added, removed or reordered, and each place that reads a name still has
    the same imports of it above. Whether they run, what an imported module does when it
    is loaded, and who else reads the name is not looked at.
    """

    RENAME = "rename"
    """
    Identifiers the pull request renames throughout were replaced, in code, docstrings
    or comments.
    """

    FORMATTING = "formatting"
    """
    Only the layout of code, docstrings or comments changed.
    """

    EMPTY_PACKAGE = "empty package"
    """
    An empty package initializer was added, making its directory a package.
    """

    DEFINITIONS_MOVED_IN = "definitions moved in"
    """
    Definitions moved unchanged out of another module were added, with the imports
    they need and their section headers.
    """

    DEFINITIONS_MOVED_OUT = "definitions moved out"
    """
    Definitions another module now holds were removed, with their section headers.
    """

    SUBCLASS_SUBSTITUTED = "class replaced by subclass"
    """
    A class was replaced by a subclass the pull request adds, holding only members
    moved down from the class unchanged.
    """

    MODULE_DOCUMENTATION = "module documentation"
    """
    The documentation at the top of a module changed, which the module documentation
    rule counts as mechanical.
    """

    DOCSTRINGS_ADDED_OR_REMOVED = "docstrings added or removed"
    """
    Functions, classes or fields gained or lost docstrings, where a rule counts that as
    mechanical.
    """

    BASE_BRANCH_MERGE = "base branch merge"
    """
    Only merges of the base branch changed the file since the commit the triage starts
    from.
    """


# %% the verdict on one file


@dataclass(frozen=True, kw_only=True)
class ReviewReason(ABC):
    """
    A part of a changed file that could not be shown to be mechanical.
    """

    line: int
    """
    The line of the head version it is on.
    """

    @property
    @abstractmethod
    def explanation(self) -> str:
        """
        What could not be shown, for a reviewer.
        """


class ChangedPart(StrEnum):
    """
    A part of a file no judgment proved to change only mechanically.
    """

    ADDED_FILE = "the file is added"
    """
    The file is new, so there is no base version to compare it with.
    """

    DELETED_FILE = "the file is deleted"
    """
    The file is gone, so there is no head version to compare.
    """

    BINARY_FILE = "the file is binary"
    """
    Git compares the file as binary, which no judgment reads.
    """

    CODE = "the code here differs beyond the changes proven mechanical"
    """
    The code stops matching its base version here.
    """

    DOCSTRING = "the docstring is reworded beyond renames and reflowing"
    """
    A documentation string says something else.
    """

    COMMENT = "a comment is reworded beyond renames and reflowing"
    """
    A comment says something else.
    """

    TEXT = "no judgment proves the change from here on mechanical"
    """
    The first changed line of a file no judgment gave a narrower reason for.
    """


@dataclass(frozen=True, kw_only=True)
class UnprovenChange(ReviewReason):
    """
    A changed part of a file no judgment proved to change only mechanically.
    """

    changed_part: ChangedPart
    """
    Which part it is.
    """

    @property
    def explanation(self) -> str:
        return self.changed_part

    @classmethod
    def from_file(cls, *, change: FileVersions) -> UnprovenChange:
        """
        :param change: A file needing review that no judgment gave a reason for.
        :return: Its first changed line, or the whole file when no judgment reads it.
        """
        if change.is_binary:
            return cls(line=1, changed_part=ChangedPart.BINARY_FILE)
        if change.texts.base is None:
            return cls(line=1, changed_part=ChangedPart.ADDED_FILE)
        if change.texts.head is None:
            return cls(line=1, changed_part=ChangedPart.DELETED_FILE)
        head_lines = change.texts.head.splitlines()
        shared = os.path.commonprefix([change.texts.base.splitlines(), head_lines])
        return cls(
            line=max(1, min(len(shared) + 1, len(head_lines))),
            changed_part=ChangedPart.TEXT,
        )


class ImportMismatch(StrEnum):
    """
    How the two versions of a file import a name differently.
    """

    ONLY_HEAD = "only the head version imports it"
    """
    The code reads the name, or binds it as well, which the import may change.
    """

    ONLY_BASE = "only the base version imports it"
    """
    The code reads the name, or binds it as well, which the import may have decided.
    """

    SOURCE_CHANGED = "the versions import it from different sources"
    """
    Both import the name, not shown to be the same object.
    """

    MOVED = "its import stands elsewhere, where the code may find another binding"
    """
    Both import the name from the same sources, in another order or place.
    """


@dataclass(frozen=True, kw_only=True)
class UnprovenImport(ReviewReason):
    """
    A name the two versions of a file import differently.
    """

    bound_name: str
    """
    The name the import binds.
    """

    mismatch: ImportMismatch
    """
    How the versions import it differently.
    """

    @property
    def explanation(self) -> str:
        return f"`{self.bound_name}` - {self.mismatch}"

    @classmethod
    def from_versions(
        cls,
        *,
        bound_name: str,
        head: PythonSource,
        bindings: BaseAndHead[NameBindings],
    ) -> UnprovenImport:
        """
        :param bound_name: A name the versions import differently.
        :param head: The file's head version.
        :param bindings: The names each of its versions binds.
        :return: How they import it differently, at its import in the head version.
        """
        base_sources = bindings.base.sources_of(bound_name=bound_name)
        head_sources = bindings.head.sources_of(bound_name=bound_name)
        if not base_sources:
            mismatch = ImportMismatch.ONLY_HEAD
        elif not head_sources:
            mismatch = ImportMismatch.ONLY_BASE
        elif base_sources != head_sources:
            mismatch = ImportMismatch.SOURCE_CHANGED
        else:
            mismatch = ImportMismatch.MOVED
        return cls(
            line=head.import_line(bound_name=bound_name),
            bound_name=bound_name,
            mismatch=mismatch,
        )


@dataclass(frozen=True, kw_only=True)
class FileVerdict(ABC):
    """
    The verdict on one changed file.
    """

    change: FileVersions
    """
    The change judged.
    """


@dataclass(frozen=True, kw_only=True)
class MechanicalFile(FileVerdict):
    """
    A file whose change is mechanical as far as its judgment looks.
    """

    kinds: frozenset[ChangeKind] = ChangeKind.no_change
    """
    What the change consists of.
    """


@dataclass(frozen=True, kw_only=True)
class FileNeedingReview(FileVerdict):
    """
    A file whose change could not be shown to be mechanical.
    """

    reasons: tuple[ReviewReason, ...] = field(default=(), compare=False)
    """
    The parts of the change no judgment could show to be mechanical.
    """


# %% judgments


@dataclass(frozen=True, kw_only=True)
class JudgmentContext(HasCheckedExpressions):
    """
    What a judgment may consult about the pull request beyond the file it judges.
    """

    renames: RenameMap = RenameMap()
    """
    The renames the pull request makes throughout.
    """

    definitions: BaseAndHead[DefinitionIndex] = field(
        default_factory=lambda: BaseAndHead(
            base=DefinitionIndex(), head=DefinitionIndex()
        )
    )
    """
    The functions, methods and classes each commit defines.
    """

    moved_definitions: MovedDefinitions = MovedDefinitions()
    """
    The definitions the pull request moves between modules.
    """

    substitutions: RenameMap = RenameMap()
    """
    Classes a file may replace by a subclass the pull request adds, as renames.
    """

    rules: frozenset[TriageRule] = TriageRule.on_by_default
    """
    The rules in force.
    """

    member_renamer: MemberRenamer | None = None
    """
    Renames the occurrences of the module members the pull request renames that are
    proven to refer to them; ``None`` when it renames none.
    """

    optional_prose_renames: RenameMap = RenameMap()
    """
    Renames the prose of the file being judged may make or leave out, each docstring
    and the comments on their own.
    """

    review_reasons: list[ReviewReason] = field(
        default_factory=list, compare=False, hash=False, repr=False
    )
    """
    The reasons for review the judgments of the file being judged found so far.
    """

    modules: BaseAndHead[CommitModules | None] = field(
        default_factory=lambda: BaseAndHead(base=None, head=None)
    )
    """
    Each commit's modules, which say the package its version of a file is in; ``None``
    leaves that to the directories holding the file.
    """

    reexports: ReexportResolution | None = None
    """
    Follows an import to the module defining what it imports; ``None`` when the commits'
    modules are unknown.
    """

    @staticmethod
    def package_of(
        *, modules: CommitModules | None, path: PurePosixPath
    ) -> tuple[str, ...]:
        """
        :param modules: The modules of the commit holding the file, if known.
        :param path: The file's path.
        :return: The package its relative imports start from.
        """
        if modules is None:
            return path.parent.parts
        return modules.package(path=path)

    def sources_of(self, *, change: FileVersions) -> BaseAndHead[PythonSource]:
        """
        :param change: A Python file the pull request changes.
        :return: Each of its versions, its relative imports starting from the package it
            is in; an empty one where the commit has no such file.
        """
        return BaseAndHead(
            base=PythonSource.from_text(
                text=change.texts.base or "",
                package=self.package_of(
                    modules=self.modules.base, path=change.paths.old
                ),
            ),
            head=PythonSource.from_text(
                text=change.texts.head or "",
                package=self.package_of(modules=self.modules.head, path=change.path),
            ),
        )

    def source_left_by(self, *, definition: MovedDefinition) -> PythonSource:
        """
        :param definition: A moved definition.
        :return: The base version of the module it left, the occurrences proven to
            refer to a renamed member renamed when it moved under a new name.
        """
        names = definition.unqualified_names
        if self.member_renamer is None or names.old == names.new:
            return definition.source
        renamed = self.member_renamer.renamed_file(
            path=definition.file_paths.old, text=definition.source_text
        )
        return PythonSource.from_text(
            text=renamed.text, package=definition.source_package
        )

    @cached_property
    def substituted(self) -> JudgmentContext:
        """
        This context with :attr:`substitutions` applied as renames.
        """
        return replace(
            self.add_renames(added=self.substitutions), substitutions=RenameMap()
        )

    def add_snippet_reasons(
        self, *, snippet: JudgmentContext, lines_above: int
    ) -> None:
        """
        Collect the reasons a part of the file being judged needs review for.

        :param snippet: The context the part was judged in, its lines counted from its
            own top.
        :param lines_above: How many lines of the file's head version come before it.
        """
        self.review_reasons.extend(
            replace(reason, line=reason.line + lines_above)
            for reason in snippet.review_reasons
        )

    def allows_docstrings_added_or_removed(self, *, path: PurePosixPath) -> bool:
        """
        :param path: The path of the file being judged.
        :return: Whether a rule in force counts the docstrings it gains or loses as
            mechanical.
        """
        return TriageRule.DOCSTRINGS_ADDED_OR_REMOVED in self.rules or (
            TriageRule.TEST_DOCSTRINGS_ADDED_OR_REMOVED in self.rules
            and PytestPathPattern.matches_any_part(parts=path.parts)
        )

    def add_renames(self, *, added: RenameMap) -> JudgmentContext:
        """
        :param added: Renames outranking :attr:`renames`.
        :return: This context applying them too.
        """
        return replace(
            self,
            renames=RenameMap.from_decisions(
                decisions=[
                    RenameDecisions(accepted=self.renames.renames),
                    RenameDecisions(accepted=added.renames),
                ]
            ),
        )


class FileJudgment(SpecificityRule, ChangeKindDetector, ABC):
    """
    Decides whether the change of the files it applies to is mechanical; of the
    judgments that apply to a file, the most specific decides it.
    """

    @classmethod
    @abstractmethod
    def applies(cls, *, change: FileVersions) -> bool:
        """
        :param change: A file the pull request changes.
        :return: Whether this judgment decides it.
        """

    @abstractmethod
    def changes(
        self, *, change: FileVersions, context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :param change: A file this judgment applies to.
        :param context: What the judgment may consult about the pull request.
        :return: What the change consists of, ``None`` when it needs review.
        """


class ContentComparison(FileJudgment, ABC):
    """
    Compares both text versions of the files whose name has one of its suffixes.
    """

    @classproperty
    @abstractmethod
    def suffixes(cls) -> frozenset[str]:
        """
        The file name suffixes of the files this comparison reads, a :class:`FileSuffix`
        member each for a built-in comparison.
        """

    @abstractmethod
    def text_changes(
        self, *, texts: BaseAndHead[str], context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :param texts: The file's content in each commit.
        :param context: What the judgment may consult about the pull request.
        :return: What the change consists of, ``None`` when it needs review.
        """

    @classmethod
    def applies(cls, *, change: FileVersions) -> bool:
        return (
            change.texts.base is not None
            and change.texts.head is not None
            and change.path.suffix in cls.suffixes
        )

    def changes(
        self, *, change: FileVersions, context: JudgmentContext
    ) -> ChangeKinds | None:
        return self.text_changes(texts=change.texts, context=context)


@dataclass(frozen=True, kw_only=True)
class ProseComparison(ContentComparison):
    """
    Compares prose: documentation files, docstrings and comments.
    """

    @classproperty
    def suffixes(cls) -> frozenset[str]:
        return frozenset(
            {FileSuffix.MARKDOWN, FileSuffix.RESTRUCTURED_TEXT, FileSuffix.TEXT}
        )

    @classproperty
    def kinds(cls) -> ChangeKinds:
        return frozenset({MechanicalChange.RENAME, MechanicalChange.FORMATTING})

    def text_changes(
        self, *, texts: BaseAndHead[str], context: JudgmentContext
    ) -> ChangeKinds | None:
        if texts.base == texts.head:
            return ChangeKind.no_change
        renamed = context.renames.renamed_prose(text=texts.base)
        candidates = tuple(
            dict.fromkeys(
                (renamed, context.optional_prose_renames.renamed_prose(text=renamed))
            )
        )
        if texts.head in candidates:
            return frozenset({MechanicalChange.RENAME})
        if texts.base.split() == texts.head.split():
            return frozenset({MechanicalChange.FORMATTING})
        if texts.head.split() in [candidate.split() for candidate in candidates]:
            return frozenset({MechanicalChange.RENAME, MechanicalChange.FORMATTING})
        return None


@dataclass(frozen=True, kw_only=True)
class ComparedExample:
    """
    A python code example of a docstring in both versions.
    """

    sources: BaseAndHead[PythonSource]
    """
    The code the base version shows and the code the head version shows in its place.
    """

    lines_above: int
    """
    How many lines of the file's head version come before the code.
    """

    def shows_same_imports(self, *, renames: RenameMap) -> bool:
        """
        :param renames: The renames the pull request makes.
        :return: Whether both import the same, renames aside. An example may show an
            import it does not read, so an unread one is no less a part of it.
        """
        base = self.sources.base.name_bindings(renames=renames)
        head = self.sources.head.name_bindings_as_written
        return base.bound_names == head.bound_names and all(
            base.sources_of(bound_name=name) == head.sources_of(bound_name=name)
            for name in base.bound_names
        )


@dataclass(frozen=True, kw_only=True)
class ComparedProse:
    """
    Prose of a Python file in both versions: one docstring, or all of its comments.
    """

    texts: BaseAndHead[str]
    """
    What the base version says and what the head version says in its place.
    """

    reason_when_reworded: UnprovenChange
    """
    The reason for review when the two do not say the same.
    """

    examples: tuple[ComparedExample, ...] = ()
    """
    The python code examples taken out of both texts, to compare as code.
    """

    @classmethod
    def from_docstrings(cls, *, base_text: str, statement: ast.Expr) -> ComparedProse:
        """
        :param base_text: A docstring of the base version.
        :param statement: The statement holding the head version's in its place.
        :return: The two without their code examples when they show as many, else whole.
        """
        texts = BaseAndHead(base=base_text, head=statement.value.value)
        docstrings = texts.apply_to_each(
            function=lambda text: SplitDocstring.from_text(text=text)
        )
        reason = UnprovenChange(
            line=statement.lineno, changed_part=ChangedPart.DOCSTRING
        )
        if len(docstrings.base.examples) != len(docstrings.head.examples):
            return cls(texts=texts, reason_when_reworded=reason)
        return cls(
            texts=docstrings.apply_to_each(function=lambda docstring: docstring.prose),
            reason_when_reworded=reason,
            examples=tuple(
                ComparedExample(
                    sources=BaseAndHead(
                        base=base_example.source, head=head_example.source
                    ),
                    lines_above=statement.lineno - 1 + head_example.lines_above,
                )
                for base_example, head_example in zip(
                    docstrings.base.examples, docstrings.head.examples, strict=True
                )
            ),
        )

    @classmethod
    def in_versions(
        cls, *, sources: BaseAndHead[PythonSource]
    ) -> Iterator[ComparedProse]:
        """
        :param sources: A file's versions, holding as many docstrings as each other.
        :return: Each docstring, then the comments together.
        """
        for base_text, statement in zip(
            sources.base.documentation,
            sources.head.documentation_statements,
            strict=True,
        ):
            yield cls.from_docstrings(base_text=base_text, statement=statement)
        yield cls(
            texts=sources.apply_to_each(function=lambda source: source.comments),
            reason_when_reworded=UnprovenChange(
                line=sources.head.changed_comment_line(earlier=sources.base),
                changed_part=ChangedPart.COMMENT,
            ),
        )


@dataclass(frozen=True, kw_only=True)
class PythonComparison(ContentComparison):
    """
    Compares Python files by their syntax trees, their imports, their docstrings and
    their comments.
    """

    @classproperty
    def suffixes(cls) -> frozenset[str]:
        return frozenset({FileSuffix.PYTHON, FileSuffix.PYTHON_STUB})

    @classproperty
    def kinds(cls) -> ChangeKinds:
        return ProseComparison.kinds | {
            MechanicalChange.IMPORTS,
            MechanicalChange.MODULE_DOCUMENTATION,
            MechanicalChange.DOCSTRINGS_ADDED_OR_REMOVED,
        }

    def text_changes(
        self, *, texts: BaseAndHead[str], context: JudgmentContext
    ) -> ChangeKinds | None:
        return self.source_changes(
            sources=texts.apply_to_each(
                function=lambda text: PythonSource.from_text(text=text)
            ),
            context=context,
        )

    def changes(
        self, *, change: FileVersions, context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :meth:`ContentComparison.changes`, resolving each version's relative imports
        against the package it is in, and leaving out the docstrings only one version
        has where a rule counts them as mechanical.
        """
        sources = context.sources_of(change=change)
        if (
            not all(source.parses for source in sources)
            or not context.allows_docstrings_added_or_removed(path=change.path)
            or sources.base.placed_docstrings.keys()
            == sources.head.placed_docstrings.keys()
        ):
            return self.source_changes(sources=sources, context=context)
        kinds = self.source_changes(
            sources=BaseAndHead(
                base=sources.base.without_docstrings_missing_from(other=sources.head),
                head=sources.head.without_docstrings_missing_from(other=sources.base),
            ),
            context=context,
        )
        if kinds is None:
            return None
        # The lines the docstrings leave empty read as formatting.
        return kinds - {MechanicalChange.FORMATTING} | {
            MechanicalChange.DOCSTRINGS_ADDED_OR_REMOVED
        }

    def source_changes(
        self, *, sources: BaseAndHead[PythonSource], context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :param sources: The file's versions.
        :param context: What the judgment may consult about the pull request.
        :return: What the change consists of, ``None`` when it is not provably
            mechanical, as for a version that is not valid Python.
        """
        if not all(source.parses for source in sources):
            return None
        compared = sources
        if TriageRule.MODULE_DOCUMENTATION in context.rules:
            compared = sources.apply_to_each(
                function=lambda source: source.without_module_documentation
            )
        kinds = self.compared_changes(sources=compared, context=context)
        if kinds is None:
            return None
        kinds |= self.module_documentation_changes(sources=sources, context=context)
        if not kinds and sources.base.text != sources.head.text:
            return frozenset({MechanicalChange.FORMATTING})
        return kinds

    @staticmethod
    def module_documentation_changes(
        *, sources: BaseAndHead[PythonSource], context: JudgmentContext
    ) -> ChangeKinds:
        """
        :param sources: The file's versions.
        :param context: What the judgment may consult about the pull request.
        :return: That the module's documentation changed, nothing when it did not or no
            rule in force counts it as mechanical.
        """
        if (
            TriageRule.MODULE_DOCUMENTATION not in context.rules
            or sources.base.module_documentation == sources.head.module_documentation
        ):
            return frozenset()
        return frozenset({MechanicalChange.MODULE_DOCUMENTATION})

    def compared_changes(
        self, *, sources: BaseAndHead[PythonSource], context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :param sources: The file's versions.
        :param context: What the judgment may consult about the pull request.
        :return: What the change consists of, formatting of the whole file aside,
            ``None`` when it is not provably mechanical.
        """
        kinds: ChangeKinds = frozenset()
        for judge in (self.code_changes, self.import_changes, self.prose_changes):
            found = judge(sources=sources, context=context)
            if found is None:
                return None
            kinds |= found
        return kinds

    def import_changes(
        self, *, sources: BaseAndHead[PythonSource], context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :param sources: The file's versions.
        :param context: What the judgment may consult about the pull request.
        :return: What the change of the imports consists of, ``None`` when a name may no
            longer be bound to the same.
        """
        imports_differ = (
            sources.base.import_statements != sources.head.import_statements
        )
        bindings = BaseAndHead(
            base=sources.base.name_bindings(
                renames=context.renames if imports_differ else RenameMap()
            ),
            head=sources.head.name_bindings_as_written,
        )
        if imports_differ and context.reexports is not None:
            bindings = bindings.apply_to_each(
                function=lambda bound: context.reexports.resolved_bindings(
                    bindings=bound
                )
            )
        bindings = replace(
            bindings,
            head=bindings.head.without_readings_of(
                names=self.identity_decorators_imported(
                    head=sources.head, bindings=bindings, context=context
                )
            ),
        )
        disagreeing_names = bindings.base.disagreeing_names(other=bindings.head)
        if disagreeing_names:
            context.review_reasons.extend(
                UnprovenImport.from_versions(
                    bound_name=bound_name, head=sources.head, bindings=bindings
                )
                for bound_name in disagreeing_names
            )
            return None
        return frozenset({MechanicalChange.IMPORTS} if imports_differ else ())

    def prose_changes(
        self, *, sources: BaseAndHead[PythonSource], context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :param sources: The file's versions.
        :param context: What the judgment may consult about the pull request.
        :return: What the change of the docstrings, their code examples and the comments
            consists of, ``None`` when it is not provably mechanical.
        """
        kinds: ChangeKinds = frozenset()
        for prose in ComparedProse.in_versions(sources=sources):
            prose_kinds = ProseComparison().text_changes(
                texts=prose.texts, context=context
            )
            if prose_kinds is None:
                context.review_reasons.append(prose.reason_when_reworded)
                return None
            kinds |= prose_kinds
            for example in prose.examples:
                example_kinds = self.example_changes(example=example, context=context)
                if example_kinds is None:
                    return None
                kinds |= example_kinds
        return kinds

    def example_changes(
        self, *, example: ComparedExample, context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :param example: A code example of a docstring.
        :param context: What the judgment may consult about the pull request.
        :return: What the change of the example consists of, judged as the file's own
            code is, ``None`` when it is not provably mechanical.
        """
        if example.sources.base.text == example.sources.head.text:
            return ChangeKind.no_change
        example_context = replace(
            context,
            review_reasons=[],
            rules=context.rules - {TriageRule.MODULE_DOCUMENTATION},
        )
        kinds = (
            self.source_changes(sources=example.sources, context=example_context)
            if example.shows_same_imports(renames=context.renames)
            else None
        )
        if kinds is None and not example_context.review_reasons:
            example_context.review_reasons.append(
                UnprovenChange(line=1, changed_part=ChangedPart.CODE)
            )
        context.add_snippet_reasons(
            snippet=example_context, lines_above=example.lines_above
        )
        return kinds

    @staticmethod
    def identity_decorators_imported(
        *,
        head: PythonSource,
        bindings: BaseAndHead[NameBindings],
        context: JudgmentContext,
    ) -> frozenset[str]:
        """
        :param head: The file's head version.
        :param bindings: The names each of its versions binds.
        :param context: What the judgment may consult about the pull request.
        :return: The names it newly imports and reads only as whole decorators, each a
            function of the base commit returning what it decorates.
        """
        return frozenset(
            name
            for name in head.decorator_only_names
            & (bindings.head.bound_names - bindings.base.bound_names)
            if all(
                binding.source is not None
                and context.definitions.base.is_identity(
                    name=DottedPath.parse(text=binding.source).names[-1]
                )
                for binding in bindings.head.bindings
                if binding.bound_name == name
            )
        )

    def code_changes(
        self, *, sources: BaseAndHead[PythonSource], context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :param sources: The file's versions.
        :param context: What the judgment may consult about the pull request.
        :return: What the change of the code, imports and docstrings aside, consists
            of, ``None`` when it is not provably mechanical.
        """
        head_code = sources.head.code(renames=RenameMap())
        if sources.base.code(renames=RenameMap()) == head_code:
            return ChangeKind.no_change
        if sources.base.code(renames=context.renames) == head_code:
            return frozenset({MechanicalChange.RENAME})
        return None


@dataclass(frozen=True, kw_only=True)
class EmptyPackageAddition(FileJudgment):
    """
    Judges an added package initializer holding nothing but whitespace as mechanical.
    """

    @classproperty
    def kinds(cls) -> ChangeKinds:
        return frozenset({MechanicalChange.EMPTY_PACKAGE})

    @classmethod
    def applies(cls, *, change: FileVersions) -> bool:
        return (
            change.texts.base is None
            and change.texts.head is not None
            and change.path.name == PythonFileName.PACKAGE_INITIALIZER
        )

    def changes(
        self, *, change: FileVersions, context: JudgmentContext
    ) -> ChangeKinds | None:
        if change.texts.head.strip():
            return None
        return frozenset({MechanicalChange.EMPTY_PACKAGE})


@dataclass(frozen=True, kw_only=True)
class RenamedTextComparison(FileJudgment):
    """
    Judges a text file of any other type: mechanical only when the renames alone turn
    its base version into its head version, since its whitespace may carry meaning.
    """

    @classproperty
    def kinds(cls) -> ChangeKinds:
        return frozenset({MechanicalChange.RENAME})

    @classmethod
    def applies(cls, *, change: FileVersions) -> bool:
        return change.texts.base is not None and change.texts.head is not None

    def changes(
        self, *, change: FileVersions, context: JudgmentContext
    ) -> ChangeKinds | None:
        if context.renames.renamed_prose(text=change.texts.base) == change.texts.head:
            return frozenset({MechanicalChange.RENAME})
        return None
