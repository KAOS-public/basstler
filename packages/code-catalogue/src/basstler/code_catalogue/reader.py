"""
Reading the definitions of one Python file into the catalogue's records.
"""

from __future__ import annotations

import ast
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
from basstler.code_catalogue.python_source import LineSpan, ParsedSource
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
    ImportPathOnly,
    ImportResolver,
    ModuleResolver,
    ModuleScopes,
    NameTarget,
    Resolution,
)
from basstler.code_catalogue.scopes import (
    AssignmentNode,
    DefinitionNode,
    FunctionNode,
    ImportedBinding,
    LocalPath,
    Scope,
    ScopeKind,
    ScopeReader,
)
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


# %% where a definition is read


@dataclass(frozen=True)
class ReadingContext:
    """
    The place in a file whose names are read.
    """

    path: LocalPath = LocalPath()
    """
    The definition whose body it is, the module's for the top level.
    """

    scopes: tuple[Scope, ...] = ()
    """
    The scopes whose names are seen there, innermost first, without the top level.
    """

    kind: ScopeKind = ScopeKind.MODULE
    """
    Whose body it is.
    """

    def member_path(self, name: str) -> LocalPath:
        """
        :param name: The name of a definition in the body.
        :return: Its path.
        """
        if self.kind is ScopeKind.FUNCTION:
            return self.path.inside_function.member(name)
        return self.path.member(name)

    def with_scope(self, scope: Scope) -> ReadingContext:
        """
        :param scope: A scope around less than the whole body.
        :return: This place, seeing the names of that scope first.
        """
        return replace(self, scopes=(scope, *self.scopes))

    def body(self, path: LocalPath, scope: Scope) -> ReadingContext:
        """
        :param path: A definition read in this place.
        :param scope: The names its body binds.
        :return: Its body, which sees no name of a class around it.
        """
        return ReadingContext(
            path,
            (
                scope,
                *(seen for seen in self.scopes if seen.kind is not ScopeKind.CLASS),
            ),
            scope.kind,
        )


# %% the reader


@dataclass(frozen=True)
class DefinitionReader:
    """
    Reads the definitions of one Python file.
    """

    source: ParsedSource
    """
    The file's content, which must parse.
    """

    file: PurePosixPath
    """
    Where the file is, from the commit's root.
    """

    module_path: ModulePath
    """
    The dotted path it is known by.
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
        return cls(ParsedSource(text), file, ModulePath(file.stem, None))

    @cached_property
    def scope_reader(self) -> ScopeReader:
        """
        What reads the names each part of the file binds.
        """
        return ScopeReader(self.source)

    @cached_property
    def module_scopes(self) -> ModuleScopes:
        """
        The names the file binds at its top level and in each of its classes.
        """
        return ModuleScopes(
            self.module_path.name,
            self.file,
            self.scope_reader.module_scope(),
            dict(self.class_scopes(self.source.tree.body, ReadingContext())),
        )

    def class_scopes(
        self, statements: list[ast.stmt], context: ReadingContext
    ) -> Iterator[tuple[LocalPath, Scope]]:
        """
        :param statements: The body of a module or class.
        :param context: The place it is.
        :return: The names each class in it binds, by where the class is, but for the
            classes in a function.
        """
        for node in self.scope_reader.own_nodes(statements):
            if isinstance(node, ast.ClassDef):
                path = context.member_path(node.name)
                scope = self.scope_reader.class_scope(node, path)
                yield path, scope
                yield from self.class_scopes(node.body, context.body(path, scope))

    @cached_property
    def resolver(self) -> ModuleResolver:
        """
        What decides what the file's names refer to.
        """
        return ModuleResolver(self.module_scopes, self.imports)

    # %%% every definition

    def definitions(self) -> tuple[AnyDefinition, ...]:
        """
        :return: The file's module, then every definition in it, at any depth, in the
            order they are written.
        """
        occurrences: Counter[str] = Counter()
        numbered: list[AnyDefinition] = []
        for definition in (
            self.module_definition(),
            *self.definitions_in(self.source.tree.body, ReadingContext()),
        ):
            occurrences[definition.qualified_name] += 1
            numbered.append(
                replace(definition, occurrence=occurrences[definition.qualified_name])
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
        for node in self.scope_reader.own_nodes(statements):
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
            owner = context.path.qualified_name(self.module_path.name)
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
        body = self.source.tree.body
        name = self.module_path.name
        return ModuleDefinition(
            name=name.rpartition(".")[2],
            qualified_name=name,
            module=name,
            owner=None,
            occurrence=1,
            is_conditional=False,
            file=self.file,
            lines=LineSpan(1, max(1, len(self.source.text.splitlines()))),
            docstring=ast.get_docstring(self.source.tree),
            body_hash=NormalisedCode.from_nodes(
                statement
                for statement in body
                if not isinstance(
                    statement,
                    (DefinitionNode, AssignmentNode, ast.Import, ast.ImportFrom),
                )
            ).hash,
            import_root=self.module_path.import_root,
            name_basis=(
                Basis.UNKNOWN if self.module_path.import_root is None else Basis.DERIVED
            ),
            imports=self.imported_names(),
        )

    def imported_names(self) -> tuple[Import, ...]:
        """
        :return: What the file's imports bind, ordered by name and text.
        """
        imported = {
            name
            for node in ast.walk(self.source.tree)
            for name in self.scope_reader.names_imported_by(node)
        }
        return tuple(
            Import(
                name.bound_name,
                self.reference(
                    str(name.path),
                    name.path.parts[-1] if name.path.parts else None,
                    self.resolver.bound_to(ImportedBinding(name.path), ()),
                ),
            )
            for name in sorted(
                imported, key=lambda name: (name.bound_name, str(name.path))
            )
        )

    def value_definitions(
        self, node: AssignmentNode, context: ReadingContext
    ) -> Iterator[ValueDefinition]:
        """
        :param node: An assignment at the file's top level.
        :param context: The top level.
        :return: The record of each name it assigns.
        """
        documentation = self.documentation_below(self.source.tree).get(node)
        last = documentation or node
        for target in self.scope_reader.assigned_names(node):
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
                if node.value is not None and self.assigns_one_name(node)
                else None,
                documentation and self.text_of(documentation),
                NormalisedCode.from_nodes((node,)).hash,
            )

    @staticmethod
    def assigns_one_name(node: AssignmentNode) -> bool:
        """
        :param node: An assignment.
        :return: Whether its value is what one plain name is bound to.
        """
        if isinstance(node, ast.Assign):
            return len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
        return isinstance(node, (ast.AnnAssign, ast.TypeAlias))

    def value_definition(
        self,
        name: str,
        kind: DefinitionKind,
        context: ReadingContext,
        lines: LineSpan,
        declared_type: DeclaredType,
        value: str | None,
        docstring: str | None,
        body_hash: str,
    ) -> ValueDefinition:
        """
        :param name: The name bound.
        :param kind: Whether it is a module's value or a type parameter.
        :param context: The place it is bound.
        :param lines: Its lines.
        :param declared_type: What it is annotated with.
        :param value: What it is assigned, as written.
        :param docstring: Its documentation.
        :param body_hash: The hash of the code binding it.
        :return: Its record.
        """
        return ValueDefinition(
            name=name,
            qualified_name=context.member_path(name).qualified_name(
                self.module_path.name
            ),
            module=self.module_path.name,
            owner=context.path.qualified_name(self.module_path.name),
            occurrence=1,
            is_conditional=False,
            file=self.file,
            lines=lines,
            docstring=docstring,
            body_hash=body_hash,
            kind=kind,
            declared_type=declared_type,
            value=value,
        )

    def type_parameters(
        self, node: DefinitionNode, path: LocalPath, context: ReadingContext
    ) -> Iterator[ValueDefinition]:
        """
        :param node: A function or class definition.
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
        generic = context.with_scope(self.scope_reader.type_parameter_scope(node, path))
        yield self.function_definition(node, path, context, generic)
        yield from self.type_parameters(node, path, generic)
        yield from self.definitions_in(
            node.body,
            generic.body(path, self.scope_reader.function_scope(node, path)),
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
        takes_receiver = is_method and StandardName.STATIC_METHOD not in {
            decorator.qualified_name
            for decorator in decorators
            if isinstance(decorator, DerivedReference)
        }
        return FunctionDefinition(
            name=node.name,
            qualified_name=path.qualified_name(self.module_path.name),
            module=self.module_path.name,
            owner=context.path.qualified_name(self.module_path.name),
            occurrence=1,
            is_conditional=False,
            file=self.file,
            lines=self.lines_of(node),
            docstring=ast.get_docstring(node),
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
        generic = context.with_scope(self.scope_reader.type_parameter_scope(node, path))
        body = generic.body(path, self.scope_reader.class_scope(node, path))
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
        options = self.dataclass_options(node, context)
        return ClassDefinition(
            name=node.name,
            qualified_name=path.qualified_name(self.module_path.name),
            module=self.module_path.name,
            owner=context.path.qualified_name(self.module_path.name),
            occurrence=1,
            is_conditional=False,
            file=self.file,
            lines=self.lines_of(node),
            docstring=ast.get_docstring(node),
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
            attributes=tuple(self.attributes(node, body, options)),
        )

    def dataclass_options(
        self, node: ast.ClassDef, context: ReadingContext
    ) -> DataclassOptions | None:
        """
        :param node: A class definition.
        :param context: The place it is.
        :return: What it passes to the standard dataclass decorator, ``None`` when it
            is not decorated with it.
        """
        decorator = next(
            (
                decorator
                for decorator in node.decorator_list
                if self.refers_to(decorator, StandardName.DATACLASS, context)
            ),
            None,
        )
        if decorator is None:
            return None
        return DataclassOptions(
            is_frozen=self.option(decorator, DataclassOption.FROZEN, StaticTruth.NO),
            is_keyword_only=self.option(
                decorator, DataclassOption.KEYWORD_ONLY, StaticTruth.NO
            ),
            generates_initializer=self.option(
                decorator, DataclassOption.INITIALIZED, StaticTruth.YES
            ),
        )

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
            its methods declare on the instance.
        """
        declared: set[str] = set()
        for attribute in (
            *self.body_attributes(node, body, options),
            *self.instance_attributes(node, body),
        ):
            if attribute.name not in declared:
                declared.add(attribute.name)
                yield attribute

    def body_attributes(
        self, node: ast.ClassDef, body: ReadingContext, options: DataclassOptions | None
    ) -> Iterator[Attribute]:
        """
        :param node: A class definition.
        :param body: Its body.
        :param options: What it passes to the standard dataclass decorator.
        :return: Each attribute its body assigns or annotates.
        """
        documentation = self.documentation_below(node)
        keyword_only = options and options.is_keyword_only
        for statement in self.scope_reader.own_nodes(node.body):
            if not isinstance(statement, AssignmentNode):
                continue
            annotation = (
                statement.annotation if isinstance(statement, ast.AnnAssign) else None
            )
            if annotation is not None and self.refers_to(
                annotation, StandardName.KEYWORD_ONLY_MARKER, body
            ):
                keyword_only = keyword_only and StaticTruth.YES
                continue
            is_field = (
                options is not None
                and annotation is not None
                and not self.refers_to(annotation, StandardName.CLASS_VARIABLE, body)
            )
            below = documentation.get(statement)
            for target in self.scope_reader.assigned_names(statement):
                yield Attribute(
                    name=target.id,
                    place=AttributePlace.CLASS_BODY,
                    line=statement.lineno,
                    declared_type=self.declared_type(annotation, body),
                    value=(
                        ast.unparse(statement.value)
                        if statement.value is not None
                        and self.assigns_one_name(statement)
                        else None
                    ),
                    docstring=below and self.text_of(below),
                    dataclass_field=(
                        self.field_options(statement.value, keyword_only, body)
                        if is_field
                        else None
                    ),
                )

    def field_options(
        self,
        value: ast.expr | None,
        keyword_only: StaticTruth,
        body: ReadingContext,
    ) -> DataclassFieldOptions:
        """
        :param value: What a dataclass's body assigns to a field.
        :param keyword_only: Whether its fields are passed by name alone from there on.
        :param body: The class's body.
        :return: How the initializer takes the field.
        """
        configuration = (
            value
            if isinstance(value, ast.Call)
            and self.refers_to(value, StandardName.DATACLASS_FIELD, body)
            else None
        )
        return DataclassFieldOptions(
            is_initialized=self.option(
                configuration, DataclassOption.INITIALIZED, StaticTruth.YES
            ),
            is_keyword_only=self.option(
                configuration, DataclassOption.KEYWORD_ONLY, keyword_only
            ),
        )

    def instance_attributes(
        self, node: ast.ClassDef, body: ReadingContext
    ) -> Iterator[Attribute]:
        """
        :param node: A class definition.
        :param body: Its body.
        :return: Each attribute one of its methods assigns on its first parameter, the
            annotated assignments first.
        """
        assignments = [
            (statement, target, method)
            for method in node.body
            if isinstance(method, FunctionNode)
            for receiver in [*method.args.posonlyargs, *method.args.args][:1]
            for statement in self.scope_reader.own_nodes(method.body)
            if isinstance(statement, (ast.Assign, ast.AnnAssign))
            for target in (
                statement.targets
                if isinstance(statement, ast.Assign)
                else [statement.target]
            )
            if isinstance(target, ast.Attribute)
            and isinstance(target.value, ast.Name)
            and target.value.id == receiver.arg
        ]
        for statement, target, method in sorted(
            assignments, key=lambda found: isinstance(found[0], ast.Assign)
        ):
            path = body.member_path(method.name)
            yield Attribute(
                name=target.attr,
                place=AttributePlace.METHOD_BODY,
                line=statement.lineno,
                declared_type=self.declared_type(
                    statement.annotation
                    if isinstance(statement, ast.AnnAssign)
                    else None,
                    body.body(path, self.scope_reader.function_scope(method, path)),
                ),
                value=None,
                docstring=None,
                dataclass_field=None,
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

    def refers_to(
        self, expression: ast.expr, name: StandardName, context: ReadingContext
    ) -> bool:
        """
        :param expression: An expression.
        :param name: A name of the standard library.
        :param context: The place the expression is.
        :return: Whether what the expression names, subscripts or calls is that name.
        """
        reference = self.expression_reference(self.applied(expression), context)
        return (
            isinstance(reference, DerivedReference) and reference.qualified_name == name
        )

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
            ast.unparse(annotation), tuple(self.types_named_in(annotation, context))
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
        if self.refers_to(annotation, StandardName.LITERAL, context):
            return
        arguments = (
            annotation.slice.elts
            if isinstance(annotation.slice, ast.Tuple)
            else [annotation.slice]
        )
        if self.refers_to(annotation, StandardName.ANNOTATED, context):
            arguments = arguments[:1]
        for argument in arguments:
            yield from self.types_named_in(argument, context)

    def types_named_in_text(
        self, annotation: ast.Constant, context: ReadingContext
    ) -> Iterator[AnyReference]:
        """
        :param annotation: An annotation written as a string.
        :param context: The place it is.
        :return: Every type it names, in order.
        """
        written = ParsedSource(annotation.value.strip())
        if not (
            written.parses
            and len(written.tree.body) == 1
            and isinstance(written.tree.body[0], ast.Expr)
        ):
            yield self.reference(
                ast.unparse(annotation), None, UnknownReason.UNPARSABLE_TEXT
            )
            return
        yield from self.types_named_in(written.tree.body[0].value, context)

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
        path = self.dotted_path(
            expression.value if isinstance(expression, ast.Subscript) else expression
        )
        text = ast.unparse(written or expression)
        if path is None:
            return self.reference(text, None, UnknownReason.NOT_A_NAME)
        return self.reference(
            text, path[-1], self.resolver.referred_to(path, context.scopes)
        )

    @staticmethod
    def dotted_path(expression: ast.expr) -> tuple[str, ...] | None:
        """
        :param expression: An expression.
        :return: The names a plain dotted name holds, ``None`` for anything else.
        """
        names: list[str] = []
        while isinstance(expression, ast.Attribute):
            names.append(expression.attr)
            expression = expression.value
        if not isinstance(expression, ast.Name):
            return None
        return (expression.id, *reversed(names))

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
