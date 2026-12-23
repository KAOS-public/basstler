"""
What a project's classes and functions are called, which arguments they take, and how the
project calls them, read from its sources without running them.
"""

from __future__ import annotations

import ast
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from functools import cache, cached_property

# %% reading an expression


def final_name(*, expression: ast.expr | None) -> str:
    """
    :param expression: Any expression.
    :return: The last name it refers to, a call's being its function's; empty when it
        refers to none.
    """
    if isinstance(expression, ast.Name):
        return expression.id
    if isinstance(expression, ast.Attribute):
        return expression.attr
    if isinstance(expression, ast.Call):
        return final_name(expression=expression.func)
    if isinstance(expression, ast.Subscript):
        return final_name(expression=expression.value)
    return ""


# %% definitions


@dataclass(frozen=True, kw_only=True)
class ParameterList:
    """
    The parameters a function takes, without the instance or class it is called on.
    """

    positional: tuple[str, ...]
    """
    The parameters that may be passed by position.
    """

    keyword_only: tuple[str, ...]
    """
    The parameters that have to be named.
    """

    takes_any_number: bool
    """
    Whether further arguments by position are collected.
    """

    @classmethod
    def from_function(
        cls, *, function: ast.FunctionDef | ast.AsyncFunctionDef, is_method: bool
    ) -> ParameterList:
        """
        :param function: The definition.
        :param is_method: Whether a class holds it.
        :return: Its parameters.
        """
        decorators = {
            final_name(expression=decorator) for decorator in function.decorator_list
        }
        names = [
            parameter.arg
            for parameter in (*function.args.posonlyargs, *function.args.args)
        ]
        return cls(
            positional=tuple(
                names[1:] if is_method and "staticmethod" not in decorators else names
            ),
            keyword_only=tuple(
                parameter.arg for parameter in function.args.kwonlyargs
            ),
            takes_any_number=function.args.vararg is not None,
        )


@dataclass(frozen=True, kw_only=True)
class ClassNames:
    """
    A class, its fields and its methods.
    """

    name: str
    """
    The class's name.
    """

    base_names: tuple[str, ...]
    """
    The last name of each of its bases.
    """

    is_dataclass: bool
    """
    Whether it is decorated as a dataclass.
    """

    is_keyword_only: bool
    """
    Whether that decorator makes every field keyword-only.
    """

    fields: tuple[str, ...]
    """
    The annotated names it would take as arguments as a dataclass, in order.
    """

    keyword_only_fields: frozenset[str]
    """
    Those of the fields that are keyword-only on their own.
    """

    methods: dict[str, ParameterList]
    """
    The parameters of each method.
    """

    @classmethod
    def from_definition(cls, *, definition: ast.ClassDef) -> ClassNames:
        """
        :param definition: The class's syntax tree.
        :return: What it is called and takes.
        """
        decorators = [
            decorator
            for decorator in definition.decorator_list
            if final_name(expression=decorator) == "dataclass"
        ]
        return cls(
            name=definition.name,
            base_names=tuple(final_name(expression=base) for base in definition.bases),
            is_dataclass=bool(decorators),
            is_keyword_only=any(
                keyword.arg == "kw_only"
                for decorator in decorators
                if isinstance(decorator, ast.Call)
                for keyword in decorator.keywords
            ),
            fields=tuple(
                cls.argument_name(statement=statement)
                for statement in definition.body
                if isinstance(statement, ast.AnnAssign)
                and isinstance(statement.target, ast.Name)
                and cls.is_argument(statement=statement)
            ),
            keyword_only_fields=frozenset(
                cls.argument_name(statement=statement)
                for statement in definition.body
                if isinstance(statement, ast.AnnAssign)
                and isinstance(statement.target, ast.Name)
                and cls.passes(
                    call=statement.value, keyword="kw_only", constant=True
                )
            ),
            methods={
                statement.name: ParameterList.from_function(
                    function=statement, is_method=True
                )
                for statement in definition.body
                if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef)
            },
        )

    @staticmethod
    def argument_name(*, statement: ast.AnnAssign) -> str:
        """
        :param statement: A class's annotated name.
        :return: What a call names it: the alias its ``Field`` gives it, if any.
        """
        return next(
            (
                keyword.value.value
                for node in ast.walk(statement)
                if isinstance(node, ast.Call)
                and final_name(expression=node.func) == "Field"
                for keyword in node.keywords
                if keyword.arg == "alias" and isinstance(keyword.value, ast.Constant)
            ),
            statement.target.id,
        )

    @classmethod
    def is_argument(cls, *, statement: ast.AnnAssign) -> bool:
        """
        :param statement: A class's annotated name.
        :return: Whether a dataclass takes it as an argument.
        """
        return final_name(
            expression=statement.annotation
        ) != "ClassVar" and not cls.passes(
            call=statement.value, keyword="init", constant=False
        )

    @staticmethod
    def passes(*, call: ast.expr | None, keyword: str, constant: bool) -> bool:
        """
        :param call: What a field is set to.
        :param keyword: The name of an argument.
        :param constant: A value of it.
        :return: Whether it is a call passing the argument that value.
        """
        return isinstance(call, ast.Call) and any(
            argument.arg == keyword
            and isinstance(argument.value, ast.Constant)
            and argument.value.value is constant
            for argument in call.keywords
        )


# %% calls


@dataclass(frozen=True, kw_only=True)
class CallHabit:
    """
    How one call names its function and passes its arguments.
    """

    receiver: str
    """
    The last name of what the function is looked up on, empty for a plain name.
    """

    function: str
    """
    The function's name.
    """

    keywords: frozenset[str]
    """
    The arguments it names.
    """

    is_positional: bool
    """
    Whether it passes an argument by position.
    """

    @classmethod
    def from_call(cls, *, call: ast.Call) -> CallHabit:
        """
        :param call: The call's syntax tree.
        :return: How it is written.
        """
        return cls(
            receiver=(
                final_name(expression=call.func.value)
                if isinstance(call.func, ast.Attribute)
                else ""
            ),
            function=final_name(expression=call.func),
            keywords=frozenset(
                keyword.arg for keyword in call.keywords if keyword.arg
            ),
            is_positional=bool(call.args),
        )


# %% a project


@dataclass(frozen=True, kw_only=True)
class ModuleNames:
    """
    The classes one module defines, the names it imports and the calls it makes.
    """

    imported_from: dict[str, str]
    """
    The dotted name of the module each name it imports comes from.
    """

    classes: tuple[ClassNames, ...]
    """
    Every class, however deeply nested.
    """

    calls: tuple[CallHabit, ...]
    """
    Every call.
    """

    @classmethod
    @cache
    def from_source(cls, source: str) -> ModuleNames:
        """
        :param source: The module's source, which has to parse.
        :return: Its names.
        """
        nodes = tuple(ast.walk(ast.parse(source)))
        return cls(
            imported_from={
                alias.asname or alias.name: node.module or ""
                for node in nodes
                if isinstance(node, ast.ImportFrom)
                for alias in node.names
            },
            classes=tuple(
                ClassNames.from_definition(definition=node)
                for node in nodes
                if isinstance(node, ast.ClassDef)
            ),
            calls=tuple(
                CallHabit.from_call(call=node)
                for node in nodes
                if isinstance(node, ast.Call)
            ),
        )


@dataclass(frozen=True, kw_only=True)
class ProjectNames:
    """
    The classes of a set of modules, found by name, and the calls they make.
    """

    modules: tuple[tuple[str, ModuleNames], ...]
    """
    The path and the names of each module, those whose definitions count first in front.
    """

    reader: ModuleNames | None = None
    """
    The module whose imports settle which of several classes a name means.
    """

    @classmethod
    def from_sources(cls, *, sources: Mapping[str, str]) -> ProjectNames:
        """
        :param sources: Each module's source, by its path.
        :return: Their names.
        """
        return cls(
            modules=tuple(
                (path, ModuleNames.from_source(source))
                for path, source in sources.items()
            )
        )

    def add_definitions(self, *, sources: Mapping[str, str]) -> ProjectNames:
        """
        :param sources: Each further module's source, by its path.
        :return: These names, and behind them the classes of the modules without the
            calls they make.
        """
        return ProjectNames(
            modules=(
                *self.modules,
                *(
                    (path, replace(ModuleNames.from_source(source), calls=()))
                    for path, source in sources.items()
                ),
            )
        )

    def read_by(self, *, source: str) -> ProjectNames:
        """
        :param source: A module's source.
        :return: These names as that module means them: a class it defines or imports
            is that one, not another of the same name.
        """
        return replace(self, reader=ModuleNames.from_source(source))

    @cached_property
    def classes_by_module(self) -> dict[tuple[str, str], ClassNames]:
        """
        Each class by the dotted name of its module and its own.
        """
        return {
            (
                path.rpartition("src/")[2].removesuffix(".py").replace("/", "."),
                each.name,
            ): each
            for path, module in reversed(self.modules)
            for each in module.classes
        }

    @cached_property
    def classes(self) -> dict[str, tuple[ClassNames, ...]]:
        """
        The classes of each name, only the one the reading module means where that is
        known.
        """
        found = defaultdict(list)
        for _, module in self.modules:
            for each in module.classes:
                found[each.name].append(each)
        meant = {}
        if self.reader is not None:
            meant = {
                name: self.classes_by_module[module, name]
                for name, module in self.reader.imported_from.items()
                if (module, name) in self.classes_by_module
            } | {
                each.name: next(
                    (
                        known
                        for known in found[each.name]
                        if known.fields == each.fields
                        and known.methods.keys() == each.methods.keys()
                    ),
                    each,
                )
                for each in self.reader.classes
            }
        return {name: tuple(classes) for name, classes in found.items()} | {
            name: (each,) for name, each in meant.items()
        }

    @cached_property
    def methods(self) -> dict[str, tuple[ParameterList, ...]]:
        """
        The parameters of every method of each name.
        """
        found = defaultdict(list)
        for _, module in self.modules:
            for each in module.classes:
                for name, parameters in each.methods.items():
                    found[name].append(parameters)
        return {name: tuple(parameters) for name, parameters in found.items()}

    @cached_property
    def positional_calls(self) -> Counter[tuple[str, str]]:
        """
        How often each receiver and function is called with an argument by position.
        """
        return Counter(
            (call.receiver, call.function)
            for _, module in self.modules
            for call in module.calls
            if call.is_positional
        )

    @cached_property
    def positionally_called(self) -> frozenset[str]:
        """
        The functions some call passes an argument by position, whatever the receiver.
        """
        return frozenset(function for _, function in self.positional_calls)

    @cached_property
    def keyword_calls(self) -> dict[tuple[str, str], tuple[frozenset[str], ...]]:
        """
        The arguments each call of a receiver and function names, of those naming any.
        """
        found = defaultdict(list)
        for _, module in self.modules:
            for call in module.calls:
                if call.keywords:
                    found[call.receiver, call.function].append(call.keywords)
        return {key: tuple(keywords) for key, keywords in found.items()}

    def agreeing(
        self, *, orders: Iterable[tuple[str, ...]], function: str, count: int
    ) -> tuple[str, ...] | None:
        """
        :param orders: The names a call may pass its arguments by position as.
        :param function: The function called.
        :param count: How many arguments the call passes by position.
        :return: The one order whose first *count* names some call of the function
            uses, or the only order when no call names an argument; ``None`` when that
            leaves several or none.
        """
        choices = {order[:count]: order for order in orders if len(order) >= count}
        used = [
            keywords
            for (_, name), calls in self.keyword_calls.items()
            if name == function
            for keywords in calls
        ]
        if used:
            choices = {
                names: order
                for names, order in choices.items()
                if any(set(names) <= keywords for keywords in used)
            }
        return next(iter(choices.values())) if len(choices) == 1 else None

    def lineage(self, *, class_name: str) -> Iterator[ClassNames]:
        """
        :param class_name: A class's name.
        :return: Every class of that name and all they inherit from, nearest first.
        """
        waiting, seen = [class_name], set()
        while waiting:
            name = waiting.pop(0)
            if name in seen:
                continue
            seen.add(name)
            for each in self.classes.get(name, ()):
                yield each
                waiting.extend(each.base_names)

    def method_of(self, *, class_name: str, method: str) -> ParameterList | None:
        """
        :param class_name: The class a method is looked up on.
        :param method: The method's name.
        :return: The parameters of the nearest definition, ``None`` without one.
        """
        return next(
            (
                each.methods[method]
                for each in self.lineage(class_name=class_name)
                if method in each.methods
            ),
            None,
        )

    def field_orders(self, *, class_name: str) -> tuple[tuple[str, ...], ...]:
        """
        :param class_name: A class's name.
        :return: For each class of the name, the fields it takes by position, inherited
            ones first, those of its last base in front.
        """
        return tuple(
            tuple(
                dict.fromkeys(
                    (
                        *(
                            name
                            for base in reversed(each.base_names)
                            for order in self.field_orders(class_name=base)[:1]
                            for name in order
                        ),
                        *(
                            name
                            for name in each.fields
                            if not each.is_keyword_only
                            and name not in each.keyword_only_fields
                        ),
                    )
                )
            )
            for each in self.classes.get(class_name, ())
        )
