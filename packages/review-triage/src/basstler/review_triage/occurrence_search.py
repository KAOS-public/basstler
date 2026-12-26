"""
Finding the occurrences of a file's names proven to refer to a renamed definition.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

from basstler.review_triage.member_resolver import MemberResolver
from basstler.review_triage.name_scopes import (
    Comprehension,
    NameScope,
    UnknownValue,
)
from basstler.review_triage.referents import (
    ClassInstance,
    InheritanceBuiltin,
    ModuleNames,
    PropertyAccessor,
    ReceivingDecorator,
)
from basstler.review_triage.renames import (
    BindingRename,
    ClassAttribute,
    ModuleMember,
    Referent,
)
from basstler.review_triage.source_positions import SourcePositions, TextEdit

# %% finding the occurrences of one file


@dataclass(frozen=True, kw_only=True)
class MethodReceiver:
    """
    The parameter a method of a module's top-level class receives its instance or its
    class by.
    """

    parameter_name: str
    """
    The parameter's name.
    """

    owner: ModuleMember
    """
    The class defining the method.
    """


@dataclass(frozen=True, kw_only=True)
class SearchedScope:
    """
    A scope enclosing the node the search visits, with the class or method receiver it
    belongs to.
    """

    scope: NameScope
    """
    The names the scope binds.
    """

    class_owner: ModuleMember | None = None
    """
    The class whose body the scope is, for a top-level class of the module.
    """

    receiver: MethodReceiver | None = None
    """
    The receiver of the method whose body the scope is, for a method of
    :attr:`class_owner`'s class.
    """


@dataclass(kw_only=True)
class OccurrenceSearch(ast.NodeVisitor):
    """
    Finds the occurrences of renamed definitions' old names in one file that are proven
    to refer to those definitions, following the file's scopes, its classes and the
    receivers of their methods.
    """

    resolver: MemberResolver
    """
    What the commit's names refer to.
    """

    names: ModuleNames
    """
    The file searched.
    """

    renames: dict[str, tuple[BindingRename, ...]]
    """
    The renames searched for, by the definition's old name.
    """

    positions: SourcePositions
    """
    The file's positions.
    """

    scopes: list[SearchedScope] = field(default_factory=list)
    """
    The scopes enclosing the node visited, outermost first.
    """

    edits: list[TextEdit] = field(default_factory=list)
    """
    The occurrences found, each with its new name.
    """

    def search(self) -> list[TextEdit]:
        """
        :return: The occurrences proven to refer to a renamed definition, each with its
            new name.
        """
        self.scopes = [SearchedScope(scope=self.names.scope)]
        for statement in self.names.source.tree.body:
            self.visit(statement)
        return self.edits

    # %%% scopes

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        """
        Visit the function's decorators, defaults and annotations in the enclosing
        scope, and its body in its own.

        :param node: The function.
        """
        outer = [*node.decorator_list, node.args]
        if node.returns is not None:
            outer.append(node.returns)
        body = SearchedScope(
            scope=NameScope.opened_by(node=node),
            receiver=self.method_receiver(node=node),
        )
        self.visit_definition(node, outer, body)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """
        Visit the class's decorators and bases in the enclosing scope, and its body in
        its own.

        :param node: The class.
        """
        owner = ModuleMember(module=self.names.module, member_name=node.name)
        is_top_level_class = (
            len(self.scopes) == 1
            and self.resolver.class_definition(member=owner) is not None
        )
        body = SearchedScope(
            scope=NameScope.opened_by(node=node),
            class_owner=owner if is_top_level_class else None,
        )
        self.visit_definition(
            node, [*node.decorator_list, *node.bases, *node.keywords], body
        )

    def visit_definition(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
        outer: list[ast.AST],
        body: SearchedScope,
    ) -> None:
        """
        :param node: A function or class.
        :param outer: Its parts evaluated outside its body.
        :param body: The scope of its body.
        """
        self.found(
            name=node.name, offset=self.positions.definition_name_offset(node=node)
        )
        type_parameters = SearchedScope(
            scope=NameScope(
                bindings={
                    parameter.name: (UnknownValue(),) for parameter in node.type_params
                }
            )
        )
        self.scopes.append(type_parameters)
        for part in outer:
            self.visit(part)
        self.scopes.append(body)
        for statement in node.body:
            self.visit(statement)
        del self.scopes[-2:]

    def visit_Lambda(self, node: ast.Lambda) -> None:
        """
        Visit the lambda's defaults in the enclosing scope, and its body in its own.

        :param node: The lambda.
        """
        self.visit(node.args)
        self.scopes.append(SearchedScope(scope=NameScope.opened_by(node=node)))
        self.visit(node.body)
        self.scopes.pop()

    def generic_visit(self, node: ast.AST) -> None:
        """
        Visit a comprehension in its own scope, an asynchronous function as any
        function, any other node in the current scope.

        :param node: The node visited.
        """
        if isinstance(node, ast.AsyncFunctionDef):
            self.visit_FunctionDef(node)
            return
        if not isinstance(node, Comprehension.node_types):
            super().generic_visit(node)
            return
        self.scopes.append(SearchedScope(scope=NameScope.opened_by(node=node)))
        super().generic_visit(node)
        self.scopes.pop()

    def method_receiver(
        self, *, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> MethodReceiver | None:
        """
        :param node: A function defined in the current scope.
        :return: Its receiver, when it is a method of a top-level class whose
            decorators all leave its first parameter the instance or the class.
        """
        owner = self.scopes[-1].class_owner
        parameters = (*node.args.posonlyargs, *node.args.args)
        if owner is None or not parameters:
            return None
        for decorator in node.decorator_list:
            is_accessor = (
                isinstance(decorator, ast.Attribute)
                and decorator.attr in PropertyAccessor
            )
            if not is_accessor and (
                self.expression_referent(expression=decorator)
                not in frozenset(ReceivingDecorator)
            ):
                return None
        return MethodReceiver(parameter_name=parameters[0].arg, owner=owner)

    # %%% occurrences

    def visit_Name(self, node: ast.Name) -> None:
        """
        :param node: A name the code uses or binds.
        """
        self.found(
            name=node.id,
            offset=self.positions.node_offset(
                line=node.lineno, byte_column=node.col_offset
            ),
        )

    def visit_Attribute(self, node: ast.Attribute) -> None:
        """
        :param node: An attribute, which refers to a renamed definition when it is read
            from that definition's module, its class, an instance of the class as a
            method receives it, or ``super()`` in a method of a subclass.
        """
        self.visit(node.value)
        if node.attr not in self.renames:
            return
        end = self.positions.node_offset(
            line=node.end_lineno, byte_column=node.end_col_offset
        )
        self.record(
            name=node.attr,
            offset=end - len(node.attr),
            referent=self.attribute_referent(node=node),
        )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """
        :param node: An import of module members, each renamed member among them
            imported by its new name, and bound by it when bound by its own name.
        """
        module = self.names.source.imported_module(node=node)
        for alias in node.names:
            if alias.name not in self.renames:
                continue
            referent = self.resolver.member_referent(
                module=module, member_name=alias.name
            )
            self.record(
                name=alias.name,
                offset=self.positions.node_offset(
                    line=alias.lineno, byte_column=alias.col_offset
                ),
                referent=referent,
            )
            if alias.asname == alias.name:
                end = self.positions.node_offset(
                    line=alias.end_lineno, byte_column=alias.end_col_offset
                )
                self.record(
                    name=alias.asname, offset=end - len(alias.asname), referent=referent
                )

    def found(self, *, name: str, offset: int) -> None:
        """
        :param name: A name the code uses or binds in the current scope.
        :param offset: Where it is.
        """
        if name in self.renames:
            self.record(
                name=name, offset=offset, referent=self.name_referent(name=name)
            )

    def record(self, *, name: str, offset: int, referent: Referent | None) -> None:
        """
        :param name: An old name of a renamed definition.
        :param offset: Where it occurs.
        :param referent: What the occurrence refers to.
        """
        rename = next(
            (rename for rename in self.renames[name] if rename.definition == referent),
            None,
        )
        if rename is not None and self.positions.text[offset:].startswith(name):
            self.edits.append(
                TextEdit(
                    start=offset, end=offset + len(name), replacement=rename.new_name
                )
            )

    # %%% referents

    def name_referent(self, *, name: str) -> Referent | None:
        """
        :param name: A name the current scope uses.
        :return: What it refers to, ``None`` when it is not proven.
        """
        for depth, searched in enumerate(reversed(self.scopes)):
            scope = searched.scope
            if (scope.class_body and depth > 0) or name not in scope.bindings:
                continue
            if searched is self.scopes[0]:
                break
            if searched.class_owner is not None:
                return self.class_body_referent(owner=searched.class_owner, name=name)
            bindings = scope.bindings[name]
            receiver = searched.receiver
            if len(bindings) != 1:
                return None
            if receiver is not None and receiver.parameter_name == name:
                return ClassInstance(owner=receiver.owner)
            return bindings[0].imported_referent(
                names=self.names, resolver=self.resolver
            )
        return self.resolver.top_level_referent(names=self.names, name=name)

    def class_body_referent(self, *, owner: ModuleMember, name: str) -> Referent | None:
        """
        :param owner: A top-level class of the file.
        :param name: A name its body binds.
        :return: The class's attribute, ``None`` when the module binds the name too,
            so that its body may read the module's before binding its own.
        """
        if self.names.scope.imports_everything or name in self.names.scope.bindings:
            return None
        return ClassAttribute(owner=owner, attribute_name=name)

    def expression_referent(self, *, expression: ast.expr) -> Referent | None:
        """
        :param expression: A name or a chain of attributes, a call looked through.
        :return: What it refers to, ``None`` when it is not proven.
        """
        if isinstance(expression, ast.Call):
            return self.expression_referent(expression=expression.func)
        if isinstance(expression, ast.Name):
            return self.name_referent(name=expression.id)
        if not isinstance(expression, ast.Attribute):
            return None
        return self.attribute_referent(node=expression)

    def attribute_referent(self, *, node: ast.Attribute) -> Referent | None:
        """
        :param node: An attribute.
        :return: What it refers to, ``None`` when it is not proven.
        """
        receiver = self.scopes[-1].receiver
        if receiver is not None and self.is_super_call(expression=node.value):
            return self.resolver.inherited_attribute_owner(
                member=receiver.owner, attribute_name=node.attr
            )
        if isinstance(node.value, ast.Call):
            return None
        value = self.expression_referent(expression=node.value)
        if value is None:
            return None
        return value.attribute_referent(
            attribute_name=node.attr, resolver=self.resolver
        )

    def is_super_call(self, *, expression: ast.expr) -> bool:
        """
        :param expression: An expression of the current scope.
        :return: Whether it calls the builtin ``super`` without arguments.
        """
        return (
            isinstance(expression, ast.Call)
            and not expression.args
            and not expression.keywords
            and self.expression_referent(expression=expression.func)
            == InheritanceBuiltin.SUPER
        )
