from __future__ import annotations

from collections.abc import Iterator, Mapping

import libcst
from libcst import matchers
from libcst.helpers import parse_template_expression
from libcst.metadata import (
    ParentNodeProvider,
    QualifiedName,
    QualifiedNameProvider,
    QualifiedNameSource,
)

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

SUBPROCESS_FUNCTIONS = frozenset(
    f"subprocess.{name}" for name in ("run", "call", "check_call", "check_output", "Popen")
)
KEYWORDS_THAT_CHANGE_THE_PROGRAM = frozenset({"env", "executable", "shell"})


def is_subprocess_function(names: object) -> bool:
    """
    :return: Whether *names* are those of an imported function that runs a command.
    """
    return any(
        isinstance(name, QualifiedName)
        and name.source is QualifiedNameSource.IMPORT
        and name.name in SUBPROCESS_FUNCTIONS
        for name in names
    )


SUBPROCESS_CALL = matchers.Call(
    func=matchers.MatchMetadataIfTrue(QualifiedNameProvider, is_subprocess_function)
)
BASH_BY_NAME = matchers.SimpleString(
    value=matchers.MatchIfTrue(lambda value: libcst.SimpleString(value).evaluated_value == "bash")
)
LIST_STARTING_WITH_BASH = matchers.List(
    elements=[matchers.Element(value=BASH_BY_NAME), matchers.ZeroOrMore()]
)


def command_of(call: libcst.Call) -> libcst.BaseExpression | None:
    """
    :return: The command that the subprocess *call* runs, if it is written in the call.
    """
    for position, argument in enumerate(call.args):
        is_first_positional = position == 0 and argument.keyword is None and not argument.star
        is_named_args = argument.keyword is not None and argument.keyword.value == "args"
        if is_first_positional or is_named_args:
            return argument.value
    return None


def reason_against_call(call: libcst.Call) -> str | None:
    """
    :return: Why the arguments of *call* leave open which bash it runs, if they do.
    """
    for argument in call.args:
        if argument.star:
            return "the call unpacks arguments that may set the environment"
        if argument.keyword and argument.keyword.value in KEYWORDS_THAT_CHANGE_THE_PROGRAM:
            return f"the call sets {argument.keyword.value}, which affects the bash that runs"
    return None


def reason_against_command(command: libcst.List) -> str | None:
    """
    :return: Why *command* is not known to be bash with a single script, if it is not.
    """
    if len(command.elements) != 2 or not isinstance(command.elements[1], libcst.Element):
        return "only bash with exactly one script is known to fit Bash.command"
    script = command.elements[1].value
    if isinstance(script, libcst.SimpleString) and str(script.evaluated_value).startswith("-"):
        return "bash is given an option rather than a script"
    if matchers.findall(command, matchers.Comment()):
        return "the list holds a comment that would be lost"
    return None


def has_environment_parameter(
    node: libcst.CSTNode, parents: Mapping[libcst.CSTNode, libcst.CSTNode]
) -> bool:
    """
    :return: Whether a function around *node* takes a parameter named like an environment.
    """
    while node in parents:
        node = parents[node]
        if isinstance(node, (libcst.FunctionDef, libcst.Lambda)) and any(
            "env" in parameter.name.value.lower()
            for parameter in matchers.findall(node.params, matchers.Param())
        ):
            return True
    return False


class LocateBashInsteadOfNamingIt(MatcherRule):
    """
    Replaces ``["bash", script]``, handed to subprocess, by the command of a located ``Bash``.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        parents = module.metadata.resolve(ParentNodeProvider)
        calls = matchers.findall(
            module.module, SUBPROCESS_CALL, metadata_resolver=module.metadata
        )
        call_by_command = {command_of(call): call for call in calls}
        defines_bash = bool(
            matchers.findall(module.module, matchers.ClassDef(name=matchers.Name("Bash")))
        )

        for command in matchers.findall(module.module, LIST_STARTING_WITH_BASH):
            call = call_by_command.get(command)
            if call is None:
                reason = "the list is not handed directly to a subprocess function"
            elif defines_bash:
                reason = "the module defines a Bash of its own"
            elif has_environment_parameter(command, parents):
                reason = "a function around it takes an environment that may be the one to use"
            else:
                reason = reason_against_call(call) or reason_against_command(command)

            if reason is not None:
                yield RefusedNode(node=command, reason=reason)
                continue

            yield RewrittenNode(
                node=command,
                replacement=parse_template_expression(
                    "Bash.locate(environment=os.environ).command({script})",
                    script=command.elements[1].value,
                ),
                imports=("import os", "from basstler.bash import Bash"),
                kind="script run with bash by its name",
            )


RULE = LocateBashInsteadOfNamingIt()
