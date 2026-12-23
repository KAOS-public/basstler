"""
Reading the definitions of one Python file into the catalogue's records.
"""

from __future__ import annotations

import ast
import builtins
import inspect
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import cached_property
from itertools import pairwise
from pathlib import PurePosixPath

from basstler.code_catalogue.definitions import (
    AnyDefinition,
    Attribute,
    AttributePlace,
    ClassDefinition,
    DataclassFieldOptions,
    DataclassOptions,
    DefinitionKind,
    FunctionDefinition,
    Import,
    ModuleDefinition,
    Parameter,
    ParameterKind,
    Signature,
    StaticTruth,
    ValueDefinition,
)
from basstler.code_catalogue.module_paths import ModulePath
from basstler.code_catalogue.python_source import (
    FUTURE_MODULE,
    LiftedLimits,
    LineSpan,
    ParsedSource,
)
from basstler.code_catalogue.references import (
    Annotation,
    AnyReference,
    Basis,
    DeclaredType,
    DerivedReference,
    MissingAnnotation,
    UnknownReason,
    UnknownReference,
)
from basstler.code_catalogue.resolution import (
    BUILTINS,
    LITERAL_TYPES,
    TYPING_MODULES,
    ImportPathOnly,
    ImportResolver,
    ModuleResolver,
    NameTarget,
    Resolution,
)
from basstler.code_catalogue.scopes import (
    AssignmentNode,
    DefinitionNode,
    FunctionNode,
    ImportedBinding,
    LocalPath,
    NameUse,
    ScopeKind,
    ReadingContext,
)
from basstler.code_catalogue.source_module import SourceModule
from basstler.code_catalogue.syntax_hash import NormalisedCode

# %% names the reading recognises


class StandardName(StrEnum):
    """
    The names of the standard library whose meaning the catalogue records.
    """

    DATACLASS = "dataclasses.dataclass"
    """
    The decorator generating a class's initializer from its fields.
    """

    DATACLASS_FIELD = "dataclasses.field"
    """
    The function configuring one field.
    """

    KEYWORD_ONLY_MARKER = "dataclasses.KW_ONLY"
    """
    The annotation after which every field is passed by name alone.
    """

    CLASS_VARIABLE = "typing.ClassVar"
    """
    The annotation of a class attribute that is no field.
    """

    LITERAL = "typing.Literal"
    """
    A type listing values, not types.
    """

    ANNOTATED = "typing.Annotated"
    """
    A type followed by metadata that names no type.
    """

    STATIC_METHOD = "builtins.staticmethod"
    """
    The decorator of a method that takes no instance or class.
    """

    ABSTRACT_STATIC_METHOD = "abc.abstractstaticmethod"
    """
    The former decorator of such a method that a subclass must define.
    """

    def is_meant_by(self, meaning: Resolution) -> StaticTruth:
        """
        :param meaning: What an expression names in the end.
        :return: Whether it is this name, whichever of the typing modules it is read
            from.
        """
        if isinstance(meaning, UnknownReason):
            return StaticTruth.UNKNOWN
        module, _, name = meaning.qualified_name.rpartition(".")
        own_module, _, own_name = self.rpartition(".")
        is_same_module = module == own_module or (
            module in TYPING_MODULES and own_module in TYPING_MODULES
        )
        return (
            StaticTruth.YES if is_same_module and name == own_name else StaticTruth.NO
        )


class DataclassOption(StrEnum):
    """
    The options of the dataclass decorator and of its field function the catalogue
    records.
    """

    INITIALIZED = "init"
    """
    Whether the initializer is generated, or takes the field.
    """

    KEYWORD_ONLY = "kw_only"
    """
    Whether fields are passed by name alone.
    """

    FROZEN = "frozen"
    """
    Whether instances refuse assignment.
    """


INITIALIZER = "__init__"
"""
The method the dataclass decorator writes unless the class defines it.
"""

BUILTIN_TYPES = frozenset(
    f"{BUILTINS}.{name}"
    for name, value in vars(builtins).items()
    if isinstance(value, type) and value is not type
)
"""
The builtin classes, calling one of which gives an instance of it.
"""

FIELD_FREE_EXPRESSIONS = (
    ast.Constant,
    ast.Compare,
    ast.GeneratorExp,
    ast.Lambda,
    *LITERAL_TYPES,
)
"""
The expressions whose value is never what :func:`dataclasses.field` returns.
"""

# %% one declaration of an attribute


@dataclass(frozen=True)
class AttributeDeclaration:
    """
    One statement of a class body assigning or annotating a name.
    """

    statement: AssignmentNode
    """
    The statement.
    """

    always_runs: bool
    """
    Whether it is in no block that may not run.
    """

    keyword_only: StaticTruth | None
    """
    Whether a dataclass's fields are passed by name alone from there on, ``None``
    without the decorator.
    """

    @property
    def annotation(self) -> ast.expr | None:
        """
        What it annotates the name with, ``None`` when it does not.
        """
        return (
            self.statement.annotation
            if isinstance(self.statement, ast.AnnAssign)
            else None
        )


@dataclass(frozen=True)
class ReceiverAssignment:
    """
    An attribute a method assigns on its receiver.
    """

    name: str
    """
    The attribute's name.
    """

    lines: LineSpan
    """
    The lines of the assignment; of the attribute alone where a loop or a ``with``
    assigns it.
    """

    annotation: ast.expr | None
    """
    What the assignment annotates it with, ``None`` when it does not.
    """


# %% the reader


@dataclass(frozen=True)
class DefinitionReader:
    """
    Reads the definitions of one Python file.
    """

    module: SourceModule
    """
    The file.
    """

    imports: ImportResolver = field(default_factory=ImportPathOnly)
    """
    What follows the names the file imports.
    """

    @classmethod
    def for_file_alone(cls, text: str, file: PurePosixPath) -> DefinitionReader:
        """
        :param text: The content of a Python file.
        :param file: Where the file is.
        :return: Its reader, knowing the file by its name and following no import.
        """
        return cls(SourceModule(ParsedSource(text), file, ModulePath(file.stem, None)))

    @cached_property
    def resolver(self) -> ModuleResolver:
        """
        What decides what the file's names refer to.
        """
        return ModuleResolver(self.module.scopes, self.imports)

    # %%% every definition

    @LiftedLimits()
    def definitions(self) -> tuple[AnyDefinition, ...]:
        """
        :return: The file's module, then every definition in it, at any depth, in the
            order they are written.
        """
        occurrences: Counter[str] = Counter()
        numbered: list[AnyDefinition] = []
        for definition in (
            self.module_definition(),
            *self.definitions_in(self.module.source.tree.body, ReadingContext()),
        ):
            occurrences[definition.qualified_name] += 1
            occurrence = occurrences[definition.qualified_name]
            numbered.append(
                definition
                if occurrence == definition.occurrence
                else replace(definition, occurrence=occurrence)
            )
        return tuple(numbered)

    def definitions_in(
        self, statements: list[ast.stmt], context: ReadingContext
    ) -> Iterator[AnyDefinition]:
        """
        :param statements: The body of a module, class or function.
        :param context: The place it is.
        :return: Every definition in it, at any depth.
        """
        for node in self.module.scope_reader.own_statements(statements):
            if isinstance(node, FunctionNode):
                found = self.function_and_its_definitions(node, context)
            elif isinstance(node, ast.ClassDef):
                found = self.class_and_its_definitions(node, context)
            elif context.kind is ScopeKind.MODULE and isinstance(node, AssignmentNode):
                found = self.value_definitions(node, context)
            else:
                continue
            if node in statements:
                yield from found
                continue
            owner = context.path.qualified_name(self.module.path.name)
            for definition in found:
                yield (
                    replace(definition, is_conditional=True)
                    if definition.owner == owner
                    else definition
                )

    # %%% modules and values

    def module_definition(self) -> ModuleDefinition:
        """
        :return: The record of the file itself.
        """
        body = self.module.source.tree.body
        name = self.module.path.name
        return ModuleDefinition(
            name=name.rpartition(".")[2],
            qualified_name=name,
            module=name,
            owner=None,
            occurrence=1,
            is_conditional=False,
            file=self.module.file,
            lines=LineSpan(1, max(1, self.module.source.line_count)),
            docstring=ast.get_docstring(self.module.source.tree),
            docstring_lines=self.docstring_lines(self.module.source.tree),
            body_hash=NormalisedCode.from_nodes(
                statement for statement in body if not self.is_recorded_apart(statement)
            ).hash,
            import_root=self.module.path.import_root,
            name_basis=(
                Basis.UNKNOWN if self.module.path.import_root is None else Basis.DERIVED
            ),
            imports=self.imported_names(),
        )

    @staticmethod
    def is_recorded_apart(statement: ast.stmt) -> bool:
        """
        :param statement: A statement of the file's top level.
        :return: Whether it is a definition or one of the module's imports, which those
            of ``__future__`` are not.
        """
        if isinstance(statement, ast.ImportFrom):
            return statement.module != FUTURE_MODULE
        return isinstance(statement, (DefinitionNode, AssignmentNode, ast.Import))

    def imported_names(self) -> tuple[Import, ...]:
        """
        :return: What the file's imports bind, ordered by name and text.
        """
        return tuple(
            Import(
                name.bound_name,
                self.reference(
                    name.written_path,
                    name.path.parts[-1] if name.path.parts else None,
                    self.resolver.bound_to(ImportedBinding(name.path), ()),
                ),
                name.lines,
            )
            for name in sorted(
                self.module.scope_reader.imported_names,
                key=lambda name: (name.bound_name, name.written_path, name.lines.first),
            )
        )

    @cached_property
    def module_documentation_below(self) -> dict[ast.stmt, ast.Expr]:
        """
        :meth:`documentation_below` of the file's top level.
        """
        return self.documentation_below(self.module.source.tree)

    def value_definitions(
        self, node: AssignmentNode, context: ReadingContext
    ) -> Iterator[ValueDefinition]:
        """
        :param node: An assignment at the file's top level.
        :param context: The top level.
        :return: The record of each name it assigns, then of each type parameter an
            alias declares.
        """
        documentation = self.module_documentation_below.get(node)
        last = documentation or node
        for target in self.module.scope_reader.assigned_names(node):
            yield self.value_definition(
                target.id,
                DefinitionKind.MODULE_VALUE,
                context,
                LineSpan(node.lineno, last.end_lineno),
                self.declared_type(
                    node.annotation if isinstance(node, ast.AnnAssign) else None,
                    context,
                ),
                ast.unparse(node.value)
                if node.value is not None
                and self.module.scope_reader.assigns_one_name(node)
                else None,
                documentation,
                NormalisedCode.from_nodes((node,)).hash,
            )
        if isinstance(node, ast.TypeAlias):
            path = context.member_path(node.name.id)
            yield from self.type_parameters(
                node,
                path,
                context.with_scope(
                    self.module.scope_reader.type_parameter_scope(node, path)
                ),
            )

    def value_definition(
        self,
        name: str,
        kind: DefinitionKind,
        context: ReadingContext,
        lines: LineSpan,
        declared_type: DeclaredType,
        value: str | None,
        documentation: ast.Expr | None,
        body_hash: str,
    ) -> ValueDefinition:
        """
        :param name: The name bound.
        :param kind: Whether it is a module's value or a type parameter.
        :param context: The place it is bound.
        :param lines: Its lines.
        :param declared_type: What it is annotated with.
        :param value: What it is assigned, as written.
        :param documentation: The string documenting it.
        :param body_hash: The hash of the code binding it.
        :return: Its record.
        """
        return ValueDefinition(
            name=name,
            qualified_name=context.member_path(name).qualified_name(
                self.module.path.name
            ),
            module=self.module.path.name,
            owner=context.path.qualified_name(self.module.path.name),
            occurrence=1,
            is_conditional=False,
            file=self.module.file,
            lines=lines,
            docstring=documentation and self.text_of(documentation),
            docstring_lines=(
                documentation
                and LineSpan(documentation.lineno, documentation.end_lineno)
            ),
            body_hash=body_hash,
            kind=kind,
            declared_type=declared_type,
            value=value,
        )

    def type_parameters(
        self,
        node: DefinitionNode | ast.TypeAlias,
        path: LocalPath,
        context: ReadingContext,
    ) -> Iterator[ValueDefinition]:
        """
        :param node: A function or class definition, or a type alias.
        :param path: Where it is.
        :param context: The place its annotations are read, seeing its type parameters.
        :return: The record of each type parameter it declares.
        """
        for parameter in node.type_params:
            yield self.value_definition(
                parameter.name,
                DefinitionKind.TYPE_PARAMETER,
                replace(context, path=path, kind=ScopeKind.TYPE_PARAMETERS),
                LineSpan(parameter.lineno, parameter.end_lineno),
                self.declared_type(
                    parameter.bound if isinstance(parameter, ast.TypeVar) else None,
                    context,
                ),
                None,
                None,
                NormalisedCode.from_nodes((parameter,)).hash,
            )

    # %%% functions

    def function_and_its_definitions(
        self, node: FunctionNode, context: ReadingContext
    ) -> Iterator[AnyDefinition]:
        """
        :param node: A function definition.
        :param context: The place it is.
        :return: Its record, then those of its type parameters and of every definition
            in its body.
        """
        path = context.member_path(node.name)
        generic = context.with_scope(
            self.module.scope_reader.type_parameter_scope(node, path)
        )
        yield self.function_definition(node, path, context, generic)
        yield from self.type_parameters(node, path, generic)
        yield from self.definitions_in(
            node.body,
            generic.body(path, self.module.scope_reader.function_scope(node, path)),
        )

    def function_definition(
        self,
        node: FunctionNode,
        path: LocalPath,
        context: ReadingContext,
        generic: ReadingContext,
    ) -> FunctionDefinition:
        """
        :param node: A function definition.
        :param path: Where it is.
        :param context: The place it is.
        :param generic: The same place, seeing its type parameters.
        :return: Its record.
        """
        decorators = self.decorators(node, context)
        is_method = context.kind is ScopeKind.CLASS
        takes_receiver = is_method and not self.is_static(node, context)
        return FunctionDefinition(
            name=node.name,
            qualified_name=path.qualified_name(self.module.path.name),
            module=self.module.path.name,
            owner=context.path.qualified_name(self.module.path.name),
            occurrence=1,
            is_conditional=False,
            file=self.module.file,
            lines=self.lines_of(node),
            docstring=ast.get_docstring(node),
            docstring_lines=self.docstring_lines(node),
            body_hash=NormalisedCode.from_nodes(node.body).hash,
            kind=DefinitionKind.METHOD if is_method else DefinitionKind.FUNCTION,
            decorators=decorators,
            signature=Signature(
                parameters=tuple(self.parameters(node.args, generic, takes_receiver)),
                returned_type=self.declared_type(node.returns, generic),
                is_asynchronous=isinstance(node, ast.AsyncFunctionDef),
            ),
            returns_its_argument=self.returns_its_argument(node, is_method),
        )

    def is_static(self, node: FunctionNode, context: ReadingContext) -> bool:
        """
        :param node: A function definition.
        :param context: The place it is.
        :return: Whether one of its decorators is known to make it a static method.
        """
        return any(
            name.is_meant_by(self.meaning(decorator, context)) is StaticTruth.YES
            for decorator in node.decorator_list
            for name in (
                StandardName.STATIC_METHOD,
                StandardName.ABSTRACT_STATIC_METHOD,
            )
        )

    def parameters(
        self, arguments: ast.arguments, context: ReadingContext, takes_receiver: bool
    ) -> Iterator[Parameter]:
        """
        :param arguments: The parameters of a function definition.
        :param context: The place their annotations are read.
        :param takes_receiver: Whether its first parameter takes an instance or class.
        :return: The record of each parameter, in order.
        """
        positional = [
            *(
                (parameter, ParameterKind.POSITIONAL_ONLY)
                for parameter in arguments.posonlyargs
            ),
            *(
                (parameter, ParameterKind.POSITIONAL_OR_KEYWORD)
                for parameter in arguments.args
            ),
        ]
        without_default = len(positional) - len(arguments.defaults)
        defaults = [None] * without_default + arguments.defaults
        listed = [
            (parameter, kind, default)
            for (parameter, kind), default in zip(positional, defaults, strict=True)
        ]
        if arguments.vararg is not None:
            listed.append((arguments.vararg, ParameterKind.REMAINING_POSITIONAL, None))
        listed.extend(
            (parameter, ParameterKind.KEYWORD_ONLY, default)
            for parameter, default in zip(
                arguments.kwonlyargs, arguments.kw_defaults, strict=True
            )
        )
        if arguments.kwarg is not None:
            listed.append((arguments.kwarg, ParameterKind.REMAINING_KEYWORD, None))
        for position, (parameter, kind, default) in enumerate(listed):
            yield Parameter(
                name=parameter.arg,
                kind=kind,
                declared_type=self.declared_type(parameter.annotation, context),
                default=default and ast.unparse(default),
                lines=LineSpan(parameter.lineno, (default or parameter).end_lineno),
                is_receiver=(
                    takes_receiver and position == 0 and position < len(positional)
                ),
            )

    @staticmethod
    def returns_its_argument(node: FunctionNode, is_method: bool) -> bool:
        """
        :param node: A function definition.
        :param is_method: Whether a class body holds it.
        :return: Whether it is an undecorated function of one parameter that only
            returns it.
        """
        arguments = node.args
        code = [
            statement
            for statement in node.body
            if not ParsedSource.is_documentation(statement)
        ]
        if (
            is_method
            or node.decorator_list
            or isinstance(node, ast.AsyncFunctionDef)
            or len(code) != 1
            or len(arguments.args) != 1
            or arguments.posonlyargs
            or arguments.kwonlyargs
            or arguments.vararg
            or arguments.kwarg
        ):
            return False
        return (
            isinstance(code[0], ast.Return)
            and isinstance(code[0].value, ast.Name)
            and code[0].value.id == arguments.args[0].arg
        )

    # %%% classes

    def class_and_its_definitions(
        self, node: ast.ClassDef, context: ReadingContext
    ) -> Iterator[AnyDefinition]:
        """
        :param node: A class definition.
        :param context: The place it is.
        :return: Its record, then those of its type parameters and of every definition
            in its body.
        """
        path = context.member_path(node.name)
        generic = context.with_scope(
            self.module.scope_reader.type_parameter_scope(node, path)
        )
        body = generic.body(path, self.module.scope_reader.class_scope(node, path))
        yield self.class_definition(node, path, context, generic, body)
        yield from self.type_parameters(node, path, generic)
        yield from self.definitions_in(node.body, body)

    def class_definition(
        self,
        node: ast.ClassDef,
        path: LocalPath,
        context: ReadingContext,
        generic: ReadingContext,
        body: ReadingContext,
    ) -> ClassDefinition:
        """
        :param node: A class definition.
        :param path: Where it is.
        :param context: The place it is.
        :param generic: The same place, seeing its type parameters.
        :param body: Its own body.
        :return: Its record.
        """
        has_dataclass_decorator, options = self.dataclass_decorator(node, context, body)
        return ClassDefinition(
            name=node.name,
            qualified_name=path.qualified_name(self.module.path.name),
            module=self.module.path.name,
            owner=context.path.qualified_name(self.module.path.name),
            occurrence=1,
            is_conditional=False,
            file=self.module.file,
            lines=self.lines_of(node),
            docstring=ast.get_docstring(node),
            docstring_lines=self.docstring_lines(node),
            body_hash=NormalisedCode.from_nodes(
                statement
                for statement in node.body
                if not isinstance(statement, DefinitionNode)
            ).hash,
            decorators=self.decorators(node, context),
            bases=tuple(
                self.expression_reference(base, generic) for base in node.bases
            ),
            keywords=tuple(
                ast.unparse(keyword.value)
                if keyword.arg is None
                else f"{keyword.arg}={ast.unparse(keyword.value)}"
                for keyword in node.keywords
            ),
            dataclass_options=options,
            has_dataclass_decorator=has_dataclass_decorator,
            attributes=tuple(self.attributes(node, body, options)),
        )

    def dataclass_decorator(
        self, node: ast.ClassDef, context: ReadingContext, body: ReadingContext
    ) -> tuple[StaticTruth, DataclassOptions | None]:
        """
        :param node: A class definition.
        :param context: The place it is.
        :param body: Its body.
        :return: Whether it has the standard dataclass decorator, and what it passes to
            it when it does.
        """
        found = {
            StandardName.DATACLASS.is_meant_by(
                self.meaning(self.applied(decorator), context)
            ): decorator
            for decorator in reversed(node.decorator_list)
        }
        if StaticTruth.YES not in found:
            return (
                StaticTruth.UNKNOWN if StaticTruth.UNKNOWN in found else StaticTruth.NO,
                None,
            )
        decorator = found[StaticTruth.YES]
        return StaticTruth.YES, DataclassOptions(
            is_frozen=self.option(decorator, DataclassOption.FROZEN, StaticTruth.NO),
            is_keyword_only=self.option(
                decorator, DataclassOption.KEYWORD_ONLY, StaticTruth.NO
            ),
            generates_initializer=self.generates_initializer(node, decorator, body),
        )

    def generates_initializer(
        self, node: ast.ClassDef, decorator: ast.expr, body: ReadingContext
    ) -> StaticTruth:
        """
        :param node: A class definition.
        :param decorator: Its dataclass decorator.
        :param body: Its body.
        :return: Whether the decorator writes its initializer, unknown when the body
            binds one only on some condition.
        """
        asked_for = self.option(decorator, DataclassOption.INITIALIZED, StaticTruth.YES)
        if asked_for is StaticTruth.NO or INITIALIZER not in body.scopes[0].bindings:
            return asked_for
        is_defined = any(
            (isinstance(statement, FunctionNode) and statement.name == INITIALIZER)
            or (
                isinstance(statement, ast.Assign)
                and any(
                    name.id == INITIALIZER
                    for name in self.module.scope_reader.assigned_names(statement)
                )
            )
            for statement in node.body
        )
        is_deleted = any(
            isinstance(statement, ast.Delete)
            for statement in self.module.scope_reader.own_statements(node.body)
        )
        return StaticTruth.NO if is_defined and not is_deleted else StaticTruth.UNKNOWN

    @staticmethod
    def option(
        expression: ast.expr | None, option: DataclassOption, default: StaticTruth
    ) -> StaticTruth:
        """
        :param expression: A decorator, or the value of a field.
        :param option: One of its options.
        :param default: What holds when the option is not passed.
        :return: Whether the option is on, unknown when it is computed or may come from
            an unpacked mapping.
        """
        if not isinstance(expression, ast.Call):
            return default
        for keyword in expression.keywords:
            if keyword.arg != option:
                continue
            if not (
                isinstance(keyword.value, ast.Constant)
                and isinstance(keyword.value.value, bool)
            ):
                return StaticTruth.UNKNOWN
            return StaticTruth.YES if keyword.value.value else StaticTruth.NO
        if any(keyword.arg is None for keyword in expression.keywords):
            return StaticTruth.UNKNOWN
        return default

    def attributes(
        self, node: ast.ClassDef, body: ReadingContext, options: DataclassOptions | None
    ) -> Iterator[Attribute]:
        """
        :param node: A class definition.
        :param body: Its body.
        :param options: What it passes to the standard dataclass decorator.
        :return: Every attribute it declares, once each: those of its body, then those
            its methods declare on their receiver. One its body does not annotate has
            the type a method annotates it with.
        """
        declared = {
            attribute.name: attribute
            for attribute in self.body_attributes(node, body, options)
        }
        for attribute in self.receiver_attributes(node, body):
            known = declared.setdefault(attribute.name, attribute)
            if known.declared_type.basis is Basis.UNKNOWN:
                declared[attribute.name] = replace(
                    known, declared_type=attribute.declared_type
                )
        yield from declared.values()

    def body_attributes(
        self, node: ast.ClassDef, body: ReadingContext, options: DataclassOptions | None
    ) -> Iterator[Attribute]:
        """
        :param node: A class definition.
        :param body: Its body.
        :param options: What it passes to the standard dataclass decorator.
        :return: Each attribute its body assigns or annotates, once.
        """
        documentation = self.documentation_below(node)
        for name, declarations in self.body_declarations(node, body, options).items():
            first = declarations[0].statement
            below = documentation.get(first)
            annotation = next(
                (one.annotation for one in reversed(declarations) if one.annotation),
                None,
            )
            assigned = [one for one in declarations if one.statement.value is not None]
            yield Attribute(
                name=name,
                place=AttributePlace.CLASS_BODY,
                lines=LineSpan(first.lineno, (below or first).end_lineno),
                declared_type=self.declared_type(annotation, body),
                value=(
                    ast.unparse(assigned[0].statement.value)
                    if len(assigned) == 1
                    and self.module.scope_reader.assigns_one_name(assigned[0].statement)
                    else None
                ),
                docstring=below and self.text_of(below),
                docstring_lines=below and LineSpan(below.lineno, below.end_lineno),
                dataclass_field=(
                    self.field_options(declarations, annotation, body)
                    if options is not None and annotation is not None
                    else None
                ),
            )

    def body_declarations(
        self, node: ast.ClassDef, body: ReadingContext, options: DataclassOptions | None
    ) -> dict[str, list[AttributeDeclaration]]:
        """
        :param node: A class definition.
        :param body: Its body.
        :param options: What it passes to the standard dataclass decorator.
        :return: Every assignment and annotation of each name in its body, but for the
            marker after which a dataclass's fields are passed by name alone.
        """
        found: dict[str, list[AttributeDeclaration]] = {}
        always_run = {id(statement) for statement in node.body}
        keyword_only = options and options.is_keyword_only
        for statement in self.module.scope_reader.own_statements(node.body):
            if not isinstance(statement, AssignmentNode):
                continue
            always_runs = id(statement) in always_run
            if keyword_only is not None and isinstance(statement, ast.AnnAssign):
                is_marker = self.is_read_by_dataclass_as(
                    StandardName.KEYWORD_ONLY_MARKER, statement.annotation, body
                )
                if is_marker is not StaticTruth.NO and keyword_only is StaticTruth.NO:
                    keyword_only = is_marker if always_runs else StaticTruth.UNKNOWN
                if is_marker is StaticTruth.YES:
                    if always_runs:
                        keyword_only = StaticTruth.YES
                    continue
            for target in self.module.scope_reader.assigned_names(statement):
                found.setdefault(target.id, []).append(
                    AttributeDeclaration(statement, always_runs, keyword_only)
                )
        return found

    def is_read_by_dataclass_as(
        self, name: StandardName, annotation: ast.expr, body: ReadingContext
    ) -> StaticTruth:
        """
        :param name: A name annotating something other than a field.
        :param annotation: What a dataclass annotates one of its names with.
        :param body: The class's body.
        :return: Whether the dataclass decorator takes the annotation for that name. In
            an annotation kept as text it knows it by one plain name, or as a member of
            the module defining it, and never within further quotes.
        """
        is_kept_as_text = self.module.source.keeps_annotations_as_text
        is_quoted = isinstance(annotation, ast.Constant) and isinstance(
            annotation.value, str
        )
        if is_quoted:
            annotation = ParsedSource(annotation.value.strip()).expression
        if annotation is None or (is_quoted and is_kept_as_text):
            return StaticTruth.NO
        path = ParsedSource.dotted_path(self.without_arguments(annotation))
        if path is None:
            is_computed = isinstance(annotation, ast.Call)
            return StaticTruth.UNKNOWN if is_computed else StaticTruth.NO
        context = replace(self.reading_annotations_in(body), use=NameUse.DEFERRED)
        truth = name.is_meant_by(self.meaning(annotation, context))
        if truth is not StaticTruth.YES or not (is_quoted or is_kept_as_text):
            return truth
        if path[0] in self.module.scopes.top_level.conditional_names:
            return StaticTruth.UNKNOWN
        if len(path) == 1:
            return StaticTruth.YES
        module = self.resolver.referred_to(path[:-1])
        is_from_its_module = len(path) == 2 and module == NameTarget(
            name.rpartition(".")[0]
        )
        return StaticTruth.YES if is_from_its_module else StaticTruth.NO

    def field_options(
        self,
        declarations: list[AttributeDeclaration],
        annotation: ast.expr,
        body: ReadingContext,
    ) -> DataclassFieldOptions | None:
        """
        :param declarations: Every assignment and annotation of a name in a dataclass's
            body, at least one of them annotated.
        :param annotation: The annotation that holds.
        :param body: The class's body.
        :return: How the initializer takes the field, ``None`` when it is none.
        """
        is_class_variable = self.is_read_by_dataclass_as(
            StandardName.CLASS_VARIABLE, annotation, body
        )
        if is_class_variable is StaticTruth.YES:
            return None
        assigned = [one for one in declarations if one.statement.value is not None]
        configuration = assigned[0].statement.value if assigned else None
        if (
            is_class_variable is StaticTruth.UNKNOWN
            or len(assigned) > 1
            or not all(one.always_runs for one in declarations)
            or self.may_hold_field_options(configuration, body)
        ):
            return DataclassFieldOptions(StaticTruth.UNKNOWN, StaticTruth.UNKNOWN)
        keyword_only = next(one for one in declarations if one.annotation).keyword_only
        if not self.is_field_call(configuration, body):
            configuration = None
        return DataclassFieldOptions(
            is_initialized=self.option(
                configuration, DataclassOption.INITIALIZED, StaticTruth.YES
            ),
            is_keyword_only=self.option(
                configuration, DataclassOption.KEYWORD_ONLY, keyword_only
            ),
        )

    def is_field_call(self, value: ast.expr | None, body: ReadingContext) -> bool:
        """
        :param value: What a dataclass's body assigns to a field.
        :param body: The class's body.
        :return: Whether it calls the function configuring a field.
        """
        return isinstance(value, ast.Call) and (
            StandardName.DATACLASS_FIELD.is_meant_by(self.meaning(value.func, body))
            is StaticTruth.YES
        )

    def may_hold_field_options(
        self, value: ast.expr | None, body: ReadingContext
    ) -> bool:
        """
        :param value: What a dataclass's body assigns to a field.
        :param body: The class's body.
        :return: Whether it may be what the function configuring a field returns,
            without calling it there.
        """
        if value is None or type(value) in FIELD_FREE_EXPRESSIONS:
            return False
        if isinstance(value, (ast.UnaryOp, ast.BinOp, ast.BoolOp, ast.IfExp)):
            return any(
                self.may_hold_field_options(operand, body)
                for operand in ast.iter_child_nodes(value)
                if isinstance(operand, ast.expr)
            )
        if isinstance(value, ast.Call):
            if self.is_field_call(value, body):
                return False
            called = self.meaning(value.func, body)
            return not (
                isinstance(called, NameTarget)
                and called.qualified_name in BUILTIN_TYPES
            )
        named = self.meaning(value, body)
        return not (isinstance(named, NameTarget) and (named.is_standard or named.file))

    def receiver_attributes(
        self, node: ast.ClassDef, body: ReadingContext
    ) -> Iterator[Attribute]:
        """
        :param node: A class definition.
        :param body: Its body.
        :return: Each attribute one of its methods assigns on its receiver, the
            annotated assignments first.
        """
        found = [
            (declaration, method)
            for method in self.module.scope_reader.own_statements(node.body)
            if isinstance(method, FunctionNode)
            for declaration in self.receiver_assignments(method, body)
        ]
        for declaration, method in sorted(
            found, key=lambda one: one[0].annotation is None
        ):
            path = body.member_path(method.name)
            yield Attribute(
                name=declaration.name,
                place=AttributePlace.METHOD_BODY,
                lines=declaration.lines,
                declared_type=self.declared_type(
                    declaration.annotation,
                    body.body(
                        path, self.module.scope_reader.function_scope(method, path)
                    ),
                ),
                value=None,
                docstring=None,
                docstring_lines=None,
                dataclass_field=None,
            )

    def receiver_assignments(
        self, method: FunctionNode, body: ReadingContext
    ) -> Iterator[ReceiverAssignment]:
        """
        :param method: A function a class body holds.
        :param body: The class's body.
        :return: Each attribute it assigns on its receiver, none for a static method or
            one that binds the receiver's name to something else.
        """
        receivers = [*method.args.posonlyargs, *method.args.args][:1]
        reader = self.module.scope_reader
        found = [
            self.receiver_assignment(statement, assigned)
            for receiver in receivers
            for statement in reader.own_statements(method.body)
            if not isinstance(statement, (ast.Delete, ast.AugAssign))
            for target in reader.binding_expressions(statement)
            for assigned in ast.walk(target)
            if isinstance(assigned, ast.Attribute)
            and isinstance(assigned.ctx, ast.Store)
            and isinstance(assigned.value, ast.Name)
            and assigned.value.id == receiver.arg
        ]
        if (
            found
            and not self.is_static(method, body)
            and receivers[0].arg
            not in reader.names_stored_in(method.body, counts_assignments=True)
        ):
            yield from found

    @staticmethod
    def receiver_assignment(
        statement: ast.stmt, assigned: ast.Attribute
    ) -> ReceiverAssignment:
        """
        :param statement: A statement of a method.
        :param assigned: An attribute it assigns.
        :return: The assignment.
        """
        written = statement if isinstance(statement, AssignmentNode) else assigned
        return ReceiverAssignment(
            assigned.attr,
            LineSpan(written.lineno, written.end_lineno),
            statement.annotation if isinstance(statement, ast.AnnAssign) else None,
        )

    # %%% names

    def decorators(
        self, node: DefinitionNode, context: ReadingContext
    ) -> tuple[AnyReference, ...]:
        """
        :param node: A function or class definition.
        :param context: The place it is.
        :return: What each of its decorators refers to.
        """
        return tuple(
            self.expression_reference(self.applied(decorator), context, decorator)
            for decorator in node.decorator_list
        )

    @staticmethod
    def applied(expression: ast.expr) -> ast.expr:
        """
        :param expression: An expression, such as a decorator.
        :return: The function it calls, itself when it is no call.
        """
        return expression.func if isinstance(expression, ast.Call) else expression

    @staticmethod
    def without_arguments(expression: ast.expr) -> ast.expr:
        """
        :param expression: An expression, such as a type.
        :return: What it subscripts, itself when it is no subscript.
        """
        return expression.value if isinstance(expression, ast.Subscript) else expression

    def meaning(self, expression: ast.expr, context: ReadingContext) -> Resolution:
        """
        :param expression: An expression.
        :param context: The place it is.
        :return: What it names or subscripts, every alias followed, or why that is
            unknown.
        """
        path = ParsedSource.dotted_path(self.without_arguments(expression))
        if path is None:
            return UnknownReason.NOT_A_NAME
        named = self.resolver.referred_to(
            path, context.scopes, context.reading_at(expression)
        )
        return named.meaning if isinstance(named, NameTarget) else named

    def declared_type(
        self, annotation: ast.expr | None, context: ReadingContext
    ) -> DeclaredType:
        """
        :param annotation: An annotation, ``None`` when there is none.
        :param context: The place it is.
        :return: What it declares.
        """
        if annotation is None:
            return MissingAnnotation()
        return Annotation(
            ast.unparse(annotation),
            tuple(
                self.types_named_in(annotation, self.reading_annotations_in(context))
            ),
        )

    def reading_annotations_in(self, context: ReadingContext) -> ReadingContext:
        """
        :param context: A place in the file.
        :return: The same place, for the names its annotations hold.
        """
        return replace(
            context,
            use=NameUse.DEFERRED
            if self.module.source.keeps_annotations_as_text
            else NameUse.ANNOTATION,
        )

    def types_named_in(
        self, annotation: ast.expr, context: ReadingContext
    ) -> Iterator[AnyReference]:
        """
        :param annotation: An annotation or a part of one.
        :param context: The place it is.
        :return: Every type it names, in order.
        """
        if isinstance(annotation, ast.Constant):
            if isinstance(annotation.value, str):
                yield from self.types_named_in_text(annotation, context)
            return
        if isinstance(annotation, (ast.Name, ast.Attribute, ast.Call)):
            yield self.expression_reference(annotation, context)
            return
        if not isinstance(annotation, ast.Subscript):
            for part in ast.iter_child_nodes(annotation):
                if isinstance(part, ast.expr):
                    yield from self.types_named_in(part, context)
            return
        yield from self.types_named_in(annotation.value, context)
        subscripted = self.meaning(annotation, context)
        if StandardName.LITERAL.is_meant_by(subscripted) is StaticTruth.YES:
            return
        arguments = (
            annotation.slice.elts
            if isinstance(annotation.slice, ast.Tuple)
            else [annotation.slice]
        )
        if StandardName.ANNOTATED.is_meant_by(subscripted) is StaticTruth.YES:
            arguments = arguments[:1]
        reads_text_as_type = isinstance(subscripted, NameTarget) and (
            subscripted.is_standard or subscripted.file is not None
        )
        for argument in arguments:
            is_text = isinstance(argument, ast.Constant) and isinstance(
                argument.value, str
            )
            if is_text and not reads_text_as_type:
                yield self.reference(
                    ast.unparse(argument), None, UnknownReason.TEXT_OF_UNKNOWN_USE
                )
                continue
            yield from self.types_named_in(argument, context)

    def types_named_in_text(
        self, annotation: ast.Constant, context: ReadingContext
    ) -> Iterator[AnyReference]:
        """
        :param annotation: An annotation written as a string.
        :param context: The place it is.
        :return: Every type it names, in order.
        """
        written = ParsedSource(annotation.value.strip()).expression
        if written is None:
            yield self.reference(
                ast.unparse(annotation), None, UnknownReason.UNPARSABLE_TEXT
            )
            return
        yield from self.types_named_in(written, replace(context, use=NameUse.DEFERRED))

    def expression_reference(
        self,
        expression: ast.expr,
        context: ReadingContext,
        written: ast.expr | None = None,
    ) -> AnyReference:
        """
        :param expression: An expression naming something, such as a base class or a
            type.
        :param context: The place it is.
        :param written: The expression whose text is recorded, *expression* when none.
        :return: What it refers to, ignoring its type arguments.
        """
        path = ParsedSource.dotted_path(self.without_arguments(expression))
        text = ast.unparse(written or expression)
        if path is None:
            return self.reference(text, None, UnknownReason.NOT_A_NAME)
        return self.reference(
            text,
            path[-1],
            self.resolver.referred_to(
                path, context.scopes, context.reading_at(expression)
            ),
        )

    @staticmethod
    def reference(text: str, name: str | None, resolution: Resolution) -> AnyReference:
        """
        :param text: An expression as written.
        :param name: The last name it refers to.
        :param resolution: What it refers to, or why that is unknown.
        :return: Its record.
        """
        if isinstance(resolution, NameTarget):
            return DerivedReference(
                text, name, resolution.qualified_name, resolution.file
            )
        return UnknownReference(text, name, resolution)

    # %%% text and lines

    @staticmethod
    def lines_of(node: DefinitionNode) -> LineSpan:
        """
        :param node: A function or class definition.
        :return: Its lines, its decorators included.
        """
        return LineSpan(
            min(
                [node.lineno, *(decorator.lineno for decorator in node.decorator_list)]
            ),
            node.end_lineno,
        )

    @staticmethod
    def docstring_lines(node: DefinitionNode | ast.Module) -> LineSpan | None:
        """
        :param node: A module, function or class.
        :return: The lines of its documentation, ``None`` when it has none.
        """
        first = next(iter(node.body), None)
        if first is None or not ParsedSource.is_documentation(first):
            return None
        return LineSpan(first.lineno, first.end_lineno)

    @staticmethod
    def documentation_below(
        node: ast.Module | ast.ClassDef,
    ) -> dict[ast.stmt, ast.Expr]:
        """
        :param node: A module or class.
        :return: The string right below each assignment in its body that has one.
        """
        return {
            statement: below
            for statement, below in pairwise(node.body)
            if isinstance(statement, AssignmentNode)
            and ParsedSource.is_documentation(below)
        }

    @staticmethod
    def text_of(documentation: ast.Expr) -> str:
        """
        :param documentation: A bare string.
        :return: Its text, without its indentation.
        """
        return inspect.cleandoc(documentation.value.value)
