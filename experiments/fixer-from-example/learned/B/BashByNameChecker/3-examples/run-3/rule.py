"""
Runs bash through ``Bash.locate`` instead of by its bare name.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator

import libcst
from libcst import matchers
from libcst.helpers import parse_template_expression
from libcst.metadata import QualifiedName, QualifiedNameProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

SUBPROCESS_RUNNERS = frozenset(
    f"subprocess.{name}" for name in ("run", "Popen", "call", "check_call", "check_output")
)
ASYNCIO_RUNNERS = frozenset(
    {"asyncio.create_subprocess_exec", "asyncio.subprocess.create_subprocess_exec"}
)

BASH_NAME = matchers.SimpleString(value="'bash'") | matchers.SimpleString(value='"bash"')
BASH_ELEMENTS = [matchers.Element(value=BASH_NAME), matchers.ZeroOrMore()]
BASH_LIST = matchers.List(elements=BASH_ELEMENTS)
BASH_COMMAND = BASH_LIST | matchers.Tuple(elements=BASH_ELEMENTS)
NONE = matchers.Name("None")


def call_of(functions: Collection[str]) -> matchers.Call:
    """
    :return: A matcher of the calls of the imported *functions*.
    """

    def names_one(names: Collection[QualifiedName]) -> bool:
        return bool(names) and all(name.name in functions for name in names)

    return matchers.Call(func=matchers.MatchMetadataIfTrue(QualifiedNameProvider, names_one))


def command_of(call: libcst.Call) -> libcst.BaseExpression | None:
    """
    :return: The command that *call* of a subprocess function runs, if it is written out.
    """
    for position, argument in enumerate(call.args):
        is_first = position == 0 and argument.keyword is None and not argument.star
        if is_first or matchers.matches(argument, matchers.Arg(keyword=matchers.Name("args"))):
            return argument.value
    return None


def is_dotted_name(expression: libcst.BaseExpression) -> bool:
    """
    :return: Whether *expression* is a name or attributes of one, so it can be repeated.
    """
    while isinstance(expression, libcst.Attribute):
        expression = expression.value
    return isinstance(expression, libcst.Name)


def may_be_none(expression: libcst.BaseExpression, module: libcst.Module) -> bool:
    """
    :return: Whether *expression* is named like a parameter of *module* that allows None.
    """
    if not isinstance(expression, libcst.Name):
        return False
    parameters = matchers.findall(
        module, matchers.Param(name=matchers.Name(expression.value))
    )
    return any(
        matchers.matches(parameter, matchers.Param(default=NONE))
        or (
            parameter.annotation is not None
            and matchers.findall(parameter.annotation, NONE | matchers.Name("Optional"))
        )
        for parameter in parameters
    )


class LocateBash(MatcherRule):
    """
    A subprocess call that runs ``["bash", ...]`` runs the bash located in the environment of
    the call: the one it passes as ``env``, otherwise the environment of the process.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        tree = module.module
        defines_bash = bool(
            matchers.findall(tree, matchers.ClassDef(name=matchers.Name("Bash")))
        )
        run_directly = set()
        for call in matchers.findall(
            tree, call_of(SUBPROCESS_RUNNERS), metadata_resolver=module.metadata
        ):
            command = command_of(call)
            if command is None or not matchers.matches(command, BASH_COMMAND):
                continue
            run_directly.add(command)
            if defines_bash:
                yield RefusedNode(node=command, reason="the module defines Bash itself")
            else:
                yield self.correction(call, command, tree)

        for bash_list in matchers.findall(tree, BASH_LIST):
            if bash_list not in run_directly:
                yield RefusedNode(
                    node=bash_list,
                    reason="not directly the command of a subprocess call, "
                    "so its environment is unknown",
                )

        for call in matchers.findall(
            tree, call_of(ASYNCIO_RUNNERS), metadata_resolver=module.metadata
        ):
            if call.args and matchers.matches(call.args[0], matchers.Arg(value=BASH_NAME)):
                yield RefusedNode(node=call, reason="bash is run by asyncio, not subprocess")

    def correction(
        self,
        call: libcst.Call,
        command: libcst.List | libcst.Tuple,
        tree: libcst.Module,
    ) -> RewrittenNode | RefusedNode:
        """
        :return: The correction of *command*, which *call* runs, or why there is none.
        """
        keywords = {
            argument.keyword.value: argument.value
            for argument in call.args
            if argument.keyword is not None
        }
        if any(argument.star for argument in call.args):
            return RefusedNode(node=command, reason="unpacked arguments may hold env")
        if len(call.args) - len(keywords) > 1:
            return RefusedNode(node=command, reason="env may be passed by position")
        if "executable" in keywords or not matchers.matches(
            keywords.get("shell", libcst.Name("False")), matchers.Name("False")
        ):
            return RefusedNode(node=command, reason="shell or executable changes what is run")
        if matchers.findall(command, matchers.Comment()):
            return RefusedNode(node=command, reason="the command contains comments")

        imports = ("from basstler.bash import Bash",)
        environment = keywords.get("env")
        if environment is None or matchers.matches(environment, NONE):
            environment = libcst.parse_expression("os.environ")
            imports = ("import os", *imports)
            kind = "environment of the process"
        elif not is_dotted_name(environment):
            return RefusedNode(node=command, reason="env is an expression, not a name to repeat")
        elif may_be_none(environment, tree):
            return RefusedNode(node=command, reason="env may be None")
        else:
            kind = "environment passed to the call"

        located = libcst.ensure_type(
            parse_template_expression(
                "Bash.locate(environment={environment}).command()",
                environment=environment.deep_clone(),
            ),
            libcst.Call,
        )
        arguments = [
            libcst.Arg(
                value=element.value,
                star="*" if isinstance(element, libcst.StarredElement) else "",
            )
            for element in command.elements[1:]
        ]
        return RewrittenNode(
            node=command,
            replacement=located.with_changes(args=arguments),
            imports=imports,
            kind=kind,
        )


RULE = LocateBash()
