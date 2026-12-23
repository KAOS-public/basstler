"""
Renames methods and functions as one commit of the default branch did, reading the names
from that commit.
"""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import cached_property
from typing import override

import libcst
from project_names import ProjectNames
from python_edit import ScopedEdit

from basstler.code_modification.syntax import ExpressionSyntax

# %% what was renamed


@dataclass(frozen=True, kw_only=True)
class NamedDefinition:
    """
    A class or function, and the class or function directly around it.
    """

    owner: str
    """
    The name of the definition around it, empty at a module's top level.
    """

    name: str
    """
    Its own name.
    """

    @classmethod
    def in_module(cls, *, source: str) -> tuple[NamedDefinition, ...]:
        """
        :param source: A module's source.
        :return: Every definition in it, in order.
        """
        return tuple(cls._inside(node=ast.parse(source), owner=""))

    @classmethod
    def _inside(cls, *, node: ast.AST, owner: str) -> Iterator[NamedDefinition]:
        """
        :param node: A part of the module.
        :param owner: The definition it is directly in.
        :return: Every definition below it, in order.
        """
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
                yield cls(owner=owner, name=child.name)
                yield from cls._inside(node=child, owner=child.name)
            else:
                yield from cls._inside(node=child, owner=owner)


@dataclass(frozen=True, kw_only=True)
class Renames:
    """
    The definitions a commit gave another name.
    """

    new_names: dict[NamedDefinition, str]
    """
    The new name of each definition renamed.
    """

    @classmethod
    def between(cls, *, versions: Iterable[tuple[str, str]]) -> Renames:
        """
        :param versions: Each changed module's source before and after the commit.
        :return: What was renamed in the modules that still define as much as before.
        """
        new_names = {}
        for before, after in versions:
            old = NamedDefinition.in_module(source=before)
            new = NamedDefinition.in_module(source=after)
            if len(old) != len(new):
                continue
            new_names.update(
                {
                    earlier: later.name
                    for earlier, later in zip(old, new, strict=True)
                    if earlier.name != later.name
                }
            )
        return cls(new_names=new_names)

    @cached_property
    def by_name(self) -> dict[str, dict[str, str]]:
        """
        The new name by owner, of each old name.
        """
        found = defaultdict(dict)
        for definition, new_name in self.new_names.items():
            found[definition.name][definition.owner] = new_name
        return dict(found)


# %% the edit


@dataclass(kw_only=True, eq=False)
class RenamedDefinitions(ScopedEdit):
    """
    Uses the new names in one module.
    """

    renames: Renames
    """
    What was renamed.
    """

    original: ProjectNames
    """
    The project before the rewrite.
    """

    undecided: list[str] = field(default_factory=list)
    """
    The uses left as they were for want of a certain answer.
    """

    def new_name(self, *, name: str, class_name: str) -> str | None:
        """
        :param name: A name.
        :param class_name: The class it is looked up on, empty when that is unknown.
        :return: Its new name, ``None`` when it was not renamed there.
        """
        choices = self.renames.by_name.get(name, {})
        return next(
            (
                choices[each.name]
                for each in self.original.lineage(class_name=class_name)
                if each.name in choices
            ),
            None,
        )

    @override
    def leave_FunctionDef(
        self, original_node: libcst.FunctionDef, updated_node: libcst.FunctionDef
    ) -> libcst.FunctionDef:
        """
        Give a method its new name.
        """
        super().leave_FunctionDef(original_node, updated_node)
        if not self.is_directly_in_class:
            return updated_node
        name = self.new_name(name=original_node.name.value, class_name=self.class_name)
        return (
            updated_node.with_changes(name=libcst.Name(name)) if name else updated_node
        )

    @override
    def leave_Attribute(
        self, original_node: libcst.Attribute, updated_node: libcst.Attribute
    ) -> libcst.Attribute:
        """
        Use the new name of a method looked up on something.
        """
        name = original_node.attr.value
        choices = self.renames.by_name.get(name)
        if not choices:
            return updated_node
        owner = self.owner_name(receiver=original_node.value)
        found = self.new_name(name=name, class_name=owner)
        if found is None and not (owner and self.defines(owner=owner, name=name)):
            found = self.only_choice(name=name, choices=choices)
            if found is None:
                self.undecided.append(libcst.Module([]).code_for_node(original_node))
        return (
            updated_node.with_changes(attr=libcst.Name(found))
            if found
            else updated_node
        )

    def defines(self, *, owner: str, name: str) -> bool:
        """
        :param owner: A class.
        :param name: A method's name.
        :return: Whether the class has a method of the name that was not renamed.
        """
        return self.original.method_of(class_name=owner, method=name) is not None

    def only_choice(self, *, name: str, choices: dict[str, str]) -> str | None:
        """
        :param name: A method's old name.
        :param choices: Its new name, by the class defining it.
        :return: The new name, if every definition of the old one was given the same.
        """
        owners = {
            each.name
            for classes in self.original.classes.values()
            for each in classes
            if name in each.methods
        }
        if len(set(choices.values())) > 1 or any(
            self.new_name(name=name, class_name=owner) is None for owner in owners
        ):
            return None
        return next(iter(choices.values()))

    @override
    def leave_Name(
        self, original_node: libcst.Name, updated_node: libcst.Name
    ) -> libcst.Name:
        """
        Use the new name of a function.
        """
        found = self.renames.by_name.get(original_node.value, {}).get("")
        return updated_node.with_changes(value=found) if found else updated_node

    @override
    def leave_SimpleString(
        self, original_node: libcst.SimpleString, updated_node: libcst.SimpleString
    ) -> libcst.SimpleString:
        """
        Use the new name of a function a string names, as a patch does.
        """
        text = ExpressionSyntax(expression=original_node).literal_text
        found = self.renames.by_name.get(text or "", {}).get("")
        return (
            updated_node.with_changes(
                value=f"{original_node.quote}{found}{original_node.quote}"
            )
            if found
            else updated_node
        )
