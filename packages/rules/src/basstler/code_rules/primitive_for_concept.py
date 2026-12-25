"""
Finds values that are plain text though they are named after a concept their project has
a class for.
"""

from __future__ import annotations

import inspect
import json
import sys
import typing
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import override

import libcst
from libcst import matchers
from libcst.helpers import get_full_name_for_node
from libcst.metadata import (
    ParentNodeProvider,
    QualifiedName,
    QualifiedNameProvider,
    QualifiedNameSource,
)
from pydantic import AliasPath, ConfigDict

from basstler.class_property import classproperty
from basstler.code_modification.positions import PositionedModule
from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.docstring_presence import ImportedModule
from basstler.code_rules.locations import CodeRulesProjectLocation
from basstler.code_rules.syntax_tree_checker import SyntaxTreeChecker
from basstler.code_rules.word_for_tests import WordForTests
from basstler.json_model import ValidatedJSONModel
from basstler.playbook.playbook import PlaybookFile
from basstler.text_file import TextFile

# %% the list


@dataclass(frozen=True, kw_only=True)
class ConceptClass:
    """
    The class a project has for one concept.
    """

    import_path: str
    """
    The dotted name of the module defining the class, then the class's own name.
    """

    @property
    def module_name(self) -> str:
        """
        The dotted name of the module defining the class.
        """
        return self.import_path.rpartition(".")[0]

    @property
    def class_name(self) -> str:
        """
        The class's own name.
        """
        return self.import_path.rpartition(".")[2]

    def is_defined_in(self, *, path: Path) -> bool:
        """
        :param path: A Python file.
        :return: Whether it is the file of the class's module.
        """
        module_file = path.resolve().with_suffix("")
        if module_file.name == "__init__":
            module_file = module_file.parent
        parts = tuple(self.module_name.split("."))
        if module_file.parts[-len(parts) :] != parts:
            return False
        return not (module_file.parents[len(parts) - 1] / "__init__.py").is_file()

    def is_among(self, *, classes: Iterable[type]) -> bool:
        """
        :param classes: Imported classes.
        :return: Whether the class is one of them.
        """
        for each in classes:
            module = sys.modules.get(each.__module__)
            file = None if module is None else vars(module).get("__file__")
            if (
                each.__qualname__ == self.class_name
                and file is not None
                and self.is_defined_in(path=Path(file))
            ):
                return True
        return False

    def is_referred_to_by(self, *, name: QualifiedName, path: Path) -> bool:
        """
        :param name: What a name in a file refers to.
        :param path: The file.
        :return: Whether that is the class, imported by its full or a relative module
            name, or defined in the file.
        """
        if name.source is QualifiedNameSource.LOCAL:
            return name.name == self.class_name and self.is_defined_in(path=path)
        if name.name.startswith("."):
            relative = name.name.lstrip(".")
            package = path.resolve().parents[len(name.name) - len(relative) - 1]
            module_name, _, class_name = relative.rpartition(".")
            return class_name == self.class_name and self.is_defined_in(
                path=package.joinpath(*module_name.split("."))
            )
        return name.name == self.import_path


class ConceptList(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    The classes a project has for the concepts its values are named after.
    """

    concepts: dict[str, str]
    """
    The import path of each concept's class, by the name a value of the concept has.
    """

    @classmethod
    def from_file(cls, *, path: Path) -> ConceptList:
        """
        :param path: A JSON file holding a list.
        :return: The list.
        """
        return cls.from_json(data=json.loads(TextFile(path=path).read()))


# %% an annotated value

PROPERTY_DECORATORS = frozenset(
    each.__name__ for each in (property, cached_property, classproperty)
)
"""
The names of the decorators that make a method the value of a property.
"""

TYPE_WRAPPERS = ("Optional", "Annotated", "Final", "InitVar")
"""
The generic types whose first argument is the type of the value itself.
"""


@dataclass(frozen=True, kw_only=True)
class AnnotatedValue:
    """
    A field, parameter or property of a module, with its type as written.
    """

    name: libcst.Name
    """
    Where the value is named.
    """

    annotation: libcst.BaseExpression
    """
    Its type, as written.
    """

    definitions: tuple[libcst.ClassDef | libcst.FunctionDef, ...]
    """
    The classes and functions around the field, or around the parameter's function,
    outermost first.
    """

    function: libcst.FunctionDef | None = None
    """
    The function it is a parameter of, or the property it is the value of.
    """

    assigned: libcst.BaseExpression | None = None
    """
    What a field is given where it is declared.
    """

    @property
    def is_parameter(self) -> bool:
        """
        Whether it is a parameter.
        """
        return self.function is not None and self.function.name is not self.name

    @property
    def enclosing_class(self) -> libcst.ClassDef | None:
        """
        The class whose body declares it or its function.
        """
        innermost = self.definitions[-1] if self.definitions else None
        return innermost if isinstance(innermost, libcst.ClassDef) else None

    @property
    def class_names(self) -> tuple[str, ...] | None:
        """
        The names of that class and those enclosing it; none inside a function.
        """
        if any(isinstance(each, libcst.FunctionDef) for each in self.definitions):
            return None
        return tuple(each.name.value for each in self.definitions)

    @classmethod
    def all_in(cls, *, module: PositionedModule) -> Iterator[AnnotatedValue]:
        """
        :param module: A module.
        :return: Its annotated parameters, properties and fields of classes.
        """
        parents = module.metadata.resolve(ParentNodeProvider)

        def around(node: libcst.CSTNode) -> tuple[libcst.CSTNode, ...]:
            """
            :return: The classes and functions around *node*, outermost first.
            """
            found = []
            while node in parents:
                node = parents[node]
                if isinstance(node, libcst.ClassDef | libcst.FunctionDef):
                    found.insert(0, node)
            return tuple(found)

        for node in module.positions:
            if isinstance(node, libcst.AnnAssign):
                value = cls(
                    name=node.target,
                    annotation=node.annotation.annotation,
                    definitions=around(node),
                    assigned=node.value,
                )
                if value.enclosing_class and isinstance(node.target, libcst.Name):
                    yield value
                elif matchers.matches(
                    node.target, matchers.Attribute(value=matchers.Name("self"))
                ):
                    yield cls(
                        name=node.target.attr,
                        annotation=node.annotation.annotation,
                        definitions=around(node)[:-1],
                        assigned=node.value,
                    )
            if not isinstance(node, libcst.FunctionDef):
                continue
            for parameter in matchers.findall(node.params, matchers.Param()):
                if parameter.annotation is not None and not parameter.star:
                    yield cls(
                        name=parameter.name,
                        annotation=parameter.annotation.annotation,
                        definitions=around(node),
                        function=node,
                    )
            is_property = any(
                (get_full_name_for_node(each.decorator) or "").rpartition(".")[2]
                in PROPERTY_DECORATORS
                for each in node.decorators
            )
            if is_property and node.returns is not None:
                yield cls(
                    name=node.name,
                    annotation=node.returns.annotation,
                    definitions=around(node),
                    function=node,
                )

    @property
    def is_plain_text(self) -> bool:
        """
        Whether its type is ``str``, alone, optional or annotated, quoted or not.

        A bare ``Final`` takes the type of what is assigned.
        """
        if matchers.matches(self.annotation, matchers.Name("Final")):
            return isinstance(self.assigned, libcst.SimpleString)
        return self.is_text_type(expression=self.annotation)

    @classmethod
    def is_text_type(cls, *, expression: libcst.BaseExpression) -> bool:
        """
        :param expression: A type as written.
        :return: Whether it is ``str``, possibly with ``None``.
        """
        if isinstance(expression, libcst.SimpleString):
            return cls.is_text_type(
                expression=libcst.parse_expression(expression.evaluated_value)
            )
        if isinstance(expression, libcst.BinaryOperation):
            sides = (expression.left, expression.right)
            return any(
                matchers.matches(side, matchers.Name("None"))
                and cls.is_text_type(expression=other)
                for side, other in (sides, sides[::-1])
            )
        if isinstance(expression, libcst.Subscript):
            wrapper = (get_full_name_for_node(expression.value) or "").rpartition(".")
            arguments = [element.slice.value for element in expression.slice]
            if wrapper[2] == "Union":
                texts = [
                    argument
                    for argument in arguments
                    if not matchers.matches(argument, matchers.Name("None"))
                ]
                return all(cls.is_text_type(expression=each) for each in texts)
            return wrapper[2] in TYPE_WRAPPERS and cls.is_text_type(
                expression=arguments[0]
            )
        return matchers.matches(expression, matchers.Name(str.__name__))


# %% the check


@dataclass(frozen=True, kw_only=True)
class PrimitiveForConceptChecker(SyntaxTreeChecker):
    """
    Finds the fields, parameters and properties outside the tests that are plain text,
    though their repository lists a class for the concept they are named after.
    """

    @override
    def violations_of_module(
        self, *, path: Path, module: PositionedModule
    ) -> Iterator[CodeRuleViolation]:
        root = PlaybookFile.repository_root_above(directory=path.parent)
        if root is None:
            return
        list_file = root / CodeRulesProjectLocation.CONCEPTS
        if not list_file.is_file() or WordForTests.appears_in(
            path=(path.parent.resolve() / path.name).relative_to(root)
        ):
            return
        concepts = ConceptList.from_file(path=list_file).concepts
        imported = ImportedModule(path=path)
        for value in AnnotatedValue.all_in(module=module):
            name = value.name.value
            if name not in concepts or not value.is_plain_text:
                continue
            concept = ConceptClass(import_path=concepts[name])
            if self.is_declared_elsewhere(
                value=value, imported=imported
            ) or self.is_made_into_the_class(
                value=value,
                concept=concept,
                module=module,
                imported=imported,
            ):
                continue
            line = module.positions[value.name].start.line
            yield CodeRuleViolation(
                path=path,
                first_line=line,
                last_line=line,
                description=f"`{name}` is a `str`, though the project has "
                f"`{concept.class_name}` of `{concept.module_name}` for it; take one, "
                "or name which text it holds, as `branch_name` does",
            )

    def is_declared_elsewhere(
        self, *, value: AnnotatedValue, imported: ImportedModule
    ) -> bool:
        """
        :param value: A value of the module.
        :param imported: The module as Python imports it.
        :return: Whether the value's name and type are not the module's to choose: an
            override, a member a base class declares or a payload's key; also true
            where the class has bases and cannot be imported.
        """
        if value.function is not None and any(
            (get_full_name_for_node(each.decorator) or "").endswith(override.__name__)
            for each in value.function.decorators
        ):
            return True
        if value.enclosing_class is None:
            return False
        definition = imported.class_named(scope=value.class_names)
        if definition is None:
            return bool(value.enclosing_class.bases)
        bases = [base for base in definition.__mro__[1:] if base is not object]
        if value.is_parameter:
            methods = (
                inspect.unwrap(vars(base).get(value.function.name.value))
                for base in bases
            )
            return any(
                inspect.isfunction(method)
                and value.name.value in inspect.signature(method).parameters
                for method in methods
            )
        return self.is_payload_key(value=value, definition=definition) or any(
            value.name.value in inspect.get_annotations(base)
            or (
                value.name.value in vars(base)
                and (
                    isinstance(
                        vars(base)[value.name.value], cached_property | classproperty
                    )
                    or not inspect.isroutine(vars(base)[value.name.value])
                )
            )
            for base in bases
        )

    @staticmethod
    def is_payload_key(*, value: AnnotatedValue, definition: type) -> bool:
        """
        :param value: A field or property of a class.
        :param definition: The class.
        :return: Whether it is a key of a typed dictionary, or a field of a pydantic
            model spelled as the key it reads.
        """
        if typing.is_typeddict(definition):
            return True
        declared = vars(definition).get("__pydantic_fields__", {})
        payload_field = declared.get(value.name.value)
        return payload_field is not None and payload_field.validation_alias in (
            None,
            value.name.value,
            AliasPath(value.name.value),
        )

    @staticmethod
    def is_made_into_the_class(
        *,
        value: AnnotatedValue,
        concept: ConceptClass,
        module: PositionedModule,
        imported: ImportedModule,
    ) -> bool:
        """
        :return: Whether the text is what an object of the concept's class is made
            from: it belongs to that class or a subclass, or is a parameter handed to
            the constructor, or to a method of the class by a function returning one.
        """
        if value.enclosing_class is not None:
            definition = imported.class_named(scope=value.class_names)
            if definition is not None and concept.is_among(classes=definition.__mro__):
                return True
        if not value.is_parameter:
            return False
        refers = matchers.MatchMetadataIfTrue(
            QualifiedNameProvider,
            lambda names: any(
                concept.is_referred_to_by(name=name, path=imported.path)
                for name in names
            ),
        )
        the_class = matchers.OneOf(
            matchers.Name(metadata=refers), matchers.Attribute(metadata=refers)
        )
        making = matchers.Call(func=the_class | matchers.Subscript(value=the_class))
        returns = value.function.returns
        if returns is not None and matchers.findall(
            returns, the_class, metadata_resolver=module.metadata
        ):
            making |= matchers.Call(func=matchers.Attribute(value=the_class))
        parameter = matchers.Name(value.name.value)
        return any(
            matchers.matches(call, making, metadata_resolver=module.metadata)
            for call in matchers.findall(value.function.body, matchers.Call())
            if any(matchers.findall(argument, parameter) for argument in call.args)
        )
