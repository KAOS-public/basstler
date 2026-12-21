"""
The gates refusing git commands that skip the repository's hooks or overwrite a branch
without checking what is on it.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator, Set
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from basstler.class_property import classproperty
from basstler.git.command_options import GitOption
from basstler.playbook.tool_call import Refused, ToolCall, ToolCallGate
from basstler.session_tool import BuiltInTool, SessionTool
from basstler.shell_command import ShellArguments, ShellCommand, ShellScript

GIT = "git"
"""
The program the gates read the calls of.
"""

OPTIONS_END = "--"
"""
The argument after which none is an option.
"""

# %% the options read


class GitCommandName(StrEnum):
    """
    The git commands the gates check.
    """

    COMMIT = "commit"
    PUSH = "push"


class GlobalValueOption(StrEnum):
    """
    The options before git's command whose value is the next argument.
    """

    DIRECTORY = "-C"
    CONFIGURATION = "-c"
    REPOSITORY = "--git-dir"
    WORK_TREE = "--work-tree"
    NAMESPACE = "--namespace"
    ENVIRONMENT_CONFIGURATION = "--config-env"
    ATTRIBUTE_SOURCE = "--attr-source"


class CommitValueOption(StrEnum):
    """
    The options of ``git commit`` whose value may be the next argument.
    """

    MESSAGE = "--message"
    MESSAGE_FILE = "--file"
    REUSED_MESSAGE = "--reuse-message"
    EDITED_MESSAGE = "--reedit-message"
    TEMPLATE = "--template"
    AUTHOR = "--author"
    DATE = "--date"
    CLEANUP = "--cleanup"
    TRAILER = "--trailer"
    FIXUP = "--fixup"
    SQUASH = "--squash"
    PATHS_FILE = "--pathspec-from-file"


class PushValueOption(StrEnum):
    """
    The options of ``git push`` whose value may be the next argument.
    """

    PUSH_OPTION = "--push-option"
    REPOSITORY = "--repo"
    RECEIVING_PROGRAM = "--receive-pack"
    RECEIVING_PROGRAM_ALIAS = "--exec"
    SUBMODULES = "--recurse-submodules"


@dataclass(frozen=True)
class GitOptionGrammar:
    """
    Which options of one git command take a value, so a value is never read as an
    option.
    """

    value_options: Set[str]
    """
    The long options whose value may be the next argument.
    """

    value_letters: Set[str]
    """
    The short options whose value is the rest of their argument or, with none, the next.
    """

    attached_value_letters: Set[str] = frozenset()
    """
    The short options whose value can only be the rest of their argument.
    """

    def options_and_operands(self, arguments: tuple[str, ...]) -> Iterator[str]:
        """
        :param arguments: What the git command is called with.
        :return: Each long option and operand as written and each short option on its
            own with its dash, without any option's value or an operand reading as an
            option.
        """
        remaining = iter(arguments)
        for argument in remaining:
            if argument == OPTIONS_END:
                yield from (word for word in remaining if not word.startswith("-"))
                return
            if argument.startswith("--"):
                yield argument
                if argument in self.value_options:
                    next(remaining, None)
                continue
            if not argument.startswith("-"):
                yield argument
                continue
            for position, letter in enumerate(argument[1:], start=2):
                yield f"-{letter}"
                if letter in self.value_letters and not argument[position:]:
                    next(remaining, None)
                if letter in self.value_letters | self.attached_value_letters:
                    break


# %% a git command


@dataclass(frozen=True)
class GitCall:
    """
    One call of git a shell command line makes.
    """

    command_name: str | None
    """
    The git command called, ``None`` when git is called without one.
    """

    arguments: tuple[str, ...]
    """
    What the git command is called with.
    """

    @classmethod
    def from_shell_command(cls, command: ShellCommand) -> GitCall:
        """
        :param command: A command whose program is git.
        :return: The call, without git's own options.
        """
        words = command.words[1:]
        position = 0
        while position < len(words) and words[position].startswith("-"):
            position += 2 if words[position] in tuple(GlobalValueOption) else 1
        name = next(iter(words[position:]), None)
        return cls(name, words[position + 1 :])


# %% the gates


@dataclass(frozen=True)
class GitCommandGate(ToolCallGate, ABC):
    """
    A gate checking every call of one git command a shell command line makes.
    """

    @classproperty
    def tools(cls) -> tuple[SessionTool, ...]:
        return (BuiltInTool.RUN_SHELL_COMMAND,)

    @classproperty
    @abstractmethod
    def command_name(cls) -> GitCommandName:
        """
        The git command checked.
        """

    @classproperty
    @abstractmethod
    def option_grammar(cls) -> GitOptionGrammar:
        """
        How the git command's options are read.
        """

    @classproperty
    @abstractmethod
    def refusal(cls) -> Refused:
        """
        The answer for a call that breaks the rule.
        """

    @abstractmethod
    def breaks_the_rule(self, option_or_operand: str) -> bool:
        """
        :param option_or_operand: One option or operand of the git command, no option's
            value.
        :return: Whether it makes the call one to refuse.
        """

    def run(self, project_root: Path, call: ToolCall) -> Refused | None:
        script = ShellScript(ShellArguments.from_json(call.tool_input).command)
        for shell_command in script.calls_of(GIT):
            git_call = GitCall.from_shell_command(shell_command)
            if git_call.command_name != self.command_name:
                continue
            words = self.option_grammar.options_and_operands(git_call.arguments)
            if any(self.breaks_the_rule(word) for word in words):
                return self.refusal
        return None


SHORTEST_NO_VERIFY = "--no-veri"
"""
The shortest prefix git takes for ``--no-verify``; a shorter one could be ``--no-
verbose``.
"""


@dataclass(frozen=True)
class HookSkippingCommitGate(GitCommandGate):
    """
    Refuses a commit that skips the repository's hooks.
    """

    @classproperty
    def command_name(cls) -> GitCommandName:
        return GitCommandName.COMMIT

    @classproperty
    def option_grammar(cls) -> GitOptionGrammar:
        return GitOptionGrammar(
            frozenset(CommitValueOption), frozenset("mFCct"), frozenset("uS")
        )

    @classproperty
    def refusal(cls) -> Refused:
        return Refused(
            "The commit skips the repository's hooks.",
            "Every commit runs the pre-commit hooks.",
            "Commit again without --no-verify (-n), and fix what the hooks report.",
        )

    def breaks_the_rule(self, option_or_operand: str) -> bool:
        return option_or_operand == "-n" or (
            option_or_operand.startswith(SHORTEST_NO_VERIFY)
            and "--no-verify".startswith(option_or_operand)
        )


@dataclass(frozen=True)
class UnleasedForcePushGate(GitCommandGate):
    """
    Refuses a push that overwrites a branch whatever is on it.

    ``--force`` and a plus switch git's lease check off, so a lease beside them is
    refused too.
    """

    @classproperty
    def command_name(cls) -> GitCommandName:
        return GitCommandName.PUSH

    @classproperty
    def option_grammar(cls) -> GitOptionGrammar:
        return GitOptionGrammar(frozenset(PushValueOption), frozenset("o"))

    @classproperty
    def refusal(cls) -> Refused:
        return Refused(
            "The push overwrites the remote branch whatever is on it.",
            "A forced push never discards commits it has not seen.",
            "Push with --force-with-lease alone, without --force, -f or a + before the "
            "branch, which switch its check off; fetch first if it is rejected.",
        )

    def breaks_the_rule(self, option_or_operand: str) -> bool:
        return option_or_operand in (
            GitOption.FORCE,
            "-f",
        ) or option_or_operand.startswith("+")
