"""
Tests for serving the local plan site on the loopback address.
"""

from __future__ import annotations

import http.client
import json
import socket
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from http import HTTPStatus
from pathlib import Path
from urllib.parse import urlencode

import pytest
from playwright.sync_api import Page, expect

from basstler.environment import GitHubCredentialVariable
from basstler.github.client import (
    GitHubAttemptReader,
    GitHubResponse,
    HttpMethod,
    PageParameter,
)
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.release_version import ReleaseVersion
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.repository_access import ListingParameter, PullRequestListState
from basstler.plan_site.local_server import (
    BuiltPage,
    LocalSiteServer,
    ReleaseUpdateField,
)
from basstler.plan_site.local_site import (
    LocalBuildAttribute,
    LocalBuildStateField,
    LocalSite,
)
from basstler.plan_site.release_notice import ReleaseNotice
from basstler.plan_site.release_update import (
    PluginUpdateCommand,
    ReleaseInstaller,
    ReleaseUpdate,
    ServiceEnvironment,
    UpdateState,
)
from basstler.plan_site.user_service import SystemdUserService
from basstler.program_call import ProgramCall
from basstler.setup.locations import BasstlerHomeFile
from basstler.setup.plugin_updates import PluginSource, SessionPluginRecord
from basstler.text_file import TextFile

from .test_local_site import HeldRebuilds, NumberedBuild, SettableClock, run_at_once
from .test_release_notice import FixedReleases

# %% the server


@pytest.fixture
def numbered_build() -> NumberedBuild:
    """
    A build that succeeds and numbers its pages.
    """
    return NumberedBuild()


@pytest.fixture
def server(numbered_build: NumberedBuild, tmp_path: Path) -> Iterator[LocalSiteServer]:
    """
    :return: A server on a free port, answering on a thread of its own.
    """
    server = LocalSiteServer(
        site=LocalSite(
            site_build=numbered_build,
            directory=tmp_path,
            clock=SettableClock(),
            start_rebuild=run_at_once,
        ),
        port=0,
    )
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield server
    server.shutdown()
    thread.join()
    server.server_close()


def request(
    server: LocalSiteServer,
    method: str = "GET",
    path: str = "/",
    headers: dict[str, str] | None = None,
) -> tuple[HTTPStatus, str, http.client.HTTPMessage]:
    """
    :return: The status, body and headers of one request to *server*.
    """
    connection = http.client.HTTPConnection(*server.server_address)
    connection.request(method, path, headers=headers or {})
    response = connection.getresponse()
    body = response.read().decode()
    connection.close()
    return HTTPStatus(response.status), body, response.headers


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/"),
        ("GET", "/no-such-page"),
        ("GET", LocalSiteServer.build_state_path),
        ("HEAD", "/"),
        ("POST", "/"),
        ("POST", LocalSiteServer.private_answers_path),
    ],
)
def test_no_other_page_can_frame_an_answer_of_the_server(
    server: LocalSiteServer, method: str, path: str
):
    """
    Another site could else have its reader press the buttons of the page in its frame.
    """
    server.site.refresh()
    connection = http.client.HTTPConnection(*server.server_address)
    connection.request(method, path)
    headers = connection.getresponse().headers
    connection.close()

    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Content-Security-Policy"] == "frame-ancestors 'none'"


def test_the_server_listens_on_the_loopback_address_only(server: LocalSiteServer):
    """
    The server binds 127.0.0.1, so no other computer reaches it.
    """
    assert server.server_address[0] == "127.0.0.1"


def test_a_page_view_serves_the_built_page_with_a_refresh_button(
    server: LocalSiteServer,
):
    """
    A page is served from the build with the local site's Refresh button added.
    """
    status, body, _ = request(server)

    assert status == HTTPStatus.OK
    assert "build 1" in body
    assert '<button type="submit">Refresh</button>' in body


def test_refreshing_rebuilds_and_returns_to_the_page(server: LocalSiteServer):
    """
    Posting the Refresh form builds anew and redirects back to the page.
    """
    request(server)

    status, _, headers = request(server, "POST", "/")

    assert (status, headers["Location"]) == (HTTPStatus.SEE_OTHER, "/")
    assert "build 2" in request(server)[1]


def test_a_refresh_answers_at_once_and_the_page_says_it_is_rebuilding(
    server: LocalSiteServer,
):
    """
    Refresh returns before the rebuild finishes; until then the page serves the last
    build and says a newer one is on its way.
    """
    request(server)
    server.site.start_rebuild = HeldRebuilds()

    status, _, _ = request(server, "POST", "/")
    _, body, _ = request(server)

    assert status == HTTPStatus.SEE_OTHER
    assert "build 1" in body
    assert "Rebuilding" in body


def test_a_refresh_never_redirects_off_the_site(server: LocalSiteServer):
    """
    A path that would read as another host still redirects within the site.
    """
    _, _, headers = request(server, "POST", "//elsewhere.example/")

    assert headers["Location"] == "/elsewhere.example/"


def test_a_failed_build_is_shown_on_the_page(
    server: LocalSiteServer, numbered_build: NumberedBuild
):
    """
    A failed rebuild keeps the last build and shows the failure, escaped.
    """
    request(server)
    numbered_build.failure = "<GitHub> is unreachable"

    request(server, "POST", "/")
    _, body, _ = request(server)

    assert "build 1" in body
    assert "&lt;GitHub&gt; is unreachable" in body


def test_with_no_build_yet_the_failure_is_served(
    server: LocalSiteServer, numbered_build: NumberedBuild
):
    """
    Before any build succeeds, the failure is served as unavailable.
    """
    numbered_build.failure = "no credential"

    status, body, _ = request(server)

    assert status == HTTPStatus.SERVICE_UNAVAILABLE
    assert "no credential" in body


def test_a_request_naming_another_host_is_refused(
    server: LocalSiteServer, numbered_build: NumberedBuild
):
    """
    A request whose ``Host`` is not this server is refused before it builds anything.
    """
    status, _, _ = request(server, headers={"Host": "elsewhere.example"})

    assert (status, numbered_build.runs) == (HTTPStatus.MISDIRECTED_REQUEST, 0)


def test_a_refresh_from_another_origin_is_refused(
    server: LocalSiteServer, numbered_build: NumberedBuild
):
    """
    A Refresh posted by another site's page is refused before it builds anything.
    """
    status, _, _ = request(
        server, "POST", "/", headers={"Origin": "http://elsewhere.example"}
    )

    assert (status, numbered_build.runs) == (HTTPStatus.FORBIDDEN, 0)


def test_a_missing_page_is_not_found_and_no_directory_is_listed(
    server: LocalSiteServer,
):
    """
    A path the build has no page for is not found, never a directory listing.
    """
    request(server)

    assert request(server, path="/missing/")[0] == HTTPStatus.NOT_FOUND


def test_a_head_request_reads_the_build_never_the_working_directory(
    server: LocalSiteServer,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Asking only for a file's headers answers from the build as a page view does, so no
    file outside it is described.
    """
    outside = tmp_path_factory.mktemp("outside")
    TextFile(path=outside / "secret.txt").write(text="not the site's")
    monkeypatch.chdir(outside)
    request(server)

    statuses = (request(server, "HEAD", "/secret.txt")[0], request(server, "HEAD")[0])

    assert statuses == (HTTPStatus.NOT_FOUND, HTTPStatus.OK)


# %% reading GitHub for the pages


@dataclass(kw_only=True)
class RecordedGitHub(GitHubAttemptReader):
    """
    Answers every read with :attr:`answer`, keeping each path read.
    """

    answer: GitHubResponse = field(
        default_factory=lambda: GitHubResponse(body={"number": 7, "state": "open"})
    )
    """
    What every read is answered with.
    """

    paths: list[str] = field(default_factory=list)
    """
    Every path read, first first.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        self.paths.append(path)
        return self.answer


@pytest.fixture
def github() -> RecordedGitHub:
    """
    GitHub, answering every read with one open pull request.
    """
    return RecordedGitHub()


@pytest.fixture
def reading_server(
    numbered_build: NumberedBuild, github: RecordedGitHub, tmp_path: Path
) -> Iterator[LocalSiteServer]:
    """
    :return: A server reading GitHub through :func:`github`, on a free port.
    """
    server = LocalSiteServer(
        site=LocalSite(
            site_build=numbered_build,
            directory=tmp_path,
            clock=SettableClock(),
            start_rebuild=run_at_once,
        ),
        port=0,
        github=github,
    )
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield server
    server.shutdown()
    thread.join()
    server.server_close()


def test_a_pull_request_is_read_from_github_for_the_page(
    reading_server: LocalSiteServer, github: RecordedGitHub
):
    """
    A page's read of one pull request is answered with what GitHub answers the server,
    so a private repository's state is as current as a public one's.
    """
    pull_request = PullRequestReference(
        repository=Repository(owner="owner", name="private"), number=7
    )
    path = f"/{LocalSiteServer.github_api_path}/{pull_request.repository.pull_request_path(number=7)}"

    status, body, _ = request(reading_server, path=path)

    assert (status, json.loads(body)) == (HTTPStatus.OK, github.answer.body)
    assert github.paths == [pull_request.repository.pull_request_path(number=7)]


def test_a_listing_is_read_with_only_the_listing_parameters(
    reading_server: LocalSiteServer, github: RecordedGitHub
):
    """
    A page's read of a repository's pull requests passes on only which state, how many
    and which page; any other parameter is dropped.
    """
    repository = Repository(owner="owner", name="private")
    query = urlencode(
        {
            ListingParameter.STATE: PullRequestListState.ALL.state_parameter_value,
            ListingParameter.PAGE_SIZE: 100,
            PageParameter.PAGE: 2,
        }
    )
    path = (
        f"/{LocalSiteServer.github_api_path}/{repository.pull_requests_path}"
        f"?{query}&access_token=stolen"
    )

    request(reading_server, path=path)

    assert github.paths == [f"{repository.pull_requests_path}?{query}"]


def test_a_read_of_anything_but_pull_requests_is_refused(
    reading_server: LocalSiteServer, github: RecordedGitHub
):
    """
    The server reads GitHub only for pull requests, so no page can read the user's other
    data with their login.
    """
    status, _, _ = request(
        reading_server, path=f"/{LocalSiteServer.github_api_path}/user"
    )

    assert (status, github.paths) == (HTTPStatus.NOT_FOUND, [])


def test_a_read_github_refuses_is_refused_the_same_way(
    reading_server: LocalSiteServer, github: RecordedGitHub
):
    """
    A pull request GitHub will not show is answered with GitHub's own status.
    """
    github.answer = GitHubResponse(
        body=None,
        failure=GitHubRequestFailed.from_status(
            status=HTTPStatus.NOT_FOUND,
            detail="Not Found",
            method=HttpMethod.GET,
            path="repos/owner/private/pulls/7",
            credential_origin=GitHubCredentialVariable.GH_TOKEN,
        ),
    )
    path = (
        f"/{LocalSiteServer.github_api_path}/"
        f"{Repository(owner='owner', name='private').pull_request_path(number=7)}"
    )

    assert request(reading_server, path=path)[0] == HTTPStatus.NOT_FOUND


# %% a newer release


def test_a_page_names_a_newer_release_than_the_one_serving_it(
    numbered_build: NumberedBuild, tmp_path: Path
):
    """
    A viewer learns from the page itself that the site runs an older release.
    """
    notice = ReleaseNotice(
        served_release=ReleaseVersion(major=4, minor=7, patch=0),
        published=FixedReleases(
            git=None, remote="", newest=ReleaseVersion(major=4, minor=8, patch=0)
        ),
    )
    notice.check()
    server = LocalSiteServer(
        site=LocalSite(
            site_build=numbered_build,
            directory=tmp_path,
            clock=SettableClock(),
            start_rebuild=run_at_once,
        ),
        port=0,
        release_notice=notice,
    )
    thread = threading.Thread(target=server.serve_forever)
    thread.start()

    _, body, _ = request(server)

    server.shutdown()
    thread.join()
    server.server_close()
    assert f"basstler {notice.newer_release} is out" in body
    assert f"this site runs {notice.served_release}" in body


# %% where the build's status goes


def test_the_build_status_opens_the_page_body_so_it_covers_nothing():
    """
    The status is the first thing in the page's body, above the content and in its flow.
    """
    page = BuiltPage(markup="<html><body><main>plans</main></body></html>")

    assert page.add_build_status(build_status="<form>status</form>") == (
        "<html><body><form>status</form><main>plans</main></body></html>"
    )


def test_the_build_status_opens_a_page_without_a_body_tag():
    """
    A page without a body tag starts with the status.
    """
    assert BuiltPage(markup="plans").add_build_status(
        build_status="<form>status</form>"
    ) == ("<form>status</form>plans")


# %% updating to a newer release from the page


@dataclass(kw_only=True)
class UpdatingSite:
    """
    A server telling of a newer release, whose page may update the site to it.
    """

    server: LocalSiteServer
    """
    The server, answering on a thread of its own.
    """

    started: list[Callable[[], None]]
    """
    The updates the server started, held instead of run.
    """


def serve_with_newer_release(
    numbered_build: NumberedBuild,
    tmp_path: Path,
    update: ReleaseUpdate | None,
    session_plugin: SessionPluginRecord | None = None,
) -> LocalSiteServer:
    """
    :param session_plugin: The plugin the last session recorded, ``None`` for none.
    :return: A server on a free port that knows of a newer release than its own.
    """
    plugin_record = tmp_path / BasstlerHomeFile.SESSION_PLUGIN
    if session_plugin is not None:
        session_plugin.write(path=plugin_record)
    notice = ReleaseNotice(
        served_release=ReleaseVersion(major=4, minor=7, patch=0),
        published=FixedReleases(
            git=None, remote="", newest=ReleaseVersion(major=4, minor=8, patch=0)
        ),
        plugin_record=plugin_record,
    )
    notice.check()
    return LocalSiteServer(
        site=LocalSite(
            site_build=numbered_build,
            directory=tmp_path,
            clock=SettableClock(),
            start_rebuild=run_at_once,
        ),
        port=0,
        release_notice=notice,
        release_update=update,
    )


@contextmanager
def answering(server: LocalSiteServer) -> Iterator[LocalSiteServer]:
    """
    :return: *server*, answering on a thread of its own until the block ends.
    """
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield server
    server.shutdown()
    thread.join()
    server.server_close()


@pytest.fixture
def updating_site(
    numbered_build: NumberedBuild, tmp_path: Path
) -> Iterator[UpdatingSite]:
    """
    A server that may update itself, holding the updates it starts.
    """
    started: list[Callable[[], None]] = []
    update = ReleaseUpdate(
        installer=ReleaseInstaller(
            service=SystemdUserService(
                command=ProgramCall(program=sys.executable),
                unit_directory=tmp_path / "units",
                search_path="",
            ),
            uv=tmp_path / "uv",
            environment=ServiceEnvironment(directory=tmp_path / "plan-site"),
            move_arguments=(),
        ),
        start_installing=started.append,
    )
    server = serve_with_newer_release(numbered_build, tmp_path, update)
    with answering(server):
        yield UpdatingSite(server=server, started=started)


def post_update(
    server: LocalSiteServer, token: str, origin: str | None
) -> tuple[HTTPStatus, http.client.HTTPMessage]:
    """
    :param origin: The page the post says it came from, ``None`` for none.
    :return: The status and headers of a post of the Update button from the page
        ``/repo/``.
    """
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    if origin is not None:
        headers["Origin"] = origin
    connection = http.client.HTTPConnection(*server.server_address)
    connection.request(
        "POST",
        LocalSiteServer.release_update_path,
        body=urlencode(
            {ReleaseUpdateField.TOKEN: token, ReleaseUpdateField.PAGE: "/repo/"}
        ),
        headers=headers,
    )
    response = connection.getresponse()
    response.read()
    connection.close()
    return HTTPStatus(response.status), response.headers


def test_the_page_offers_to_update_with_the_server_token(updating_site: UpdatingSite):
    """
    The Update button posts the token only this server's pages carry.
    """
    _, body, _ = request(updating_site.server)

    assert f'formaction="{LocalSiteServer.release_update_path}"' in body
    assert f'value="{updating_site.server.form_token}"' in body


def test_the_page_says_how_to_update_the_plugin(updating_site: UpdatingSite):
    """
    The plugin, which the site cannot update, is updated by the commands the page shows.
    """
    _, body, _ = request(updating_site.server)

    assert all(f"<code>{command}</code>" in body for command in PluginUpdateCommand)


def test_posting_the_update_with_the_token_starts_it_and_returns_to_the_page(
    updating_site: UpdatingSite,
):
    """
    The update starts in the background, and the browser goes back to its page.
    """
    server = updating_site.server
    origin = LocalSiteServer.url_on_port(port=server.server_port)

    status, headers = post_update(server, server.form_token, origin)

    assert (status, headers["Location"]) == (HTTPStatus.SEE_OTHER, "/repo/")
    assert (len(updating_site.started), server.release_update.release) == (
        1,
        server.release_notice.newer_release,
    )


def test_the_page_says_the_update_is_installing(updating_site: UpdatingSite):
    """
    While the release installs, the page says so instead of offering the button again.
    """
    server = updating_site.server
    post_update(
        server, server.form_token, LocalSiteServer.url_on_port(port=server.server_port)
    )

    _, body, _ = request(server)

    assert f"Installing basstler {server.release_notice.newer_release}" in body
    assert LocalSiteServer.release_update_path not in body


@pytest.mark.parametrize(
    ("token", "origin"),
    [
        ("forged", "own"),
        ("own", None),
        ("own", "http://elsewhere.example"),
    ],
)
def test_an_update_post_not_from_the_page_is_refused(
    updating_site: UpdatingSite, token: str, origin: str | None
):
    """
    A post without the server's token, without an origin or from another site starts
    nothing.
    """
    server = updating_site.server
    own_origin = LocalSiteServer.url_on_port(port=server.server_port).rstrip("/")

    status, _ = post_update(
        server,
        server.form_token if token == "own" else token,
        own_origin if origin == "own" else origin,
    )

    assert (status, updating_site.started) == (HTTPStatus.FORBIDDEN, [])


def test_a_site_that_cannot_update_itself_refuses_the_update_and_offers_none(
    numbered_build: NumberedBuild, tmp_path: Path
):
    """
    A site run by hand, not as the installed service, tells how to update instead.
    """
    with answering(serve_with_newer_release(numbered_build, tmp_path, None)) as server:
        _, body, _ = request(server)
        status, _ = post_update(
            server,
            server.form_token,
            LocalSiteServer.url_on_port(port=server.server_port),
        )

    assert LocalSiteServer.release_update_path not in body
    assert status == HTTPStatus.NOT_FOUND


def test_the_page_shows_why_an_update_failed(
    numbered_build: NumberedBuild, tmp_path: Path
):
    """
    A failed step's output is shown, and the button offered again.
    """
    update = ReleaseUpdate(
        installer=ReleaseInstaller(
            service=SystemdUserService(
                command=ProgramCall(program=sys.executable),
                unit_directory=tmp_path / "units",
                search_path="",
            ),
            uv=tmp_path / "missing-uv",
            environment=ServiceEnvironment(directory=tmp_path / "plan-site"),
            move_arguments=(),
        ),
        start_installing=run_at_once,
    )
    update.state = UpdateState.FAILED
    update.failure = "no matching distribution"
    with answering(
        serve_with_newer_release(numbered_build, tmp_path, update)
    ) as server:
        _, body, _ = request(server)

    assert "no matching distribution" in body
    assert LocalSiteServer.release_update_path in body


# %% a plugin behind the site


def updatable_release_update(tmp_path: Path) -> ReleaseUpdate:
    """
    :return: An update that is offered, holding what it starts.
    """
    return ReleaseUpdate(
        installer=ReleaseInstaller(
            service=SystemdUserService(
                command=ProgramCall(program=sys.executable),
                unit_directory=tmp_path / "units",
                search_path="",
            ),
            uv=tmp_path / "uv",
            environment=ServiceEnvironment(directory=tmp_path / "plan-site"),
            move_arguments=(),
        ),
        start_installing=lambda update: None,
    )


@pytest.mark.parametrize(
    ("plugin_release", "says_behind"),
    [
        (ReleaseVersion(major=4, minor=6, patch=0), True),
        (ReleaseVersion(major=4, minor=7, patch=0), False),
        (None, False),
    ],
    ids=["older", "same", "no release"],
)
def test_a_page_says_when_the_sessions_plugin_runs_an_older_release_than_the_site(
    numbered_build: NumberedBuild,
    tmp_path: Path,
    plugin_release: ReleaseVersion | None,
    says_behind: bool,
):
    """
    The site names both releases when the plugin sessions run is behind it.
    """
    plugin = SessionPluginRecord(PluginSource.MARKETPLACE, plugin_release)
    server = serve_with_newer_release(numbered_build, tmp_path, None, plugin)
    with answering(server):
        _, body, _ = request(server)

    behind = (
        f"This site runs basstler {server.release_notice.served_release}, but your "
        f"sessions' plugin runs {plugin_release}"
    )
    assert (behind in body) is says_behind


@pytest.mark.parametrize(
    ("source", "step"),
    [
        (PluginSource.ACCOUNT_COPY, "catalog is republished"),
        (PluginSource.CLOUD, "catalog is republished"),
        (PluginSource.CHECKOUT, "It runs from a basstler checkout: pull it."),
        (PluginSource.MARKETPLACE, f"<code>{PluginUpdateCommand.PLUGIN}</code>"),
        (PluginSource.DIRECTORY, "install it from the basstler marketplace"),
    ],
)
def test_the_plugin_is_told_to_update_the_way_its_source_updates(
    numbered_build: NumberedBuild, tmp_path: Path, source: PluginSource, step: str
):
    """
    Each kind of plugin installation gets the step that updates it.
    """
    plugin = SessionPluginRecord(source, ReleaseVersion(major=4, minor=6, patch=0))
    server = serve_with_newer_release(numbered_build, tmp_path, None, plugin)
    with answering(server):
        _, body, _ = request(server)

    assert step in body


def test_an_account_copy_is_not_told_to_run_marketplace_commands(
    numbered_build: NumberedBuild, tmp_path: Path
):
    """
    Commands of a marketplace would not reach the copy the account syncs.
    """
    plugin = SessionPluginRecord(
        source=PluginSource.ACCOUNT_COPY,
        release=ReleaseVersion(major=4, minor=7, patch=0),
    )
    server = serve_with_newer_release(numbered_build, tmp_path, None, plugin)
    with answering(server):
        _, body, _ = request(server)

    assert PluginUpdateCommand.PLUGIN not in body


def test_the_update_button_warns_before_moving_the_site_past_the_plugin(
    numbered_build: NumberedBuild, tmp_path: Path
):
    """
    Updating to a release newer than the sessions' plugin asks to confirm first.
    """
    plugin = SessionPluginRecord(
        source=PluginSource.MARKETPLACE,
        release=ReleaseVersion(major=4, minor=7, patch=0),
    )
    server = serve_with_newer_release(
        numbered_build, tmp_path, updatable_release_update(tmp_path), plugin
    )
    with answering(server):
        _, body, _ = request(server)

    assert f"Your sessions' plugin runs {plugin.release}: updating moves" in body
    assert f'data-plugin-release="{plugin.release}"' in body


def test_the_update_button_asks_nothing_when_the_plugin_has_the_release(
    numbered_build: NumberedBuild, tmp_path: Path
):
    """
    A plugin already on the newer release is not left behind by the update.
    """
    plugin = SessionPluginRecord(
        source=PluginSource.MARKETPLACE,
        release=ReleaseVersion(major=4, minor=8, patch=0),
    )
    server = serve_with_newer_release(
        numbered_build, tmp_path, updatable_release_update(tmp_path), plugin
    )
    with answering(server):
        _, body, _ = request(server)

    assert "data-plugin-release" not in body


# %% reloading a page once the rebuild its view started finishes


def start_held_rebuild(server: LocalSiteServer) -> HeldRebuilds:
    """
    Serve the first build, then start a rebuild that waits for the test to run it.

    :return: The held rebuild.
    """
    request(server)
    held = HeldRebuilds()
    server.site.start_rebuild = held
    request(server, "POST", "/")
    return held


def test_the_build_state_names_the_served_build_and_a_running_rebuild(
    server: LocalSiteServer,
):
    """
    A page reads which build is served and that a newer one is being made.
    """
    start_held_rebuild(server)

    status, body, headers = request(server, path=LocalSiteServer.build_state_path)

    assert (status, headers["Content-Type"]) == (HTTPStatus.OK, "application/json")
    assert json.loads(body) == {
        LocalBuildStateField.SERVED_BUILD: server.site.current.name,
        LocalBuildStateField.REBUILDING: True,
        LocalBuildStateField.FAILURE: None,
    }


def test_a_page_served_with_no_rebuild_running_waits_for_none(server: LocalSiteServer):
    """
    Only a page served while a rebuild runs reads the build's state.
    """
    _, body, _ = request(server)

    assert LocalBuildAttribute.STATE_PATH not in body


@pytest.fixture
def polling_page(server: LocalSiteServer, browser_page: Page) -> Page:
    """
    :return: A browser page reaching :func:`server`, which tells its pages to read the
        build's state often.
    """
    server.rebuild_poll_interval = timedelta(milliseconds=50)
    browser_page.route(f"{server.url}**", lambda route: route.continue_())
    return browser_page


def test_a_page_served_while_rebuilding_reloads_once_the_rebuild_finishes(
    server: LocalSiteServer, polling_page: Page, numbered_build: NumberedBuild
):
    """
    The view that started a rebuild ends up showing what it built.
    """
    held = start_held_rebuild(server)
    polling_page.goto(server.url)
    expect(polling_page.locator("body")).to_contain_text(f"build {numbered_build.runs}")

    held.run()

    expect(polling_page.locator("body")).to_contain_text(f"build {numbered_build.runs}")
    expect(
        polling_page.locator(f"[{LocalBuildAttribute.REBUILDING_NOTE}]")
    ).to_have_count(0)


def test_a_page_whose_rebuild_failed_stays_and_says_why(
    server: LocalSiteServer, polling_page: Page, numbered_build: NumberedBuild
):
    """
    A failed rebuild leaves the page as it is and shows the failure on it.
    """
    held = start_held_rebuild(server)
    polling_page.goto(server.url)
    polling_page.evaluate("window.loadedBeforeTheRebuild = true")
    numbered_build.failure = "<GitHub> is unreachable"

    held.run()

    expect(
        polling_page.locator(f"[{LocalBuildAttribute.REBUILD_FAILURE}]")
    ).to_contain_text(numbered_build.failure)
    expect(
        polling_page.locator(f"[{LocalBuildAttribute.REBUILDING_NOTE}]")
    ).to_be_hidden()
    assert polling_page.evaluate("window.loadedBeforeTheRebuild") is True


def test_a_failed_rebuild_hides_the_failure_before_it(
    server: LocalSiteServer, polling_page: Page, numbered_build: NumberedBuild
):
    """
    Only the failure of the rebuild the page waited for is shown, not an older one.
    """
    request(server)
    numbered_build.failure = "an earlier failure"
    request(server, "POST", "/")
    held = HeldRebuilds()
    server.site.start_rebuild = held
    request(server, "POST", "/")
    polling_page.goto(server.url)
    numbered_build.failure = "the rebuild's failure"

    held.run()

    expect(
        polling_page.locator(f"[{LocalBuildAttribute.REBUILD_FAILURE}]")
    ).to_contain_text(numbered_build.failure)
    expect(
        polling_page.locator(f"[{LocalBuildAttribute.EARLIER_FAILURE}]")
    ).to_be_hidden()


# %% what the terminal shows


def test_a_reader_who_left_is_no_fault(
    server: LocalSiteServer, capsys: pytest.CaptureFixture[str]
):
    """
    A page closed while it loads prints no traceback in the terminal.
    """
    request(server)
    capsys.readouterr()
    reader, answering_end = socket.socketpair()
    reader.sendall(b"GET / HTTP/1.1\r\nHost: localhost:%d\r\n\r\n" % server.server_port)
    reader.close()

    server.process_request_thread(answering_end, server.server_address)

    assert "Traceback" not in capsys.readouterr().err


@pytest.mark.parametrize(
    "fault", [ValueError("the oven is broken"), ConnectionError("no way to GitHub")]
)
def test_a_fault_of_the_server_is_still_printed(
    server: LocalSiteServer,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    fault: Exception,
):
    """
    Also one of another connection than the reader's.
    """

    def fail(request: socket.socket, client_address: tuple[str, int]) -> None:
        """
        :raises Exception: Always.
        """
        raise fault

    monkeypatch.setattr(server, server.finish_request.__name__, fail)
    reader, answering_end = socket.socketpair()

    server.process_request_thread(answering_end, server.server_address)
    reader.close()

    assert str(fault) in capsys.readouterr().err
