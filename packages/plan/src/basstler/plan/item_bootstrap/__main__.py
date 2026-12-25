"""
Run one item-bootstrap command and print its report.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from basstler.exit_codes import CommandFailure, ExitCode
from basstler.git.exceptions import NotesBranchMissingError
from basstler.locations import ClaudeCodeVariable
from basstler.personal_notes.exceptions import (
    NotesPushRejectedError,
    NotesRepositoryNotSavedToError,
)
from basstler.plan.item_bootstrap.commands import BootstrapCommand
from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode
from basstler.standard_streams import StandardStreamHandler

# %% command line


logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""


def end_refused(*, exit_code: ExitCode, refusal: Exception) -> int:
    """
    Print why the operation was refused.

    :param exit_code: What the refusal means.
    :param refusal: Its message.
    :return: The status the process exits with.
    """
    logger.error(f"{exit_code.name_for_a_caller}: {refusal}")
    return int(exit_code)


def main() -> int:
    """
    Parse arguments, run the requested operation, and print its report.

    :return: The status the process exits with.
    """
    arguments = BootstrapCommand.parser().parse_args()
    project_root = Path(
        os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd())
    )

    command = next(
        command
        for command in BootstrapCommand.every_command()
        if command.invoked_as == arguments.subcommand
    )
    try:
        report = command.run(arguments=arguments, project_root=project_root)
    except CommandFailure as error:
        return end_refused(exit_code=error.exit_code, refusal=error)
    except NotesPushRejectedError as error:
        return end_refused(
            exit_code=PlanItemBootstrapExitCode.PLAN_SAVE_REFUSED, refusal=error
        )
    except (NotesRepositoryNotSavedToError, NotesBranchMissingError) as error:
        return end_refused(
            exit_code=PlanItemBootstrapExitCode.UNKNOWN_PLAN, refusal=error
        )

    logger.info(json.dumps(report.to_json()))
    return int(report.exit_code)


if __name__ == "__main__":
    sys.exit(main())
