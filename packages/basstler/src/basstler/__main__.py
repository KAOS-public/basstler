"""
The ``basstler`` command: one command tree that each command group of the current
project's playbook is mounted on.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from functools import partial
from importlib.metadata import version
from pathlib import Path

from cyclopts import App

from basstler.exit_codes import CommandFailure
from basstler.locations import PackageLocation
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.playbook import PlaybookFile
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(__name__)
"""
This module's logger, which a failed command's message goes through.
"""

app = App(
    name=PackageLocation.DIRECTORY.name,
    help="Workflow tooling for stacked pull requests and plans.",
    version=partial(version, PackageLocation.DIRECTORY.name),
)
"""
The command tree; a distribution adds a command group through its playbook contribution.
"""


def main(tokens: Sequence[str] | None = None) -> None:
    """
    Run the command tree on *tokens*, the process's arguments when ``None``.

    A request for the version alone is answered without reading the playbook, which
    imports every installed distribution. A command's :class:`CommandFailure` ends the
    process with its message and status.
    """
    arguments = list(sys.argv[1:] if tokens is None else tokens)
    if arguments not in ([flag] for flag in app.version_flags):
        for command_group in (
            PlaybookFile(Path.cwd()).read().components_of(CommandGroup)
        ):
            app.command(command_group.app)
    try:
        app(arguments)
    except CommandFailure as failure:
        logger.error(f"{failure}")
        sys.exit(failure.exit_code)


if __name__ == "__main__":
    main()
