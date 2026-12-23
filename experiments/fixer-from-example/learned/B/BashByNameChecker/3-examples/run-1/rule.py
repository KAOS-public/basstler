"""
Correct commands that run bash by its bare name, so that they locate bash first.
"""

from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.helpers import parse_template_expression
from libcst.metadata import Assignment, Scope, ScopeProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

SUBPROCESS_RUNNERS = {
    "subprocess.run",
    "subprocess.call",
    "subprocess.check_call",
    "subprocess.check_output",
    "subprocess.Popen",
}
IMPORT_OF_BASH = "from basstler.bash import Bash"
IMPORT_OF_OS = "import os"


def starts_with_bash(node: libcst.CSTNode | None) -> bool:
    """
    :return: Whether *node* is a list or tuple display whose first element is "bash".
    """
    if not isinstance(node, (libcst.List, libcst.Tuple)) or not node.elements:
        return False
    program = node.elements[0].value
    return (
        isinstance(program, libcst.SimpleString) and program.evaluated_value == "bash"
    )


def keywords_of(call: libcst.Call) -> dict[str, libcst.BaseExpression]:
    """
    :return: The values *call* passes by keyword.
    """
    return {
        argument.keyword.value: argument.value
        for argument in call.args
        if argument.keyword is not None
    }


def command_of(call: libcst.Call) -> libcst.BaseExpression | None:
    """
    :return: The command that *call*, a call of a subprocess runner, runs.
    """
    if call.args and call.args[0].keyword is None and not call.args[0].star:
        return call.args[0].value
    return keywords_of(call).get("args")


def is_dotted_name(node: libcst.BaseExpression) -> bool:
    """
    :return: Whether *node* is a name or attributes of one, safe to write twice.
    """
    while isinstance(node, libcst.Attribute):
        node = node.value
    return isinstance(node, libcst.Name)


def may_be_none(environment: libcst.BaseExpression, scope: Scope) -> bool:
    """
    :return: Whether *environment* is a parameter declared to allow None.
    """
    if not isinstance(environment, libcst.Name):
        return False
    mention_of_none = matchers.Name("None") | matchers.Name("Optional")
    return any(
        isinstance(assignment, Assignment)
        and isinstance(assignment.node, libcst.Param)
        and matchers.findall(assignment.node, mention_of_none)
        for assignment in scope[environment.value]
    )


def means_something_else(name: str, expected: str, scope: Scope) -> bool:
    """
    :return: Whether *name* is bound in *scope* to anything but *expected*.
    """
    return any(
        found.name != expected for found in scope.get_qualified_names_for(name)
    )


def reason_to_refuse(
    call: libcst.Call, command: libcst.List | libcst.Tuple, scope: Scope
) -> str | None:
    """
    :return: Why *command*, which *call* runs, cannot be corrected, if it cannot.
    """
    keywords = keywords_of(call)
    environment = keywords.get("env")
    positional = [argument for argument in call.args if argument.keyword is None]
    if any(argument.star for argument in call.args) or len(positional) > 1:
        return "The environment may be among the unpacked or positional arguments."
    if "shell" in keywords or "executable" in keywords:
        return "The call chooses the program by shell or executable as well."
    if len(command.elements) == 1:
        return "Bash is run without arguments."
    if matchers.findall(command, matchers.Comment()):
        return "The command holds comments that would be lost."
    if environment is not None and not is_dotted_name(environment):
        return "The environment is an expression that would be evaluated twice."
    if environment is not None and may_be_none(environment, scope):
        return "The environment may be None."
    if means_something_else("Bash", "basstler.bash.Bash", scope):
        return "The name Bash means something else here."
    if means_something_else("os", "os", scope):
        return "The name os means something else here."
    return None


def corrected(
    call: libcst.Call, command: libcst.List | libcst.Tuple
) -> RewrittenNode:
    """
    :return: The correction of *command*, which *call* runs.
    """
    environment = keywords_of(call).get("env")
    inherits = environment is None or matchers.matches(
        environment, matchers.Name("None")
    )
    if inherits:
        environment = libcst.parse_expression("os.environ")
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
        imports=(IMPORT_OF_OS, IMPORT_OF_BASH) if inherits else (IMPORT_OF_BASH,),
        kind=(
            "bash in the process's environment"
            if inherits
            else "bash in an environment passed to the call"
        ),
    )


class LocateBash(MatcherRule):
    """
    Replaces a subprocess command that names "bash" by one of the bash located in the
    environment the call runs in: the one passed as `env`, else the process's.
    """

    def matches_in(
        self, *, module: PositionedModule
    ) -> Iterator[RewrittenNode | RefusedNode]:
        scopes = module.metadata.resolve(ScopeProvider)
        commands_run_here = set()

        for call in matchers.findall(module.module, matchers.Call()):
            command = command_of(call)
            scope = scopes.get(call)
            if scope is None or not starts_with_bash(command):
                continue
            called = {found.name for found in scope.get_qualified_names_for(call.func)}
            if not called & SUBPROCESS_RUNNERS:
                continue
            commands_run_here.add(command)
            reason = reason_to_refuse(call, command, scope)
            if reason is None:
                yield corrected(call, command)
            else:
                yield RefusedNode(node=command, reason=reason)

        for command in matchers.findall(module.module, matchers.List()):
            if (
                starts_with_bash(command)
                and len(command.elements) > 1
                and command not in commands_run_here
            ):
                yield RefusedNode(
                    node=command,
                    reason="The list is not passed directly to subprocess, so the "
                    "environment it runs in is unknown.",
                )


RULE = LocateBash()
