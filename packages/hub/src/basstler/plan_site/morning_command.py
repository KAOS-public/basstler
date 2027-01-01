"""
The experimental ``basstler recommender`` command that makes the owner's day in one run.
"""

from __future__ import annotations

import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from cyclopts import App

from basstler.github.repository import GitHubAddress
from basstler.github.repository_option import RepositoryArguments, RepositoryOption
from basstler.plan_site.build_progress import ProgressTeller
from basstler.plan_site.checkout_registry import CheckoutRegistry
from basstler.plan_site.hub import PlanHub, SiteAddress
from basstler.plan_site.local_commands import ServeSettings
from basstler.plan_site.local_repositories import RepositorySelection
from basstler.plan_site.local_server import LocalSiteServer
from basstler.plan_site.morning import Morning
from basstler.plan_site.private_day.private_day_panel import PrivateDayPanel
from basstler.plan_site.private_day.private_place import PrivateDayFolder
from basstler.plan_site.private_page_command import PrivatePage
from basstler.plan_site.recommendations import Recommendations
from basstler.plan_site.terminal_progress import TerminalProgress

morning_app = App(name="morning")
"""
The command, which the ``recommender`` group mounts beside its own.
"""


@morning_app.command(name="morning")
def make_day(
    *,
    private_folder: Path,
    output: Path,
    registry: RepositoryOption = None,
    repository: RepositoryArguments = (),
    site_url: str | None = None,
    remote_root: str = GitHubAddress.WEB.value,
    made_at: datetime | None = None,
) -> None:
    """
    Make your day in one run: collect your answers, look at the state of the work,
    of all of it once the last such look is over a day old, else of your lists' alone, rank, choose the list, and write the page as one file.

    A run names each step as it begins and stops at the first that fails.

    :param private_folder: The folder with your private inputs.
    :param output: The page to write, which is private; see ``hub-page``.
    :param registry: The repository whose notes hold the hub file, by default the
        registry the checkout's notes name.
    :param repository: The only repositories to rank the work of, by default every one
        you can read that has plans, and the hub's.
    :param site_url: The plan site the page links to, by default the hub file's.
    :param remote_root: Where repositories are fetched from: GitHub, or a directory
        standing in for it.
    :param made_at: The moment of the run, by default now.
    :raises NoRegistryNamed: If no registry is given and the checkout's notes name none.
    :raises RegistryUnreadableError: If the registry cannot be read.
    :raises PrivatePageInSite: If the page would be inside a built site.
    """
    registry = registry or CheckoutRegistry.registry_of_working_directory()
    if site_url is None:
        hub = PlanHub.from_registry(registry=registry, remote_root=remote_root)
        site_url = hub and hub.site_url
    with (
        tempfile.TemporaryDirectory() as scratch,
        TerminalProgress.for_stream(stream=sys.stdout) as terminal_progress,
    ):
        morning = Morning(
            place=PrivateDayFolder(private_folder=private_folder),
            selection=RepositorySelection(
                registry=registry, narrowed_to=repository, remote_root=remote_root
            ),
            address=SiteAddress(
                site_url=site_url
                or LocalSiteServer.url_on_port(port=ServeSettings().port)
            ),
            site_directory=Path(scratch) / "site",
            made_at=made_at or datetime.now(tz=UTC),
            progress=ProgressTeller(readers=(terminal_progress,)),
        )
        files = morning.run()
        PrivatePage(
            private_day_panel=PrivateDayPanel(private_day=files.day_without_answers),
            recommendations=Recommendations.read_from(file=files.recommendations),
        ).write_to(file=output)
