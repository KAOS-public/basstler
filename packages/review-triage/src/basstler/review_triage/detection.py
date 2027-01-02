"""
Finding the renames a pull request makes throughout from its diff alone.
"""

from __future__ import annotations

import ast
import difflib
import tokenize
from collections import Counter
from collections.abc import Iterator
from functools import cached_property
from dataclasses import dataclass, field

from basstler.git.base_and_head import BaseAndHead
from basstler.class_property import classproperty
from basstler.git.commit_range import FileVersions
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.old_and_new import OldAndNew
from basstler.review_triage.commit_tree import CommitModules
from basstler.review_triage.comparison import PythonComparison
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.member_resolver import (
    HasCommitResolvers,
    MemberResolver,
    PossibleSubclass,
)
from basstler.review_triage.referents import ClassStatement
from basstler.review_triage.rename_sources import RenameSource
from basstler.review_triage.renames import (
    AttributeRename,
    ClassAttribute,
    MemberRename,
    ModuleMember,
    Rename,
    RenameCandidates,
    RenameDecisions,
)

# %% detection


@dataclass(frozen=True, kw_only=True)
class RenameDetection(RenameSource):
    """
    Detects a rename as an identifier the diff consistently replaces by another, where
    the old identifier is gone from the head commit and the new one absent from the base
    commit.
    """

    @classproperty
    def label(cls) -> str:
        return "diff"

    def decisions(self, *, changes: PullRequestChanges) -> RenameDecisions:
        consistent = self.candidates(changes=changes).consistent()
        kept_in_head = changes.commits.trees.head.mentioned_words(
            words=frozenset(consistent)
        )
        already_in_base = changes.commits.trees.base.mentioned_words(
            words=frozenset(consistent.values())
        )
        return RenameDecisions(
            accepted=tuple(
                Rename(identifiers=OldAndNew(old=old, new=new), found_by=self)
                for old, new in sorted(consistent.items())
                if old not in kept_in_head and new not in already_in_base
            )
        )

    @classmethod
    def candidates(cls, *, changes: PullRequestChanges) -> RenameCandidates:
        """
        :param changes: A pull request and the files it changes.
        :return: Every substitution of an identifier its diff makes.
        """
        candidates = RenameCandidates()
        for change in changes.files:
            if PythonComparison.applies(change=change):
                cls.collect(
                    sources=change.texts.apply_to_each(
                        function=lambda text: PythonSource.from_text(text=text)
                    ),
                    candidates=candidates,
                )
        return candidates

    @staticmethod
    def collect(
        *, sources: BaseAndHead[PythonSource], candidates: RenameCandidates
    ) -> None:
        """
        Add each identifier the head version puts in place of another to *candidates*,
        none when either version is not valid Python.

        :param sources: The file's versions.
        :param candidates: The substitutions found so far.
        """
        if not all(source.parses for source in sources):
            return
        lines = difflib.SequenceMatcher(
            a=sources.base.text.splitlines(),
            b=sources.head.text.splitlines(),
            autojunk=False,
        )
        for tag, base_start, base_end, head_start, head_end in lines.get_opcodes():
            if tag == "replace":
                RenameDetection.collect_tokens(
                    tokens=BaseAndHead(
                        base=sources.base.tokens_on_lines(
                            first=base_start + 1, end=base_end + 1
                        ),
                        head=sources.head.tokens_on_lines(
                            first=head_start + 1, end=head_end + 1
                        ),
                    ),
                    candidates=candidates,
                )

    @staticmethod
    def collect_tokens(
        *,
        tokens: BaseAndHead[tuple[tokenize.TokenInfo, ...]],
        candidates: RenameCandidates,
    ) -> None:
        """
        Add each identifier of a replaced block of lines that the head version puts in
        place of another to *candidates*.

        :param tokens: The block's significant tokens in the base version, and those of
            the lines replacing it in the head version.
        :param candidates: The substitutions found so far.
        """
        matcher = difflib.SequenceMatcher(
            a=[token.string for token in tokens.base],
            b=[token.string for token in tokens.head],
            autojunk=False,
        )
        for tag, base_start, base_end, head_start, head_end in matcher.get_opcodes():
            if tag != "replace" or base_end - base_start != head_end - head_start:
                continue
            for base_token, head_token in zip(
                tokens.base[base_start:base_end],
                tokens.head[head_start:head_end],
                strict=True,
            ):
                if PythonSource.is_identifier(
                    token=base_token
                ) and PythonSource.is_identifier(token=head_token):
                    candidates.add(
                        identifiers=OldAndNew(
                            old=base_token.string, new=head_token.string
                        )
                    )


# %% renamed module and class members


@dataclass(frozen=True, kw_only=True)
class ChangedModule:
    """
    A Python file a pull request changes, as a module of both commits.
    """

    change: FileVersions
    """
    The file's versions.
    """

    modules: BaseAndHead[CommitModules]
    """
    Each commit's modules.
    """

    @cached_property
    def sources(self) -> BaseAndHead[PythonSource]:
        """
        The source of each version.
        """
        return self.change.texts.apply_to_each(
            function=lambda text: PythonSource.from_text(text=text)
        )

    @cached_property
    def dotted_paths(self) -> BaseAndHead[str]:
        """
        The path each commit imports it by.
        """
        return BaseAndHead(
            base=self.modules.base.module_path(path=self.change.paths.old),
            head=self.modules.head.module_path(path=self.change.path),
        )

    @property
    def is_identifiable(self) -> bool:
        """
        Whether both versions parse and no other file of the base commit is importable
        by its dotted path.
        """
        return (
            all(source.parses for source in self.sources)
            and len(self.modules.base.module_files.get(self.dotted_paths.base, ())) == 1
        )


@dataclass(frozen=True, kw_only=True)
class MemberRenameDetection(RenameSource):
    """
    Detects a rename of a module's top-level definition: the module binds a new name in
    place of an old one, and the diff puts that new name in place of the old one.
    """

    @classproperty
    def label(cls) -> str:
        return "binding"

    @classproperty
    def reserved_name_prefix(cls) -> str:
        """
        The start of a name Python mangles inside its class or reserves for itself,
        never detected as renamed.
        """
        return "__"

    def decisions(self, *, changes: PullRequestChanges) -> RenameDecisions:
        commit_modules = CommitModules.from_trees(trees=changes.commits.trees)
        modules = [
            ChangedModule(change=change, modules=commit_modules)
            for change in changes.files
            if PythonComparison.applies(change=change)
        ]
        candidates = RenameDetection.candidates(changes=changes)
        renames: list[Rename] = []
        attributes: dict[ClassAttribute, AttributeRename] = {}
        for module in modules:
            for rename in self.member_renames(module=module, candidates=candidates):
                if isinstance(rename, AttributeRename):
                    attributes[rename.definitions.old] = rename
                else:
                    renames.append(rename)
        renames.extend(
            HierarchyCheck(
                commit_resolvers=MemberResolver.from_commit_modules(
                    modules=commit_modules
                )
            ).consistent(renames=attributes)
        )
        return RenameDecisions(
            accepted=tuple(sorted(renames, key=lambda rename: rename.identifiers.old))
        )

    def member_renames(
        self, *, module: ChangedModule, candidates: RenameCandidates
    ) -> Iterator[MemberRename | AttributeRename]:
        """
        :param module: A module the pull request changes.
        :param candidates: Every substitution the pull request's diff makes.
        :return: The renames of its top-level names and of the attributes of its
            top-level classes, when it can be told apart; those of attributes not
            checked against their class hierarchy yet.
        """
        if not module.is_identifiable:
            return
        sources = module.sources
        paths = module.dotted_paths
        members = candidates.dominant_pairs(
            identifiers=OldAndNew(
                old=sources.base.defined_names - sources.head.defined_names,
                new=sources.head.defined_names - sources.base.defined_names,
            )
        )
        for old, new in sorted(members.items()):
            yield MemberRename(
                identifiers=OldAndNew(
                    old=f"{paths.base}.{old}", new=f"{paths.head}.{new}"
                ),
                found_by=self,
            )
        classes = sources.apply_to_each(
            function=lambda source: self.top_level_classes(source=source)
        )
        for name, definition in sorted(classes.base.items()):
            head_name = members.get(name, name)
            if head_name in classes.head:
                yield from self.attribute_renames(
                    owners=BaseAndHead(
                        base=ModuleMember(module=paths.base, member_name=name),
                        head=ModuleMember(module=paths.head, member_name=head_name),
                    ),
                    definitions=BaseAndHead(
                        base=definition, head=classes.head[head_name]
                    ),
                    candidates=candidates,
                )

    def attribute_renames(
        self,
        *,
        owners: BaseAndHead[ModuleMember],
        definitions: BaseAndHead[ast.ClassDef],
        candidates: RenameCandidates,
    ) -> Iterator[AttributeRename]:
        """
        :param owners: Where each commit defines one class.
        :param definitions: The class as each commit defines it.
        :param candidates: Every substitution the pull request's diff makes.
        :return: The renames of its attributes, reserved names left out.
        """
        names = definitions.apply_to_each(
            function=lambda definition: (
                ClassStatement(definition=definition).attribute_names
            )
        )
        pairs = candidates.dominant_pairs(
            identifiers=OldAndNew(
                old=names.base - names.head, new=names.head - names.base
            )
        )
        for old, new in sorted(pairs.items()):
            if any(name.startswith(self.reserved_name_prefix) for name in (old, new)):
                continue
            yield AttributeRename.from_attributes(
                attributes=OldAndNew(
                    old=ClassAttribute(owner=owners.base, attribute_name=old),
                    new=ClassAttribute(owner=owners.head, attribute_name=new),
                ),
                found_by=self,
            )

    @staticmethod
    def top_level_classes(*, source: PythonSource) -> dict[str, ast.ClassDef]:
        """
        :param source: A module.
        :return: The classes its top level defines, by name, those it defines more
            than once left out.
        """
        classes = [
            statement
            for statement in source.tree.body
            if isinstance(statement, ast.ClassDef)
        ]
        counts = Counter(definition.name for definition in classes)
        return {
            definition.name: definition
            for definition in classes
            if counts[definition.name] == 1
        }


# %% renames consistent across a class hierarchy


@dataclass(frozen=True, kw_only=True)
class HierarchyCheck(HasCommitResolvers):
    """
    Keeps only the renames of class attributes that every class overriding them or
    overridden by them makes alike, so that a renamed method still overrides what it
    did.
    """

    subclasses: dict[ModuleMember, list[PossibleSubclass] | None] = field(
        default_factory=dict, compare=False, repr=False
    )
    """
    The classes that may inherit from each class looked up so far.
    """

    def consistent(
        self, *, renames: dict[ClassAttribute, AttributeRename]
    ) -> list[AttributeRename]:
        """
        :param renames: The renames of class attributes, by the attribute renamed.
        :return: Those consistent with the renames kept, dropped until none changes.
        """
        kept = dict(renames)
        dropped = True
        while dropped:
            dropped = False
            for attribute, rename in list(kept.items()):
                if not self.is_consistent(rename=rename, kept=kept):
                    del kept[attribute]
                    dropped = True
        return list(kept.values())

    def is_consistent(
        self, *, rename: AttributeRename, kept: dict[ClassAttribute, AttributeRename]
    ) -> bool:
        """
        :param rename: The rename of a class attribute.
        :param kept: The renames of class attributes kept so far.
        :return: Whether no ancestor or possible subclass of its class defines the new
            name, each that defines the old name renames it alike, and the class does
            not still inherit the old name in the head commit.
        """
        owner = rename.definitions.old.owner
        if owner not in self.subclasses:
            self.subclasses[owner] = self.commit_resolvers.base.possible_subclasses(
                member=owner
            )
        subclasses = self.subclasses[owner]
        ancestors = self.commit_resolvers.base.defining_ancestors(
            member=owner, attribute_name=rename.unqualified_names.old
        )
        if (
            subclasses is None
            or ancestors is None
            or self.commit_resolvers.base.defining_ancestors(
                member=owner, attribute_name=rename.unqualified_names.new
            )
            != ()
            or self.commit_resolvers.head.defining_ancestors(
                member=rename.definitions.new.owner,
                attribute_name=rename.unqualified_names.old,
            )
            != ()
        ):
            return False
        for subclass in subclasses:
            names = subclass.statement.attribute_names
            if rename.unqualified_names.new in names or (
                rename.unqualified_names.old in names
                and not self.is_renamed_alike(
                    member=subclass.identity, rename=rename, kept=kept
                )
            ):
                return False
        return all(
            self.is_renamed_alike(member=ancestor, rename=rename, kept=kept)
            for ancestor in ancestors
        )

    @staticmethod
    def is_renamed_alike(
        *,
        member: ModuleMember | None,
        rename: AttributeRename,
        kept: dict[ClassAttribute, AttributeRename],
    ) -> bool:
        """
        :param member: A class overriding or overridden by the renamed attribute,
            ``None`` when it is no module's top-level class.
        :param rename: The rename of a class attribute.
        :param kept: The renames of class attributes kept so far.
        :return: Whether the class's attribute of the old name is renamed to the same
            new name.
        """
        if member is None:
            return False
        other = kept.get(
            ClassAttribute(owner=member, attribute_name=rename.unqualified_names.old)
        )
        return (
            other is not None
            and other.unqualified_names.new == rename.unqualified_names.new
        )
