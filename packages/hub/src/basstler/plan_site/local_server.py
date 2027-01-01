"""
Serving the locally built plan site on the loopback address.
"""

from __future__ import annotations

import json
import secrets
import socket
import sys
from dataclasses import dataclass, field, replace
from datetime import timedelta
from enum import StrEnum
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import override
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from markupsafe import Markup

from basstler.class_property import classproperty
from basstler.github.client import (
    GitHubAttemptReader,
    GitHubRestClient,
    PageParameter,
)
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.git_objects import EncodedContent
from basstler.github.repository import HasRepository, Repository
from basstler.github.repository_access import ListingParameter
from basstler.locations import ProjectLocation
from basstler.plan.model import PlanDocument
from basstler.plan_site.__main__ import SiteFile
from basstler.plan_site.build_progress import LatestProgress
from basstler.plan_site.item_records import PlanItemRecords
from basstler.plan_site.local_site import (
    LocalBuildAttribute,
    LocalBuildState,
    LocalBuildStateField,
    LocalSite,
    NoConnectionFailure,
)
from basstler.plan_site.locations import SiteTemplate
from basstler.plan_site.private_day.answer_desk import AnswerDesk, PostedAnswer
from basstler.plan_site.private_day.day_chooser import DayChooser
from basstler.plan_site.private_day.private_day import PrivateDay
from basstler.plan_site.private_day.private_day_panel import (
    PrivateDayAttribute,
    PrivateDayPanel,
    TodayMark,
)
from basstler.plan_site.release_notice import ReleaseNotice
from basstler.plan_site.release_update import (
    PluginUpdateCommand,
    ReleaseUpdate,
    UpdateState,
)
from basstler.render_common import TemplatePage
from basstler.setup.plugin_updates import PluginSource
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile

# %% the server


class ReleaseUpdateField(StrEnum):
    """
    The fields the page's Update button posts, the first of them every form of the page.
    """

    TOKEN = "token"
    """
    The server's :attr:`LocalSiteServer.form_token`, proving the post came from its page.
    """

    PAGE = "page"
    """
    The page posted from, which the browser is sent back to.
    """


class PageMarkup(StrEnum):
    """
    The markup of a built page the server looks for.
    """

    BODY_START = "<body>"
    """
    Where a page's body starts.
    """


@dataclass(frozen=True, kw_only=True)
class BuiltPage:
    """
    A page of the build, as the server sends it.
    """

    markup: str
    """
    The page's HTML.
    """

    def add_build_status(self, *, build_status: str) -> str:
        """
        :param build_status: The markup saying how current the build is.
        :return: The page with *build_status* first in its body, so it covers nothing.
        """
        opening, body_start, content = self.markup.partition(PageMarkup.BODY_START)
        if not body_start:
            return f"{build_status}{self.markup}"
        return f"{opening}{body_start}{build_status}{content}"

    def show_today(self, *, today: str) -> BuiltPage:
        """
        :param today: The markup of the owner's day as it is now, empty without one.
        :return: The page with it in place of the day it was built with, unchanged when
            there is none or it was built without one.
        """
        before, _, rest = self.markup.partition(TodayMark.START)
        _, end, after = rest.partition(TodayMark.END)
        if not today or not end:
            return self
        return replace(self, markup=f"{before}{today}{after}")


@dataclass(eq=False, kw_only=True)
class LocalSiteServer(ThreadingHTTPServer):
    """
    Serves a :class:`LocalSite`, refusing requests naming any other host.
    """

    site: LocalSite
    """
    The site to serve.
    """

    port: int
    """
    The port asked for, any free one when 0; :attr:`server_port` is the one it listens
    on.
    """

    github: GitHubAttemptReader = field(default_factory=GitHubRestClient)
    """
    What reads pull requests for the pages, as the viewer ``gh`` is logged in as.
    """

    release_notice: ReleaseNotice | None = None
    """
    What tells the pages of a newer release, ``None`` to tell them nothing.
    """

    release_update: ReleaseUpdate | None = None
    """
    What updates the site to the newer release, ``None`` where the site cannot update
    itself.
    """

    notes_branch_name: str = PersonalNotesSetting.BRANCH.default
    """
    The branch the served repositories keep their plans on, which a page's item records
    are read from.
    """

    answer_desk: AnswerDesk | None = None
    """
    What takes the owner's answers to their own day, ``None`` where nothing keeps them.
    """

    day_chooser: DayChooser | None = None
    """
    What chooses their day anew after an answer, ``None`` where only Refresh does.
    """

    latest_progress: LatestProgress = field(default_factory=LatestProgress)
    """
    What knows how far the running build is.
    """

    form_token: str = field(default_factory=partial(secrets.token_urlsafe, 32))
    """
    The secret the pages this server sends post back, so no other site can post to it.
    """

    rebuild_poll_interval: timedelta = timedelta(seconds=3)
    """
    How long a page served while the site rebuilds waits between two reads of the
    build's state.
    """

    def __post_init__(self) -> None:
        """Bind the server to :attr:`loopback_address` and :attr:`port`."""
        super().__init__((self.loopback_address, self.port), LocalSiteRequestHandler)

    @override
    def finish_request(
        self, request: socket.socket, client_address: tuple[str, int]
    ) -> None:
        """
        Answer *request* as :meth:`ThreadingHTTPServer.finish_request` does, naming the
        handler's fields.
        """
        LocalSiteRequestHandler(
            request=request, client_address=client_address, server=self
        )

    @override
    def handle_error(
        self, request: socket.socket, client_address: tuple[str, int]
    ) -> None:
        """
        :meth:`ThreadingHTTPServer.handle_error`, silent about a reader who left.
        """
        if isinstance(
            sys.exception(),
            (BrokenPipeError, ConnectionResetError, ConnectionAbortedError),
        ):
            return
        super().handle_error(request, client_address)

    @classproperty
    def loopback_address(cls) -> str:
        """
        The only address the site is served on, so no other computer reaches it.
        """
        return "127.0.0.1"

    @classproperty
    def github_api_path(cls) -> str:
        """
        The path under which the server answers the pages' reads of GitHub's API.
        """
        return "github-api"

    @classproperty
    def build_state_path(cls) -> str:
        """
        The path a page reads the :class:`LocalBuildState` from.
        """
        return "/local-build"

    @classproperty
    def build_progress_path(cls) -> str:
        """
        The path a page reads the markup of how far the build is from.
        """
        return "/local-build-progress"

    @classproperty
    def release_update_path(cls) -> str:
        """
        The path the page's Update button posts to.
        """
        return "/release-update"

    @classproperty
    def private_answers_path(cls) -> str:
        """
        The path an answer of the owner is posted to.
        """
        return "/private-answers"

    @classproperty
    def private_day_path(cls) -> str:
        """
        The path the day that follows from the answers is asked for at.
        """
        return "/private-day"

    @classmethod
    def api_root_under(cls, *, site_url: str) -> str:
        """
        :param site_url: The address the site is served from.
        :return: Where its pages read GitHub's API, through this server.
        """
        return f"{site_url.rstrip('/')}/{cls.github_api_path}"

    @classmethod
    def url_on_port(cls, *, port: int) -> str:
        """
        :param port: The port the site is served from.
        :return: The address the site is served from.
        """
        return f"http://{cls.loopback_address}:{port}/"

    @classmethod
    def port_is_taken(cls, *, port: int) -> bool:
        """
        :return: Whether a server already listens on *port* of the loopback address.
        """
        with socket.socket() as probe:
            return probe.connect_ex((cls.loopback_address, port)) == 0

    @property
    def url(self) -> str:
        """
        The address the site is served from.
        """
        return self.url_on_port(port=self.server_port)

    @property
    def hosts(self) -> frozenset[str]:
        """
        The ``Host`` headers a request on this computer names the server with.
        """
        return frozenset(
            f"{host}:{self.server_port}"
            for host in (self.loopback_address, "localhost")
        )


# %% reading GitHub for a page


@dataclass(frozen=True, kw_only=True)
class PagePullRequestRead:
    """
    A page's read of a pull request or a repository's pull requests: with
    :class:`PlanItemRecordsRead`, the only reads of GitHub the server makes for a page,
    so no page reads anything else with the login.
    """

    path: str
    """
    The REST path read, relative to GitHub's API.
    """

    @classproperty
    def listing_parameters(cls) -> frozenset[str]:
        """
        The query parameters a listing is read with; any other is dropped.
        """
        return frozenset(
            (ListingParameter.STATE, ListingParameter.PAGE_SIZE, PageParameter.PAGE)
        )

    @classmethod
    def from_request(cls, *, request_path: str) -> PagePullRequestRead | None:
        """
        :param request_path: The path a page asked the server for, under
            :attr:`LocalSiteServer.github_api_path`.
        :return: The read it asks for, ``None`` when it is no pull request read.
        """
        address = urlsplit(request_path)
        path = address.path.removeprefix(f"/{LocalSiteServer.github_api_path}/")
        words = path.split("/")
        if len(words) < 3 or not Repository.is_full_name(text=f"{words[1]}/{words[2]}"):
            return None
        repository = Repository.parse(text=f"{words[1]}/{words[2]}")
        if path == repository.pull_requests_path:
            kept = [
                (key, value)
                for key, value in parse_qsl(address.query)
                if key in cls.listing_parameters
            ]
            return cls(path=f"{path}?{urlencode(kept)}")
        number = words[-1]
        if number.isdigit() and path == repository.pull_request_path(
            number=int(number)
        ):
            return cls(path=path)
        return None


@dataclass(frozen=True, kw_only=True)
class PlanItemRecordsRead(HasRepository):
    """
    A page's read of its plan's item records, answered from the plan's manifest as the
    notes branch holds it now.
    """

    plan_directory_name: str
    """
    The plan's directory on the notes branch, which its page is served under.
    """

    @classmethod
    def from_request(cls, *, request_path: str) -> PlanItemRecordsRead | None:
        """
        :param request_path: The path a page asked the server for.
        :return: The read it asks for, ``None`` when it asks for no plan's item records.
        """
        words = unquote(urlsplit(request_path).path).strip("/").split("/")
        if len(words) != 4 or words[3] != SiteFile.ITEM_RECORDS.as_posix():
            return None
        owner, name, plan_directory_name, _ = words
        if plan_directory_name.startswith(".") or not Repository.is_full_name(
            text=f"{owner}/{name}"
        ):
            return None
        return cls(
            repository=Repository(owner=owner, name=name),
            plan_directory_name=plan_directory_name,
        )

    def manifest_path(self, *, notes_branch_name: str) -> str:
        """
        :param notes_branch_name: The branch the repository keeps its plans on.
        :return: The REST path of the plan's manifest on that branch.
        """
        manifest = (
            ProjectLocation.PLANS / self.plan_directory_name / PlanDocument.MANIFEST
        )
        return self.repository.contents_path(
            file_path=manifest.as_posix(), revision=notes_branch_name
        )


# %% answering a request


@dataclass(eq=False, kw_only=True)
class LocalSiteRequestHandler(SimpleHTTPRequestHandler):
    """
    Answers a page view with a current build, and a form post by building anew.
    """

    request: socket.socket
    """
    The connection the request came on.
    """

    client_address: tuple[str, int]
    """
    The address it came from.
    """

    server: LocalSiteServer
    """
    The server this request came to, holding the site it serves.
    """

    def __post_init__(self) -> None:
        """
        Answer the request, as :class:`SimpleHTTPRequestHandler`'s constructor does.
        """
        # Files are served only from the current build, which each request names.
        super().__init__(self.request, self.client_address, self.server, directory=None)

    @override
    def parse_request(self) -> bool:
        """
        Refuse, as :meth:`SimpleHTTPRequestHandler.parse_request` does not, a ``Host``
        naming another server.
        """
        if not super().parse_request():
            return False
        # A page of another site resolving its name to this computer must not read ours.
        if self.headers.get("Host") not in self.server.hosts:
            self.send_error(HTTPStatus.MISDIRECTED_REQUEST)
            return False
        return True

    @override
    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        """
        Leave out what an open page asks again and again, which would bury the steps.
        """
        if self.path in (
            LocalSiteServer.build_state_path,
            LocalSiteServer.build_progress_path,
        ):
            return
        super().log_request(code, size)

    @override
    def end_headers(self) -> None:
        """
        Forbid caching, so a page is never older than the build, and framing, so no
        other site can have its reader press a button here.
        """
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        super().end_headers()

    @override
    def do_GET(self) -> None:
        """
        Rebuild a stale site before serving a page, and add the build's status to it.
        """
        path = urlsplit(self.path).path
        if path.startswith(f"/{LocalSiteServer.github_api_path}/"):
            self.send_github_read(
                read=PagePullRequestRead.from_request(request_path=self.path)
            )
            return
        if path == LocalSiteServer.build_state_path:
            self.send_json(body=self.server.site.state.to_json())
            return
        if path == LocalSiteServer.build_progress_path:
            self.send_text(
                status=HTTPStatus.OK,
                content_type="text/html; charset=utf-8",
                text=self.build_progress_markup(),
            )
            return
        item_records = self.live_item_records(
            read=PlanItemRecordsRead.from_request(request_path=self.path)
        )
        if item_records is not None:
            self.send_json(body=item_records.to_json())
            return
        is_page = path.endswith(("/", f"/{SiteFile.PAGE.as_posix()}"))
        if is_page and not self.server.site.is_making_first_build:
            self.server.site.refresh_if_stale()
        # Taken before the build is chosen, so the page is never older than it says.
        state = self.server.site.state
        if self.server.site.current is None:
            self.send_page(
                status=HTTPStatus.SERVICE_UNAVAILABLE,
                page=self.first_page(state=state),
                state=state,
            )
            return
        self.directory = str(self.server.site.current)
        file = Path(self.translate_path(self.path))
        if is_page and path.endswith("/"):
            file /= SiteFile.PAGE
        if is_page and file.is_file():
            self.send_page(
                status=HTTPStatus.OK, page=TextFile(path=file).read(), state=state
            )
            return
        super().do_GET()

    @override
    def do_HEAD(self) -> None:
        """
        Describe a file of the current build, never one outside it.
        """
        if self.server.site.current is None:
            self.send_error(HTTPStatus.SERVICE_UNAVAILABLE)
            return
        self.directory = str(self.server.site.current)
        super().do_HEAD()

    def do_POST(self) -> None:
        """
        Start updating to a newer release when the page's Update button asks, else
        start building the site anew, and send the browser back to the page it posted
        from without waiting for either.
        """
        origin = self.headers.get("Origin")
        if origin is not None and urlsplit(origin).netloc not in self.server.hosts:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if urlsplit(self.path).path == LocalSiteServer.release_update_path:
            self.start_release_update(origin=origin)
            return
        if urlsplit(self.path).path == LocalSiteServer.private_answers_path:
            self.take_private_answer(origin=origin)
            return
        if urlsplit(self.path).path == LocalSiteServer.private_day_path:
            self.choose_private_day(origin=origin)
            return
        self.server.site.refresh_on_request()
        self.send_back_to(page=self.path)

    def start_release_update(self, *, origin: str | None) -> None:
        """
        Start updating to the newer release, if the post carries the server's token.

        :param origin: The page the post names as its origin, ``None`` when it names
            none, which a browser's post always does.
        """
        update = self.server.release_update
        notice = self.server.release_notice
        newer = None if notice is None else notice.newer_release
        if update is None or newer is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        posted = self.fields_posted_by_page(origin=origin)
        if posted is None:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        update.start(release=newer)
        self.send_back_to(page=posted.get(ReleaseUpdateField.PAGE, "/"))

    def take_private_answer(self, *, origin: str | None) -> None:
        """
        Store an answer of the owner, if the post carries the server's token, and answer
        with the line to show then; a conflict when the day does not take it.

        :param origin: As :meth:`start_release_update` takes it.
        """
        desk = self.server.answer_desk
        if desk is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        posted = self.fields_posted_by_page(origin=origin)
        if posted is None:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        line = desk.take(posted=PostedAnswer.from_json(data=posted))
        if line is None:
            self.send_error(HTTPStatus.CONFLICT)
            return
        self.send_text(
            status=HTTPStatus.OK, content_type="text/plain; charset=utf-8", text=line
        )

    def choose_private_day(self, *, origin: str | None) -> None:
        """
        Choose the owner's day anew, if the post carries the server's token, and answer
        with its markup; a conflict when only a Refresh can.

        :param origin: As :meth:`start_release_update` takes it.
        """
        chooser = self.server.day_chooser
        if chooser is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if self.fields_posted_by_page(origin=origin) is None:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if not chooser.choose():
            self.send_error(HTTPStatus.CONFLICT)
            return
        self.send_text(
            status=HTTPStatus.OK,
            content_type="text/html; charset=utf-8",
            text=f"{self.today_markup()}{self.private_answers_markup()}",
        )

    def fields_posted_by_page(self, *, origin: str | None) -> dict[str, str] | None:
        """
        :param origin: As :meth:`start_release_update` takes it.
        :return: What the form of a page posts, ``None`` when the post names no origin
            or lacks the server's token.
        """
        length = int(self.headers.get("Content-Length") or 0)
        posted = dict(parse_qsl(self.rfile.read(length).decode()))
        token = posted.get(ReleaseUpdateField.TOKEN, "").encode()
        if origin is None or not secrets.compare_digest(
            token, self.server.form_token.encode()
        ):
            return None
        return posted

    def send_back_to(self, *, page: str) -> None:
        """
        :param page: The path of a page of the site to send the browser to.
        """
        self.send_response(HTTPStatus.SEE_OTHER)
        # One leading slash only: two, or a backslash, would send the browser elsewhere.
        self.send_header("Location", f"/{page.lstrip('/\\')}")
        self.send_header("Content-Length", "0")
        self.end_headers()

    @override
    def list_directory(self, path: str) -> None:
        """
        Refuse to list a directory, unlike
        :meth:`SimpleHTTPRequestHandler.list_directory`.
        """
        self.send_error(HTTPStatus.NOT_FOUND)

    def send_github_read(self, *, read: PagePullRequestRead | None) -> None:
        """
        Answer a page's read of GitHub with what GitHub answers the server.

        :param read: The read, ``None`` when the page asked for anything else.
        """
        if read is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        response = self.server.github.attempt_get(path=read.path)
        if isinstance(response.failure, GitHubRequestFailed):
            self.send_error(response.failure.status)
            return
        if response.failure is not None:
            self.send_error(HTTPStatus.BAD_GATEWAY)
            return
        self.send_json(body=response.body)

    def live_item_records(
        self, *, read: PlanItemRecordsRead | None
    ) -> PlanItemRecords | None:
        """
        :param read: The page's read of its item records, ``None`` when it asked for
            anything else.
        :return: The records the notes branch states now, ``None`` when GitHub does not
            answer, so the page is answered with the build's.
        """
        if read is None:
            return None
        response = self.server.github.attempt_get(
            path=read.manifest_path(notes_branch_name=self.server.notes_branch_name)
        )
        if response.failure is not None:
            return None
        manifest = EncodedContent.from_json(data=response.body)
        return PlanItemRecords.from_manifest(manifest_text=manifest.text)

    def send_json(self, *, body: object) -> None:
        """
        :param body: What to answer with, written as JSON.
        """
        self.send_text(
            status=HTTPStatus.OK, content_type="application/json", text=json.dumps(body)
        )

    def send_page(
        self, *, status: HTTPStatus, page: str, state: LocalBuildState
    ) -> None:
        """
        :param status: The answer's status.
        :param page: The built page, which the build's status is added to.
        :param state: The site's build state, taken before the page's build was chosen.
        """
        site = self.server.site
        build_status = TemplatePage.render_named_template(
            template_name=SiteTemplate.LOCAL_BUILD_STATUS.name,
            built_at=(
                site.built_at.astimezone().strftime("%Y-%m-%d %H:%M:%S")
                if site.built_at is not None
                else None
            ),
            served_build=state.served_build,
            failure=state.failure,
            does_build_lack_connection=isinstance(state.failure, NoConnectionFailure),
            refresh_failure=site.refresh_failure,
            does_refresh_lack_connection=isinstance(
                site.refresh_failure, NoConnectionFailure
            ),
            is_todays_list_kept=site.has_todays_build,
            rebuilding=state.rebuilding,
            makes_day_anew=site.requested_build is not None,
            kept_day=self.kept_day,
            build_state_path=LocalSiteServer.build_state_path,
            build_progress_path=LocalSiteServer.build_progress_path,
            build_progress=Markup(self.build_progress_markup()),
            poll_milliseconds=round(
                self.server.rebuild_poll_interval / timedelta(milliseconds=1)
            ),
            reload_script_template=SiteTemplate.LOCAL_BUILD_RELOAD_SCRIPT.name,
            build_state_field=LocalBuildStateField,
            release_notice=self.server.release_notice,
            release_update=self.server.release_update,
            update_state=UpdateState,
            update_field=ReleaseUpdateField,
            update_path=LocalSiteServer.release_update_path,
            form_token=self.server.form_token,
            page_path=self.path,
            plugin_update_command=PluginUpdateCommand,
            plugin_source=PluginSource,
            local_build_attribute=LocalBuildAttribute,
        )
        built = BuiltPage(markup=page)
        if self.is_hub_page:
            built = built.show_today(today=self.today_markup())
            build_status += self.private_answers_markup()
        self.send_text(
            status=status,
            content_type="text/html; charset=utf-8",
            text=built.add_build_status(build_status=build_status),
        )

    def first_page(self, *, state: LocalBuildState) -> str:
        """
        :param state: The site's build state.
        :return: The page to show while there is no build to serve.
        """
        return TemplatePage.render_named_template(
            template_name=SiteTemplate.LOCAL_FIRST_PAGE.name,
            stylesheet_template=SiteTemplate.STYLESHEET.name,
            rebuilding=state.rebuilding,
            build_progress_path=LocalSiteServer.build_progress_path,
            build_progress=Markup(self.build_progress_markup()),
            local_build_attribute=LocalBuildAttribute,
        )

    def build_progress_markup(self) -> str:
        """
        :return: How far the running build is and what it could not read.
        """
        site = self.server.site
        return TemplatePage.render_named_template(
            template_name=SiteTemplate.LOCAL_BUILD_PROGRESS.name,
            progress=self.server.latest_progress.progress,
            is_running=site.rebuilding,
            makes_day=site.runs_requested_build,
        ).strip()

    @property
    def is_hub_page(self) -> bool:
        """
        Whether the hub page is asked for, the only one that shows anything private.
        """
        return urlsplit(self.path).path in ("/", f"/{SiteFile.PAGE.as_posix()}")

    @property
    def kept_day(self) -> PrivateDay | None:
        """
        The owner's day as it is now, ``None`` where nothing keeps one.
        """
        desk = self.server.answer_desk
        return None if desk is None else desk.place.read_day()

    def today_markup(self) -> str:
        """
        :return: The owner's day as it is now, empty where nothing keeps one.
        """
        day = self.kept_day
        if day is None:
            return ""
        return TemplatePage.render_named_template(
            template_name=SiteTemplate.PRIVATE_TODAY.name,
            **PrivateDayPanel(private_day=day).template_context,
        )

    def private_answers_markup(self) -> str:
        """
        :return: What the hub page posts the owner's answers with, empty where nothing
            keeps them.
        """
        desk = self.server.answer_desk
        if desk is None:
            return ""
        return TemplatePage.render_named_template(
            template_name=SiteTemplate.PRIVATE_ANSWERS.name,
            answers_path=LocalSiteServer.private_answers_path,
            day_path=(
                None
                if self.server.day_chooser is None
                else LocalSiteServer.private_day_path
            ),
            standing_answers=desk.standing_answers,
            form_token=self.server.form_token,
            update_field=ReleaseUpdateField,
            private_day_attribute=PrivateDayAttribute,
        )

    def send_text(self, *, status: HTTPStatus, content_type: str, text: str) -> None:
        """
        :param status: The answer's status.
        :param content_type: What kind of text it is.
        :param text: The text.
        """
        encoded = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)
