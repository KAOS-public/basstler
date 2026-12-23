"""
Corrects subprocess calls that run bash by its bare name.
"""

from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.helpers import parse_template_expression
from libcst.metadata import Assignment, QualifiedNameProvider, ScopeProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

SUBPROCESS_RUNNERS = {
    "subprocess.run",
    "subprocess.Popen",
    "subprocess.call",
    "subprocess.check_call",
    "subprocess.check_output",
}

SUBPROCESS_CALL = matchers.Call(
    func=matchers.MatchMetadataIfTrue(
        QualifiedNameProvider,
        lambda names: any(name.name in SUBPROCESS_RUNNERS for name in names),
    )
)

STARTS_WITH_BASH = [
    matchers.Element(
        value=matchers.SimpleString(
            value=matchers.MatchIfTrue(lambda value: value.strip("\"'") == "bash")
        )
    ),
    matchers.ZeroOrMore(),
]
BASH_LIST = matchers.List(elements=STARTS_WITH_BASH)
BASH_COMMAND = BASH_LIST | matchers.Tuple(elements=STARTS_WITH_BASH)

BASH_IMPORT = "from basstler.bash import Bash"


class LocateBash(MatcherRule):
    """
    Replaces the command `["bash", ...]` of a subprocess call by
    `Bash.locate(environment=...).command(...)`, with the environment the call runs in.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        scopes = module.metadata.resolve(ScopeProvider)
        defines_bash = bool(
            matchers.findall(module.module, matchers.ClassDef(name=matchers.Name("Bash")))
        )
        commands_in_calls = set()

        for call in matchers.findall(
            module.module, SUBPROCESS_CALL, metadata_resolver=module.metadata
        ):
            command = command_of(call)
            if command is None or not matchers.matches(command, BASH_COMMAND):
                continue
            commands_in_calls.add(command)

            environment = keywords_of(call).get("env")
            if defines_bash:
                reason = "the module defines a class Bash of its own"
            else:
                reason = reason_to_refuse(call, command) or reason_to_refuse_environment(
                    environment, scopes
                )
            if reason is not None:
                yield RefusedNode(node=command, reason=reason)
            elif environment is None or is_none(environment):
                yield RewrittenNode(
                    node=command,
                    replacement=located_command(command, libcst.parse_expression("os.environ")),
                    imports=("import os", BASH_IMPORT),
                    kind="bash in the environment of the process",
                )
            else:
                yield RewrittenNode(
                    node=command,
                    replacement=located_command(command, environment.deep_clone()),
                    imports=(BASH_IMPORT,),
                    kind="bash in an environment passed to the call",
                )

        for command in matchers.findall(module.module, BASH_LIST):
            if command not in commands_in_calls:
                yield RefusedNode(
                    node=command,
                    reason="the list is not itself the command of a subprocess call, "
                    "so the environment it may run in is unknown",
                )


def keywords_of(call: libcst.Call) -> dict[str, libcst.BaseExpression]:
    """
    :return: The values of the keyword arguments of *call*, by keyword.
    """
    return {
        argument.keyword.value: argument.value
        for argument in call.args
        if argument.keyword is not None
    }


def command_of(call: libcst.Call) -> libcst.BaseExpression | None:
    """
    :return: The command *call* runs, if it is passed explicitly.
    """
    if call.args and call.args[0].keyword is None and not call.args[0].star:
        return call.args[0].value
    return keywords_of(call).get("args")


def reason_to_refuse(call: libcst.Call, command: libcst.BaseExpression) -> str | None:
    """
    :return: Why *command* cannot be replaced in *call*, whatever its environment is.
    """
    keywords = keywords_of(call)
    if any(argument.star for argument in call.args):
        return "unpacked arguments may pass an environment"
    if sum(argument.keyword is None for argument in call.args) > 1:
        return "further positional arguments may pass an environment"
    if "executable" in keywords or "shell" in keywords:
        return "executable or shell changes which program the call runs"
    if matchers.findall(command, matchers.Comment()):
        return "the command holds comments that would be lost"
    return None


def reason_to_refuse_environment(
    environment: libcst.BaseExpression | None, scopes
) -> str | None:
    """
    :return: Why *environment*, the `env` of a call, cannot be used to locate bash.
    """
    if environment is None or is_none(environment):
        return None
    if not is_plain_reference(environment):
        return "the environment is computed in the call and would be computed twice"
    if isinstance(environment, libcst.Name) and is_optional_parameter(environment, scopes):
        return "the environment may be None"
    return None


def is_none(expression: libcst.BaseExpression) -> bool:
    """
    :return: Whether *expression* is the literal None.
    """
    return matchers.matches(expression, matchers.Name("None"))


def is_plain_reference(expression: libcst.BaseExpression) -> bool:
    """
    :return: Whether *expression* is a name, or attributes of a name.
    """
    while isinstance(expression, libcst.Attribute):
        expression = expression.value
    return isinstance(expression, libcst.Name)


def is_optional_parameter(name: libcst.Name, scopes) -> bool:
    """
    :return: Whether *name* is a parameter whose annotation or default allows None.
    """
    scope = scopes.get(name)
    if scope is None:
        return False
    return any(
        isinstance(assignment, Assignment)
        and isinstance(assignment.node, libcst.Param)
        and matchers.findall(
            assignment.node, matchers.Name("None") | matchers.Name("Optional")
        )
        for assignment in scope[name.value]
    )


def located_command(
    command: libcst.List | libcst.Tuple, environment: libcst.BaseExpression
) -> libcst.Call:
    """
    :return: The call that builds *command* with the bash located in *environment*.
    """
    return libcst.Call(
        func=parse_template_expression(
            "Bash.locate(environment={environment}).command", environment=environment
        ),
        args=[
            libcst.Arg(
                value=element.value,
                star="*" if isinstance(element, libcst.StarredElement) else "",
            )
            for element in command.elements[1:]
        ],
    )


RULE = LocateBash()
