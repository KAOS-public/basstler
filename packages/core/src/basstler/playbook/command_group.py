"""
A group of commands a distribution mounts on the ``basstler`` command.
"""

from __future__ import annotations

from dataclasses import dataclass

from cyclopts import App
from krrood.patterns.called_positionally import called_positionally

from basstler.basstler_command import ExecutableCommand
from basstler.exit_codes import ExitCode
from basstler.playbook.component import PlaybookComponent


@dataclass(frozen=True, kw_only=True)
class CommandGroup(PlaybookComponent):
    """
    A command tree mounted on ``basstler`` under its own name.
    """

    app: App
    """
    The tree; its name is the word that invokes it after ``basstler``.
    """

    @classmethod
    def from_commands(
        cls, *, summary: str, commands: tuple[type[ExecutableCommand], ...]
    ) -> CommandGroup:
        """
        :param summary: What the group's help says it is for.
        :param commands: The group's commands, at least one, whose names are all of one
            group.
        :return: The group running them.
        """
        app = App(
            name=commands[0].command_name.group,
            help=summary,
            result_action=(cls.exit_status_of, "print_non_int_sys_exit"),
        )
        for command in commands:
            app.command(command, name=command.command_name)
        return cls(app=app)

    @staticmethod
    @called_positionally
    def exit_status_of(command: ExecutableCommand | None) -> ExitCode | None:
        """
        Run the command that was parsed.

        :param command: The command; none when only a help page was asked for.
        :return: The status it ended with; none when there was no command.
        """
        return None if command is None else command.run()
