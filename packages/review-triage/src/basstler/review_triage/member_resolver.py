"""
Proving what the names and attributes of one commit's modules refer to, read from its
source alone.
"""

from __future__ import annotations

import ast
import builtins
import sys
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import PurePosixPath

from krrood.patterns.mixin import Mixin

from basstler.git.base_and_head import BaseAndHead
from basstler.review_triage.commit_tree import CommitModules, PythonFileName
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.referents import (
    ClassStatement,
    InheritanceBuiltin,
    ModuleNames,
    StandardLibraryMember,
    StandardLibraryReferent,
    StandardLibraryModule,
)
from basstler.review_triage.renames import (
    DOTTED_NAME_SEPARATOR,
    ClassAttribute,
    ModuleMember,
    ModuleObject,
    Referent,
    UnprovenReferent,
)

# %% what is read of the commit


@dataclass(frozen=True, kw_only=True)
class ParsedFile:
    """
    A file of the commit that parses.
    """

    path: PurePosixPath
    """
    Where the commit holds it.
    """

    tree: ast.Module
    """
    Its syntax tree.
    """

    @cached_property
    def class_statements(self) -> tuple[ClassStatement, ...]:
        """
        Every class statement of the file at any depth, in :func:`ast.walk` order.
        """
        return tuple(
            ClassStatement(definition=node)
            for node in ast.walk(self.tree)
            if isinstance(node, ast.ClassDef)
        )


@dataclass(frozen=True, kw_only=True)
class PossibleSubclass:
    """
    A class that may inherit from another, judged by the names its bases spell.
    """

    statement: ClassStatement
    """
    The statement defining it.
    """

    identity: ModuleMember | None
    """
    What it is, ``None`` unless it is a module's top-level class.
    """


# %% resolving names across the commit


@dataclass(kw_only=True)
class MemberResolver:
    """
    Proves what the names and attributes of one commit's modules refer to, following
    imports from module to module and attributes through class hierarchies, each module
    read once.
    """

    modules: CommitModules
    """
    The commit's modules.
    """

    read_modules: dict[str, ModuleNames | None] = field(default_factory=dict)
    """
    Each module read so far, ``None`` when no single parsable file is that module.
    """

    read_files: dict[str, ParsedFile | None] = field(default_factory=dict)
    """
    Each file read so far by its key, ``None`` when it does not parse.
    """

    @classmethod
    def from_commit_modules(
        cls, *, modules: BaseAndHead[CommitModules]
    ) -> BaseAndHead[MemberResolver]:
        """
        :param modules: The modules of two commits.
        :return: What resolves the names of each.
        """
        return modules.apply_to_each(
            function=lambda commit_modules: cls(modules=commit_modules)
        )

    def names_of(self, *, module: str) -> ModuleNames | None:
        """
        :param module: A dotted module path.
        :return: The module, ``None`` when no single parsable file of the commit is it.
        """
        if module not in self.read_modules:
            keys = self.modules.module_files.get(module, ())
            names = None
            if len(keys) == 1:
                text = self.modules.texts_of(files=keys)[keys[0]]
                is_package = keys[0].endswith(PythonFileName.PACKAGE_INITIALIZER)
                names = ModuleNames.from_text(
                    module=module, text=text, is_package=is_package
                )
            if names is not None and not names.source.parses:
                names = None
            self.read_modules[module] = names
        return self.read_modules[module]

    def is_standard_library(self, *, module: str) -> bool:
        """
        :param module: A dotted module path.
        :return: Whether it is a module of the standard library no file of the commit
            shadows.
        """
        root = module.partition(DOTTED_NAME_SEPARATOR)[0]
        return root in sys.stdlib_module_names and root not in self.package_roots

    @cached_property
    def package_roots(self) -> frozenset[str]:
        """
        The first component of the dotted path of every module of the commit.
        """
        return frozenset(
            module.partition(DOTTED_NAME_SEPARATOR)[0]
            for module in self.modules.module_files
        )

    def member_referent(
        self,
        *,
        module: str,
        member_name: str,
        followed: frozenset[ModuleMember] = frozenset(),
    ) -> Referent:
        """
        :param module: A dotted module path.
        :param member_name: A name the module may bind at its top level.
        :param followed: The members whose imports are being followed.
        :return: What the name refers to, an :class:`UnprovenReferent` when it is not
            proven.
        """
        member = ModuleMember(module=module, member_name=member_name)
        if self.is_standard_library(module=module):
            return StandardLibraryReferent(module=module, member_name=member_name)
        names = self.names_of(module=module)
        if names is None or member in followed:
            return UnprovenReferent()
        return self.top_level_referent(
            names=names, name=member_name, followed=followed | {member}
        )

    def top_level_referent(
        self,
        *,
        names: ModuleNames,
        name: str,
        followed: frozenset[ModuleMember] = frozenset(),
    ) -> Referent:
        """
        :param names: A module.
        :param name: A name its top level may bind.
        :param followed: The members whose imports are being followed.
        :return: What the name refers to, a builtin when the module binds it nowhere, an
            :class:`UnprovenReferent` when it is not proven: bound to more than one
            thing, possibly by a star import, or also a submodule's name.
        """
        scope = names.scope
        submodule = f"{names.module}{DOTTED_NAME_SEPARATOR}{name}"
        is_submodule = submodule in self.modules.module_files
        bindings = scope.bindings.get(name, ())
        star_imports = tuple(
            star
            for star in scope.star_imports
            if self.star_import_may_bind(
                module=names.source.imported_module(node=star),
                name=name,
                visited=frozenset({names.module}),
            )
        )
        if star_imports and not names.overrides_star_imports(
            name=name, star_imports=star_imports
        ):
            return UnprovenReferent()
        if not bindings:
            if is_submodule:
                return ModuleObject(module=submodule)
            if hasattr(builtins, name):
                return StandardLibraryReferent(
                    module=StandardLibraryModule.BUILTINS, member_name=name
                )
            return UnprovenReferent()
        if is_submodule:
            return UnprovenReferent()
        if len(bindings) == 1 and bindings[0].defines_own_member:
            return ModuleMember(module=names.module, member_name=name)
        referents = {
            binding.imported_referent(names=names, resolver=self, followed=followed)
            for binding in bindings
        }
        return referents.pop() if len(referents) == 1 else UnprovenReferent()

    def star_import_may_bind(
        self, *, module: str, name: str, visited: frozenset[str]
    ) -> bool:
        """
        :param module: A dotted module path a star import imports from.
        :param name: A name.
        :param visited: The modules whose star imports are being followed.
        :return: Whether the star import may bind the name: ``False`` only when the
            module is the commit's and neither it, its star imports nor its submodules
            bind it.
        """
        names = None if module in visited else self.names_of(module=module)
        if names is None or name in names.scope.bindings:
            return True
        if f"{module}{DOTTED_NAME_SEPARATOR}{name}" in self.modules.module_files:
            return True
        return any(
            self.star_import_may_bind(
                module=names.source.imported_module(node=star),
                name=name,
                visited=visited | {module},
            )
            for star in names.scope.star_imports
        )

    def module_expression_referent(
        self, *, names: ModuleNames, expression: ast.expr
    ) -> Referent:
        """
        :param names: A module.
        :param expression: A name or a chain of attributes its top level evaluates,
            subscripts and calls looked through.
        :return: What it refers to, an :class:`UnprovenReferent` when it is not proven.
        """
        if isinstance(expression, (ast.Subscript, ast.Call)):
            inner = (
                expression.value
                if isinstance(expression, ast.Subscript)
                else expression.func
            )
            return self.module_expression_referent(names=names, expression=inner)
        if isinstance(expression, ast.Name):
            return self.top_level_referent(names=names, name=expression.id)
        if not isinstance(expression, ast.Attribute):
            return UnprovenReferent()
        value = self.module_expression_referent(
            names=names, expression=expression.value
        )
        return value.attribute_referent(attribute_name=expression.attr, resolver=self)

    def module_attribute_referent(
        self, *, module: str, attribute_name: str
    ) -> Referent:
        """
        :param module: The dotted path of a module.
        :param attribute_name: The name of an attribute read from it.
        :return: What the attribute refers to, an :class:`UnprovenReferent` when it is
            not proven.
        """
        if self.is_standard_library(module=module):
            return StandardLibraryReferent(module=module, member_name=attribute_name)
        return self.member_referent(module=module, member_name=attribute_name)

    def modules_naming(self, *, word: str) -> tuple[ModuleNames, ...]:
        """
        :param word: A Python name.
        :return: Every Python file of the commit holding it as a whole word, those that
            do not parse included.
        """
        texts = self.modules.texts_of(files=self.modules.files_naming(word=word))
        paths = {self.modules.path_of(file=file): text for file, text in texts.items()}
        return tuple(
            ModuleNames.from_text(
                module=self.modules.module_path(path=path),
                text=text,
                is_package=path.name == PythonFileName.PACKAGE_INITIALIZER,
            )
            for path, text in paths.items()
        )

    def is_imported_elsewhere(self, *, member: ModuleMember) -> bool:
        """
        :param member: A name a module of the commit binds at its top level.
        :return: Whether another Python file of the commit imports that name from the
            module, or may: one that does not parse counts as one that does.
        """
        return any(
            not names.source.parses
            or member.dotted_path
            in {
                binding.source
                for binding in names.source.name_bindings_as_written.bindings
            }
            for names in self.modules_naming(word=member.member_name)
            if names.module != member.module
        )

    # %%% classes

    def class_definition(self, *, member: ModuleMember) -> ast.ClassDef | None:
        """
        :param member: A module's top-level name.
        :return: The class it is bound to, ``None`` when it is not proven to be a class
            the module defines once.
        """
        names = self.names_of(module=member.module)
        if names is None or self.top_level_referent(
            names=names, name=member.member_name
        ) != (member):
            return None
        definitions = [
            statement
            for statement in names.source.tree.body
            if isinstance(statement, ast.ClassDef)
            and statement.name == member.member_name
        ]
        return definitions[0] if len(definitions) == 1 else None

    def attribute_names(self, *, member: ModuleMember) -> frozenset[str]:
        """
        :param member: A class of the commit.
        :return: The attributes it defines itself, none when it is not proven a class.
        """
        definition = self.class_definition(member=member)
        if definition is None:
            return frozenset()
        return ClassStatement(definition=definition).attribute_names

    def base_referents(
        self, *, member: ModuleMember
    ) -> tuple[Referent | StandardLibraryMember, ...]:
        """
        :param member: A class of the commit.
        :return: What each of its bases refers to, :attr:`InheritanceBuiltin.OBJECT` for a class listing
            none.
        """
        definition = self.class_definition(member=member)
        names = self.names_of(module=member.module)
        if definition is None or names is None:
            return (UnprovenReferent(),)
        if not definition.bases:
            return (InheritanceBuiltin.OBJECT,)
        return tuple(
            self.module_expression_referent(names=names, expression=base)
            for base in definition.bases
        )

    def is_plain_class(self, *, member: ModuleMember) -> bool:
        """
        :param member: A class of the commit.
        :return: Whether its decorators and keywords, such as a metaclass, all come
            from the standard library, which adds no attribute a class names.
        """
        definition = self.class_definition(member=member)
        names = self.names_of(module=member.module)
        if definition is None or names is None:
            return False
        return all(
            isinstance(
                self.module_expression_referent(names=names, expression=part),
                StandardLibraryMember,
            )
            for part in (
                *definition.decorator_list,
                *(keyword.value for keyword in definition.keywords),
            )
        )

    def attribute_owner(
        self,
        *,
        member: ModuleMember,
        attribute_name: str,
        visited: frozenset[ModuleMember] = frozenset(),
    ) -> Referent:
        """
        :param member: A class of the commit.
        :param attribute_name: An attribute read from it or from its instances.
        :param visited: The classes looked through already.
        :return: The class attribute the read refers to, ``None`` when it is not
            proven.
        """
        if member in visited:
            return UnprovenReferent()
        if attribute_name in self.attribute_names(member=member):
            return ClassAttribute(owner=member, attribute_name=attribute_name)
        return self.inherited_attribute_owner(
            member=member, attribute_name=attribute_name, visited=visited
        )

    def inherited_attribute_owner(
        self,
        *,
        member: ModuleMember,
        attribute_name: str,
        visited: frozenset[ModuleMember] = frozenset(),
    ) -> Referent:
        """
        :param member: A class of the commit.
        :param attribute_name: An attribute it inherits, as ``super()`` reads it.
        :param visited: The classes looked through already.
        :return: The class attribute of its only base class the read refers to,
            ``None`` when it is not proven.
        """
        if not self.is_plain_class(member=member):
            return UnprovenReferent()
        bases = [
            base
            for base in self.base_referents(member=member)
            if base != InheritanceBuiltin.OBJECT
        ]
        if len(bases) != 1 or not isinstance(bases[0], ModuleMember):
            return UnprovenReferent()
        return self.attribute_owner(
            member=bases[0], attribute_name=attribute_name, visited=visited | {member}
        )

    # %%% class hierarchies

    def defining_ancestors(
        self, *, member: ModuleMember, attribute_name: str
    ) -> tuple[ModuleMember, ...] | None:
        """
        :param member: A class of the commit.
        :param attribute_name: The name of an attribute.
        :return: Every class of the commit it inherits from that defines the attribute,
            ``None`` when an ancestor is not proven, is not a plain class, or is one of
            the standard library that has the attribute.
        """
        found: list[ModuleMember] = []
        pending = [member]
        visited = {member}
        while pending:
            current = pending.pop()
            if not self.is_plain_class(member=current):
                return None
            for base in self.base_referents(member=current):
                if isinstance(base, StandardLibraryMember):
                    if not isinstance(base.imported_object, type) or hasattr(
                        base.imported_object, attribute_name
                    ):
                        return None
                    continue
                if not isinstance(base, ModuleMember) or (
                    self.class_definition(member=base) is None
                ):
                    return None
                if base in visited:
                    continue
                visited.add(base)
                pending.append(base)
                if attribute_name in self.attribute_names(member=base):
                    found.append(base)
        return tuple(found)

    def possible_subclasses(
        self, *, member: ModuleMember
    ) -> list[PossibleSubclass] | None:
        """
        :param member: A class of the commit.
        :return: Every class of the commit that may inherit from it at any depth;
            ``None`` when a file that may define one does not parse.
        """
        found: list[PossibleSubclass] = []
        pending = [member.member_name]
        seen_names = {member.member_name}
        seen: set[ast.ClassDef] = set()
        while pending:
            name = pending.pop()
            for file in self.parsed_files(
                keys=self.modules.files_subclassing(name=name)
            ):
                if file is None:
                    return None
                for statement in file.class_statements:
                    definition = statement.definition
                    if definition in seen or name not in statement.base_words:
                        continue
                    seen.add(definition)
                    identity = self.top_level_class(file=file, node=definition)
                    if identity == member:
                        continue
                    found.append(
                        PossibleSubclass(statement=statement, identity=identity)
                    )
                    if definition.name not in seen_names:
                        seen_names.add(definition.name)
                        pending.append(definition.name)
        return found

    def parsed_files(self, *, keys: tuple[str, ...]) -> list[ParsedFile | None]:
        """
        :param keys: Files of the commit, those not read yet being read together.
        :return: Each file, ``None`` for one that does not parse.
        """
        unread = tuple(key for key in keys if key not in self.read_files)
        for key, text in self.modules.texts_of(files=unread).items():
            source = PythonSource.from_text(text=text)
            self.read_files[key] = (
                ParsedFile(path=self.modules.path_of(file=key), tree=source.tree)
                if source.parses
                else None
            )
        return [self.read_files[key] for key in keys]

    def top_level_class(
        self, *, file: ParsedFile, node: ast.ClassDef
    ) -> ModuleMember | None:
        """
        :param file: A file of the commit.
        :param node: A class it defines.
        :return: The class, when it is a top-level class of the only file of its
            module.
        """
        if node not in file.tree.body:
            return None
        module = self.modules.module_path(path=file.path)
        member = ModuleMember(module=module, member_name=node.name)
        return member if self.class_definition(member=member) is not None else None


# %% both commits of a pull request


@dataclass(frozen=True, kw_only=True)
class HasCommitResolvers(Mixin):
    """
    Something that compares what names refer to before and after a pull request.
    """

    commit_resolvers: BaseAndHead[MemberResolver]
    """
    What each commit's names refer to.
    """
