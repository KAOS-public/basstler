"""
Makes dataclasses and methods keyword-only, and names the arguments of every call of
them, as a commit of the default branch did.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field, replace
from typing import override

import libcst
from project_names import ParameterList, ProjectNames
from python_edit import ScopedEdit

from basstler.code_modification.syntax import (
    CallSyntax,
    ConstantName,
    ExpressionSyntax,
)

KEYWORD_ONLY = "kw_only"
"""
The argument that makes a dataclass's fields keyword-only.
"""

CONVERTED_DECORATORS = frozenset(
    {
        "abstractmethod",
        "cache",
        "classmethod",
        "contextmanager",
        "override",
        "staticmethod",
    }
)
"""
The decorators that call a method the way its own callers do; any other may pass its
arguments by position.
"""

# %% the definitions


@dataclass(kw_only=True, eq=False)
class KeywordOnlyDefinitions(ScopedEdit):
    """
    Makes the dataclasses and methods of a module keyword-only.
    """

    rewritten: ProjectNames
    """
    The project after the rewrite, whose definitions keep the form they have there.
    """

    @override
    def leave_Decorator(
        self, original_node: libcst.Decorator, updated_node: libcst.Decorator
    ) -> libcst.Decorator:
        """
        Make a dataclass decorator pass ``kw_only``.
        """
        expression = updated_node.decorator
        if ExpressionSyntax(expression=expression).final_name != "dataclass" and not (
            isinstance(expression, libcst.Call)
            and ExpressionSyntax(expression=expression.func).final_name == "dataclass"
        ):
            return updated_node
        known = self.rewritten.classes.get(self.class_name, ())
        if known and not known[0].is_keyword_only:
            return updated_node
        call = (
            expression
            if isinstance(expression, libcst.Call)
            else libcst.Call(func=expression)
        )
        if any(
            argument.keyword and argument.keyword.value == KEYWORD_ONLY
            for argument in call.args
        ):
            return updated_node
        return updated_node.with_changes(
            decorator=CallSyntax(call=call).append_argument(
                argument=CallSyntax.keyword_argument(
                    keyword=KEYWORD_ONLY, value=libcst.Name(ConstantName.TRUE)
                )
            )
        )

    @override
    def leave_FunctionDef(
        self, original_node: libcst.FunctionDef, updated_node: libcst.FunctionDef
    ) -> libcst.FunctionDef:
        """
        Make the parameters of a method keyword-only.
        """
        super().leave_FunctionDef(original_node, updated_node)
        if not self.is_directly_in_class or not self.is_converted(method=original_node):
            return updated_node
        parameters = updated_node.params
        kept = 0 if "staticmethod" in self.decorator_names(method=original_node) else 1
        moved = parameters.params[kept:]
        if not moved:
            return updated_node
        return updated_node.with_changes(
            params=parameters.with_changes(
                params=parameters.params[:kept],
                star_arg=(
                    parameters.star_arg
                    if isinstance(parameters.star_arg, libcst.Param)
                    else libcst.ParamStar()
                ),
                kwonly_params=(*moved, *parameters.kwonly_params),
            )
        )

    @staticmethod
    def decorator_names(*, method: libcst.FunctionDef) -> frozenset[str]:
        """
        :param method: A method.
        :return: The last name of each of its decorators.
        """
        return frozenset(
            ExpressionSyntax(
                expression=(
                    decorator.decorator.func
                    if isinstance(decorator.decorator, libcst.Call)
                    else decorator.decorator
                )
            ).final_name
            or ""
            for decorator in method.decorators
        )

    def is_converted(self, *, method: libcst.FunctionDef) -> bool:
        """
        :param method: A method of the current class.
        :return: Whether it takes no argument by position after the rewrite.
        """
        name = method.name.value
        for each in self.rewritten.classes.get(self.class_name, ()):
            if name in each.methods:
                return not each.methods[name].positional
        if name.startswith("__") or isinstance(method.params.star_arg, libcst.Param):
            return False
        namesakes = self.rewritten.methods.get(name, ())
        if namesakes and all(parameters.positional for parameters in namesakes):
            return False
        return self.decorator_names(method=method) <= CONVERTED_DECORATORS


# %% the calls


@dataclass(frozen=True, kw_only=True)
class UndecidedCall:
    """
    A call the project's own names do not settle, left as it was written.
    """

    function: str
    """
    The function as the call names it.
    """

    arguments: str
    """
    The arguments as written.
    """


@dataclass(kw_only=True, eq=False)
class KeywordCalls(ScopedEdit):
    """
    Names the arguments a module passes by position to what takes keywords only.
    """

    original: ProjectNames
    """
    The project before the rewrite, which tells the order of the arguments.
    """

    rewritten: ProjectNames
    """
    The project after it: its calls, and the definitions the edited module has by then.
    """

    undecided: list[UndecidedCall] = field(default_factory=list)
    """
    The calls left as they were for want of a certain answer.
    """

    @override
    def leave_Call(
        self, original_node: libcst.Call, updated_node: libcst.Call
    ) -> libcst.Call:
        """
        Name the arguments of the call that are passed by position.
        """
        leading = len(
            tuple(
                itertools.takewhile(
                    lambda argument: argument.keyword is None and not argument.star,
                    updated_node.args,
                )
            )
        )
        if not leading:
            return updated_node
        parameters = self.parameters_of(call=original_node, count=leading)
        if parameters is None:
            return updated_node
        names = parameters.keyword_only[:leading]
        named = [
            self.named_argument(keyword=keyword, argument=argument)
            for keyword, argument in zip(names, updated_node.args, strict=False)
        ]
        rest = updated_node.args[len(names) :]
        if not parameters.takes_any_number:
            if any(not argument.keyword and argument.star != "**" for argument in rest):
                self.leave_undecided(call=original_node)
                return updated_node
            return updated_node.with_changes(args=[*named, *rest])
        return updated_node.with_changes(
            args=[
                argument.with_changes(comma=libcst.MaybeSentinel.DEFAULT)
                for argument in (*rest, *named)
            ]
        )

    @staticmethod
    def named_argument(*, keyword: str, argument: libcst.Arg) -> libcst.Arg:
        """
        :param keyword: The parameter's name.
        :param argument: The argument passed by position.
        :return: The argument passed by name, with its comma and the space around it.
        """
        value = argument.value
        if isinstance(value, libcst.GeneratorExp | libcst.NamedExpr) and not value.lpar:
            value = value.with_changes(
                lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()]
            )
        named = CallSyntax.keyword_argument(keyword=keyword, value=value)
        return argument.with_changes(
            keyword=named.keyword, equal=named.equal, value=value
        )

    def parameters_of(self, *, call: libcst.Call, count: int) -> ParameterList | None:
        """
        :param call: A call passing arguments by position.
        :param count: How many it passes so before any it unpacks.
        :return: The names of what it passes by position, as keyword-only parameters;
            ``None`` when it may go on passing them so, or when that is undecided.
        """
        name = ExpressionSyntax(expression=call.func).final_name or ""
        if name == "cls" and isinstance(call.func, libcst.Name):
            name = self.class_name
        if isinstance(call.func, libcst.Attribute):
            owner = ExpressionSyntax(expression=call.func.value).final_name
            if f"{owner}.{name}" in self.rewritten.classes:
                name = f"{owner}.{name}"
        if name in self.rewritten.classes:
            return self.constructor_of(call=call, class_name=name, count=count)
        if not isinstance(call.func, libcst.Attribute):
            return None
        owner = self.owner_name(receiver=call.func.value)
        found = (
            self.rewritten.method_of(class_name=owner, method=name) if owner else None
        ) or self.namesake(call=call, name=name, count=count)
        if found is None or found.positional:
            return None
        if not found.takes_any_number:
            return found if len(found.keyword_only) >= count else None
        names = self.rewritten.agreeing(
            orders=(
                each.positional
                for each in self.original.methods.get(name, ())
                if each.takes_any_number
                and set(each.positional) <= set(found.keyword_only)
            ),
            function=name,
            count=0,
        )
        return replace(found, keyword_only=names or ())

    def constructor_of(
        self, *, call: libcst.Call, class_name: str, count: int
    ) -> ParameterList | None:
        """
        :param call: The call building an instance.
        :param class_name: The class, one of the project's.
        :param count: How many arguments the call passes by position.
        :return: The arguments its instances are built from, ``None`` when it takes
            them by position or that is undecided.
        """
        for each in self.rewritten.lineage(class_name=class_name):
            if "__init__" in each.methods:
                return (
                    None
                    if each.methods["__init__"].positional
                    else each.methods["__init__"]
                )
            if each.is_dataclass:
                break
        is_keyword_only = self.rewritten.classes[class_name][0].is_keyword_only or (
            class_name not in self.rewritten.positionally_called
            and bool(self.rewritten.keyword_calls.get(("", class_name)))
        )
        orders = self.original.field_orders(class_name=class_name)
        if not is_keyword_only or not any(orders):
            return None
        fields = {
            name
            for each in self.rewritten.lineage(class_name=class_name)
            for name in each.fields
        }
        names = (
            orders[0]
            if len(orders) == 1 and fields.issuperset(orders[0][:count])
            else self.rewritten.agreeing(
                orders=orders, function=class_name, count=count
            )
        )
        if names is None:
            self.leave_undecided(call=call)
            return None
        return ParameterList(positional=(), keyword_only=names, takes_any_number=False)

    def namesake(
        self, *, call: libcst.Call, name: str, count: int
    ) -> ParameterList | None:
        """
        Judge a method by its name alone, because what it is called on is not plain.

        :param call: The call.
        :param name: The method's name.
        :param count: How many arguments the call passes by position.
        :return: The parameters all methods of the name agree on, if the rewritten
            project never passes it an argument by position; otherwise what it names
            when calling it on the same receiver.
        """
        choices = {
            each.keyword_only[:count]: each
            for each in self.rewritten.methods.get(name, ())
            if not each.positional
            and (len(each.keyword_only) >= count or each.takes_any_number)
        }
        if not choices:
            return None
        value = call.func.value
        habit = (
            ExpressionSyntax(
                expression=value.func if isinstance(value, libcst.Call) else value
            ).final_name
            or "",
            name,
        )
        used = self.rewritten.keyword_calls.get(habit, ())
        if self.rewritten.positional_calls[habit]:
            choices = {
                names: each
                for names, each in choices.items()
                if each.takes_any_number
                and any(set(names) <= keywords for keywords in used)
            }
            return next(iter(choices.values())) if len(choices) == 1 else None
        if used:
            choices = {
                names: each
                for names, each in choices.items()
                if any(set(names) <= keywords for keywords in used)
            }
        elif name in self.rewritten.positionally_called:
            choices = {}
        if len(choices) == 1:
            return next(iter(choices.values()))
        self.leave_undecided(call=call)
        return None

    def leave_undecided(self, *, call: libcst.Call) -> None:
        """
        Remember a call nothing certain can be said about.

        :param call: The call.
        """
        module = libcst.Module([])
        self.undecided.append(
            UndecidedCall(
                function=module.code_for_node(call.func),
                arguments=", ".join(
                    f"{argument.star}{module.code_for_node(argument.value)}"
                    for argument in call.args
                ),
            )
        )
