"""
Finds values that are plain text though their project has a class for what their name
says.
"""

from __future__ import annotations

import inspect
import json
import typing
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import override

import libcst
from libcst import matchers
from libcst.helpers import get_full_name_for_node
from libcst.metadata import ParentNodeProvider
from pydantic import ConfigDict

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

    def is_among(self, *, classes: Iterable[type]) -> bool:
        """
        :param classes: Imported classes, whose modules may be named from a directory
            inside their package.
        :return: Whether the class is one of them.
        """
        return any(
            f".{self.import_path}".endswith(f".{each.__module__}.{each.__qualname__}")
            for each in classes
        )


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
                )
                if value.enclosing_class and isinstance(node.target, libcst.Name):
                    yield value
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
                matchers.matches(each.decorator, matchers.Name(property.__name__))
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
        """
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
            return wrapper[2] in ("Optional", "Annotated") and cls.is_text_type(
                expression=expression.slice[0].slice.value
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
            if self.is_dictated_elsewhere(
                value=value, imported=imported
            ) or self.is_made_into_the_class(
                value=value, concept=concept, imported=imported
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

    def is_dictated_elsewhere(
        self, *, value: AnnotatedValue, imported: ImportedModule
    ) -> bool:
        """
        :param value: A value of the module.
        :param imported: The module as Python imports it.
        :return: Whether the value's name and type are not the module's to choose: an
            override, a member a base class declares or a payload's key; also true
            where the class has bases and cannot be looked up.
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
            value.name.value in vars(base)
            or value.name.value in inspect.get_annotations(base)
            for base in bases
        )

    @staticmethod
    def is_payload_key(*, value: AnnotatedValue, definition: type) -> bool:
        """
        :param value: A field or property of a class.
        :param definition: The class.
        :return: Whether it is a key of a typed dictionary, or a field of a pydantic
            model spelled as the key it reads, having no alias.
        """
        if typing.is_typeddict(definition):
            return True
        declared = vars(definition).get("__pydantic_fields__", {})
        payload_field = declared.get(value.name.value)
        return payload_field is not None and payload_field.validation_alias is None

    @staticmethod
    def is_made_into_the_class(
        *, value: AnnotatedValue, concept: ConceptClass, imported: ImportedModule
    ) -> bool:
        """
        :return: Whether the text is what an object of the concept's class is made
            from: a value of that class or a subclass, or a parameter its function
            hands to the class.
        """
        if value.enclosing_class is not None:
            definition = imported.class_named(scope=value.class_names)
            if definition is not None and concept.is_among(classes=definition.__mro__):
                return True
        if not value.is_parameter:
            return False
        handed_over = matchers.Arg(value=matchers.Name(value.name.value))
        return any(
            concept.class_name in (get_full_name_for_node(call.func) or "").split(".")
            and any(matchers.matches(argument, handed_over) for argument in call.args)
            for call in matchers.findall(value.function.body, matchers.Call())
        )
