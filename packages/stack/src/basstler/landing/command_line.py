"""
The ``basstler land`` commands: checking pull requests as one batch, and landing a
checked batch in a repository on this machine.
"""

from __future__ import annotations

import shlex
import tempfile
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter

from basstler.git.commands import GitCommandRunner
from basstler.git.remote import Remote
from basstler.landing.batch import BatchMerger
from basstler.landing.batch_check import BatchCheck
from basstler.landing.check_step import AffectedSuites, GivenCommands
from basstler.landing.culprit_search import ScratchCheckout
from basstler.landing.exit_codes import LandingExitCode
from basstler.landing.locations import LandingStateLocation
from basstler.landing.record import BatchVerdict, LandingRecord, RecordReport
from basstler.landing.recorded_landing import RecordedLanding
from basstler.program_call import ProgramCall
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

land_app = App(
    name="land",
    help="Check pull requests as one batch, and land what was checked.",
)
"""
The ``land`` command group.
"""


@land_app.command(name="batch")
def check_batch(
    *pull_request_numbers: int,
    remote_name: Annotated[str, Parameter(name="--remote")] = "origin",
    base_branch_name: Annotated[str, Parameter(name="--base")] = "main",
    commands: Annotated[tuple[str, ...], Parameter(name="--command")] = (),
    pytest_arguments: Annotated[str, Parameter(name="--pytest-arguments")] = "",
) -> LandingExitCode:
    """
    Merge the pull requests onto the base in the order given, in a scratch clone, and
    test the result once. One that conflicts is left out; one the tests fail because of
    is found, dropped, and the rest tested again. Nothing is pushed.

    :param pull_request_numbers: The pull requests, which the caller found ready.
    :param remote_name: The remote or repository they are read from.
    :param base_branch_name: The branch they are landed on.
    :param commands: A command to check with instead of the test suites the batch can
        affect; repeat per command.
    :param pytest_arguments: What each suite's pytest is called with, as one text.
    :return: How much of the batch may land.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    with tempfile.TemporaryDirectory(prefix="basstler-land-") as directory:
        record = BatchCheck(
            merger=BatchMerger(
                remote=Remote(git=git, location=remote_name),
                base_branch_name=base_branch_name,
            ),
            step_choice=GivenCommands(
                calls=tuple(
                    ProgramCall.from_words(words=shlex.split(command))
                    for command in commands
                )
            )
            if commands
            else AffectedSuites(pytest_arguments=tuple(shlex.split(pytest_arguments))),
            checkout=ScratchCheckout.create(source=git, directory=Path(directory)),
        ).run(pull_request_numbers=pull_request_numbers)
    record_file = git.repository_state_path(location=LandingStateLocation.RECORD)
    record.write(path=record_file)
    logger.info(RecordReport(record=record).text)
    logger.info(f"Recorded in {record_file.as_posix()}")
    if record.verdict is not BatchVerdict.PASSED:
        return LandingExitCode.NOTHING_LANDABLE
    if record.dropped or record.conflicting:
        return LandingExitCode.SOME_LEFT_OUT
    return LandingExitCode.SUCCESS


@land_app.command(name="finish")
def finish_landing(
    *,
    destination: Annotated[Path, Parameter(name="--into")],
    remote_name: Annotated[str, Parameter(name="--remote")] = "origin",
) -> LandingExitCode:
    """
    Land the batch checked last in a bare repository on this machine, refusing when
    anything moved since the check, and print what landing it on GitHub would run.

    :param destination: The bare repository, holding the base branch and the pull
        requests' heads.
    :param remote_name: The remote named in what is printed for GitHub, which is never
        written to.
    :return: That it was landed; a refusal raises instead.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    record = LandingRecord.read(
        path=git.repository_state_path(location=LandingStateLocation.RECORD)
    )
    landing = RecordedLanding.into_local_repository(
        record=record, git=git, directory=destination
    )
    landing.land()
    logger.info(
        f"Landed {RecordReport.name_pull_requests(heads=record.landed)} in "
        f"{destination.as_posix()}: {record.base_branch_name} is now at "
        f"{record.result.object_hash}"
    )
    logger.info("On GitHub this would be, and was not run:")
    logger.info(
        landing.describe_on_github(
            repository_url=Remote(git=git, location=remote_name).url
        )
    )
    return LandingExitCode.SUCCESS
