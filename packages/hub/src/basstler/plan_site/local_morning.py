"""
Make the owner's own day and build the locally served plan site that shows it, which is
what the site's Refresh button runs.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.plan_site.local_morning --output <directory> \\
        --site-url <url> --private-folder <directory> [--registry <owner/name>] \\
        [--repository <owner/name> ...]
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

from cyclopts import App

from basstler.plan_site.local_build import LocalBuildSettings
from basstler.plan_site.morning import Morning
from basstler.plan_site.private_day.private_place import PrivateDayFolder

app = App(help=__doc__)
"""
The command.
"""


@app.default
def make_day(
    settings: LocalBuildSettings, *, output: Path, private_folder: Path
) -> None:
    """
    Run the morning and leave the whole site.

    :param output: The directory to write the site into.
    :param private_folder: The folder with the owner's private inputs.
    :raises MorningStepFailed: If a step fails, and then no later one runs.
    """
    Morning(
        place=PrivateDayFolder(private_folder=private_folder),
        selection=settings.selection,
        address=settings.address,
        site_directory=output,
        made_at=datetime.now(tz=UTC),
    ).run()


if __name__ == "__main__":
    # The page shows the end of the error output, which is to say what failed.
    sys.tracebacklimit = 0
    app()
