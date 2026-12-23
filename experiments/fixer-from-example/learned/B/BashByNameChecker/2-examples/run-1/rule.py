from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.helpers import parse_template_expression
from libcst.metadata import ParentNodeProvider, QualifiedNameProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

SUBPROCESS_FUNCTIONS = frozenset(
    f"subprocess.{name}" for name in ("run", "Popen", "call", "check_call", "check_output")
)
ENVIRONMENT_PARAMETER_NAMES = frozenset({"environment", "environ", "env"})
BASH_IMPORT = "from basstler.bash import Bash"


class LocateBash(MatcherRule):
    """
    Locates bash in the environment of a subprocess call instead of running it by its name.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        qualified_names = module.metadata.resolve(QualifiedNameProvider)
        parents = module.metadata.resolve(ParentNodeProvider)
        for call in matchers.findall(module.module, matchers.Call()):
            if not names_of(call.func, qualified_names) & SUBPROCESS_FUNCTIONS:
                continue
            command = command_of(call)
            if command is None or not runs_bash_by_name(command):
                continue
            parameters = enclosing_parameters(call, parents)
            reason = reason_to_refuse(call, command, parameters)
            if reason is not None:
                yield RefusedNode(node=command, reason=reason)
                continue
            yield located_bash(command, passed_environment(call))


def names_of(node: libcst.CSTNode, qualified_names) -> set[str]:
    """
    :return: The qualified names of *node*, which libcst may hold as a value yet to be computed.
    """
    names = qualified_names.get(node, ())
    if callable(names):
        names = names()
    return {name.name for name in names or ()}


def command_of(call: libcst.Call) -> libcst.BaseExpression | None:
    """
    :return: The command that *call* runs, if it is given plainly.
    """
    for position, argument in enumerate(call.args):
        is_first = position == 0 and argument.keyword is None and not argument.star
        if is_first or is_keyword(argument, "args"):
            return argument.value
    return None


def is_keyword(argument: libcst.Arg, name: str) -> bool:
    return argument.keyword is not None and argument.keyword.value == name


def runs_bash_by_name(command: libcst.BaseExpression) -> bool:
    if not isinstance(command, (libcst.List, libcst.Tuple)) or not command.elements:
        return False
    program = command.elements[0].value
    return isinstance(program, libcst.SimpleString) and program.evaluated_value == "bash"


def passed_environment(call: libcst.Call) -> libcst.BaseExpression | None:
    """
    :return: The environment passed to *call*, or None if it inherits that of the process.
    """
    for argument in call.args:
        if is_keyword(argument, "env") and not is_none(argument.value):
            return argument.value
    return None


def is_none(node: libcst.CSTNode | None) -> bool:
    return node is not None and matchers.matches(node, matchers.Name("None"))


def enclosing_parameters(node: libcst.CSTNode, parents) -> dict[str, libcst.Param]:
    """
    :return: The parameters of the functions around *node* by name, the innermost winning.
    """
    found: dict[str, libcst.Param] = {}
    while (node := parents.get(node)) is not None:
        if isinstance(node, (libcst.FunctionDef, libcst.Lambda)):
            groups = node.params
            for parameter in (*groups.posonly_params, *groups.params, *groups.kwonly_params):
                found.setdefault(parameter.name.value, parameter)
    return found


def may_be_none(parameter: libcst.Param) -> bool:
    if is_none(parameter.default):
        return True
    optional = matchers.Name("None") | matchers.Name("Optional")
    return parameter.annotation is not None and bool(
        matchers.findall(parameter.annotation, optional)
    )


def reason_to_refuse(
    call: libcst.Call,
    command: libcst.List | libcst.Tuple,
    parameters: dict[str, libcst.Param],
) -> str | None:
    """
    :return: Why the correction of *command* cannot be decided, or None if it can.
    """
    if any(argument.star for argument in call.args):
        return "Unpacked arguments may hide the environment."
    if sum(argument.keyword is None for argument in call.args) > 1:
        return "Positional arguments after the command may include the environment."
    if any(is_keyword(argument, name) for argument in call.args for name in ("shell", "executable")):
        return "The call chooses its shell or executable itself."
    if matchers.findall(command, matchers.Comment()):
        return "The command contains a comment that would be lost."

    if len(command.elements) != 2 or isinstance(command.elements[1], libcst.StarredElement):
        return "Only a command of bash and a single script is known to be corrected."
    script = command.elements[1].value
    if isinstance(script, libcst.SimpleString) and script.raw_value.startswith("-"):
        return "Bash is given an option rather than a script."

    environment = passed_environment(call)
    if environment is None:
        if ENVIRONMENT_PARAMETER_NAMES & parameters.keys():
            return "The function has an environment parameter that the call does not pass on."
        return None
    if not isinstance(environment, (libcst.Name, libcst.Attribute)):
        return "The environment is computed in the call and would be computed twice."
    if isinstance(environment, libcst.Name):
        parameter = parameters.get(environment.value)
        if parameter is not None and may_be_none(parameter):
            return "The environment passed to the call may be None."
    return None


def located_bash(
    command: libcst.List | libcst.Tuple, environment: libcst.BaseExpression | None
) -> RewrittenNode:
    """
    :return: The correction of *command*, looking bash up in *environment*.
    """
    inherits = environment is None
    looked_up_in = libcst.parse_expression("os.environ") if inherits else environment.deep_clone()
    return RewrittenNode(
        node=command,
        replacement=parse_template_expression(
            "Bash.locate(environment={environment}).command({script})",
            environment=looked_up_in,
            script=command.elements[1].value,
        ),
        imports=("import os", BASH_IMPORT) if inherits else (BASH_IMPORT,),
        kind="inherited environment" if inherits else "passed environment",
    )


RULE = LocateBash()
