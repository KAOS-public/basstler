"""
The build of the locally served plan site, rebuilt when it is viewed and stale.
"""

from __future__ import annotations

import json
import os
import threading
from abc import ABC, abstractmethod
from collections.abc import Callable
from types import TracebackType
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

from basstler.directory_tree import DirectoryTree
from basstler.json_model import JSONSerializable, ValidatedJSONModel
from basstler.plan_site.locations import LocalBuildLocation
from basstler.text_file import TextFile

# %% the markup every locally served page carries


class LocalBuildAttribute(StrEnum):
    """
    The data attributes of the build status the local server puts on every page.
    """

    REBUILD_FORM = "data-local-rebuild"
    """
    On the form that asks the server to build the site anew.
    """

    SERVED_BUILD = "data-served-build"
    """
    On the form of a page served while rebuilding: the build it was served from, as
    :attr:`LocalBuildStateField.SERVED_BUILD` names it.
    """

    STATE_PATH = "data-build-state-path"
    """
    On the same form: where the page reads the :class:`LocalBuildState`.
    """

    POLL_MILLISECONDS = "data-poll-milliseconds"
    """
    On the same form: how long the page waits between two reads of the build's state.
    """

    REBUILDING_NOTE = "data-rebuilding-note"
    """
    On the note saying the site is rebuilding.
    """

    EARLIER_FAILURE = "data-earlier-failure"
    """
    On the alert saying why the build before the one a page waits for failed.
    """

    REFRESH_FAILURE = "data-refresh-failure"
    """
    On the alert saying why the last build somebody asked for failed.
    """

    REBUILD_FAILURE = "data-rebuild-failure"
    """
    On the hidden alert a page fills with why the rebuild it waited for failed.
    """


class LocalBuildStateField(StrEnum):
    """
    The keys of a :class:`LocalBuildState` as the server sends it to a page.
    """

    SERVED_BUILD = "served_build"
    """
    The served build, ``null`` before one succeeded.
    """

    REBUILDING = "rebuilding"
    """
    Whether a rebuild is running.
    """

    FAILURE = "failure"
    """
    Why the last build failed, ``null`` when it succeeded.
    """


@dataclass(frozen=True, kw_only=True)
class LocalBuildState(JSONSerializable):
    """
    Which build a site serves and whether a newer one is being made, as a page waiting
    for a rebuild reads it.
    """

    served_build: str | None
    """
    The name of the served build's directory, ``None`` before one succeeded.
    """

    rebuilding: bool
    """
    Whether a rebuild is running.
    """

    failure: str | None
    """
    Why the last build failed, ``None`` when it succeeded.
    """

    def to_json(self) -> dict[str, Any]:
        return {
            LocalBuildStateField.SERVED_BUILD: self.served_build,
            LocalBuildStateField.REBUILDING: self.rebuilding,
            LocalBuildStateField.FAILURE: self.failure,
        }


# %% building


class SiteBuild(ABC):
    """
    Writes the whole site into a directory.
    """

    @abstractmethod
    def build(self, *, output: Path) -> str | None:
        """
        :param output: The directory to write the site into, which does not exist.
        :return: ``None`` on success, otherwise why the build failed.
        """


# %% the record of the current build


class RecordedBuild(ValidatedJSONModel):
    """
    Which build a server last served, kept so the next server starts from it.
    """

    number: int
    """
    The build's number, which names its directory.
    """

    built_at: datetime
    """
    When it was built.
    """

    @staticmethod
    def directory_name(*, number: int) -> str:
        """
        :return: The name of the directory build *number* is written into.
        """
        return f"build-{number}"

    @classmethod
    def read(cls, *, directory: Path) -> RecordedBuild | None:
        """
        :param directory: The directory holding the builds.
        :return: The build recorded there, ``None`` when none is or its directory is
            gone.
        """
        record = directory / LocalBuildLocation.RECORDED_BUILD
        if not record.is_file():
            return None
        recorded = cls.from_json(data=json.loads(TextFile(path=record).read()))
        if not (directory / cls.directory_name(number=recorded.number)).is_dir():
            return None
        return recorded

    def write(self, *, directory: Path) -> None:
        """
        Record this build in *directory*, replacing the earlier record only once the
        new one is whole.
        """
        unfinished = directory / LocalBuildLocation.UNFINISHED_RECORD
        TextFile(path=unfinished).write(text=json.dumps(self.to_json()))
        os.replace(unfinished, directory / LocalBuildLocation.RECORDED_BUILD)


# %% the current build


@dataclass(kw_only=True)
class LocalSite:
    """
    The latest successful build, and why a later one failed.
    """

    site_build: SiteBuild
    """
    What builds the site.
    """

    directory: Path
    """
    Where each build gets a directory of its own, kept across restarts.
    """

    requested_build: SiteBuild | None = None
    """
    What builds the site when somebody asks for it, ``None`` for :attr:`site_build`.
    """

    stale_after: timedelta = timedelta(minutes=5)
    """
    How old the last attempt to build may be before a view builds again.
    """

    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    """
    Tells the current time.
    """

    start_rebuild: Callable[[Callable[[], None]], None] = field(
        default_factory=lambda: (
            lambda rebuild: LocalSite.start_in_a_thread(rebuild=rebuild)
        )
    )
    """
    Starts a rebuild without waiting for it to finish.
    """

    current: Path | None = field(default=None, init=False)
    """
    The directory of the build to serve, ``None`` before one succeeded.
    """

    built_at: datetime | None = field(default=None, init=False)
    """
    When :attr:`current` was built.
    """

    failure: str | None = field(default=None, init=False)
    """
    Why the last build failed, ``None`` when it succeeded.
    """

    refresh_failure: str | None = field(default=None, init=False)
    """
    Why the last :attr:`requested_build` failed, ``None`` when it succeeded and once
    another one is asked for.
    """

    attempted_at: datetime | None = field(default=None, init=False)
    """
    When the last build was started.
    """

    attempts: int = field(default=0, init=False)
    """
    How many builds were started.
    """

    rebuilding: bool = field(default=False, init=False)
    """
    Whether a rebuild started by :meth:`refresh_in_background` is still running.
    """

    is_request_open: bool = field(default=False, init=False)
    """
    Whether somebody asked for a build that did not start yet.
    """

    state_lock: threading.Lock = field(default_factory=threading.Lock, init=False)
    """
    Held while deciding whether to build, never while building, so a view is never kept
    waiting by a rebuild.
    """

    build_lock: threading.Lock = field(default_factory=threading.Lock, init=False)
    """
    Held while building, so only one build runs at a time.
    """

    idle: threading.Event = field(default_factory=threading.Event, init=False)
    """
    Set whenever no rebuild started by :meth:`refresh_in_background` is running.
    """

    def __post_init__(self) -> None:
        """Start idle, with no rebuild running."""
        self.idle.set()

    @property
    def state(self) -> LocalBuildState:
        """
        The build served now, and whether a newer one is being made.
        """
        with self.state_lock:
            served_build = None if self.current is None else self.current.name
            return LocalBuildState(
                served_build=served_build,
                rebuilding=self.rebuilding,
                failure=self.failure,
            )

    @staticmethod
    def start_in_a_thread(*, rebuild: Callable[[], None]) -> None:
        """
        Run *rebuild* on a thread of its own, which never keeps the process alive.
        """
        threading.Thread(target=rebuild, daemon=True).start()

    def start(self) -> None:
        """
        :meth:`resume` the build an earlier server left, then build anew in the
        background.
        """
        self.resume()
        self.refresh_in_background()

    def resume(self) -> None:
        """
        Serve the build an earlier server recorded in :attr:`directory`, and remove
        every other directory it left.
        """
        self.directory.mkdir(parents=True, exist_ok=True)
        recorded = RecordedBuild.read(directory=self.directory)
        if recorded is not None:
            self.current = self.directory / RecordedBuild.directory_name(
                number=recorded.number
            )
            self.built_at = self.attempted_at = recorded.built_at
            self.attempts = recorded.number
        self.remove_builds_except(self.current)

    def refresh_if_stale(self) -> None:
        """
        Build at once when nothing was ever built; otherwise
        :meth:`refresh_in_background` when the last attempt is past :attr:`stale_after`.
        """
        if self.current is None and not self.idle.is_set():
            # Nothing to serve yet: wait for the background build already running.
            self.idle.wait()
            return
        if self.attempted_at is None or (
            self.current is None and self.build_lock.locked()
        ):
            with self.build_lock:
                # A view that waited on another view's first build serves that one.
                if self.attempted_at is None:
                    self.build()
            return
        if self.clock() - self.attempted_at > self.stale_after:
            self.refresh_in_background()

    def refresh_in_background(self) -> None:
        """
        Start :meth:`rebuild` without waiting for it, unless a rebuild is running.
        """
        with self.state_lock:
            if self.rebuilding:
                return
            self.rebuilding = True
            self.idle.clear()
        self.start_rebuild(self.rebuild)

    def refresh_on_request(self) -> None:
        """
        :meth:`refresh_in_background` with :attr:`requested_build`, after the rebuild
        that is running when there is one.
        """
        with self.state_lock:
            self.is_request_open = self.requested_build is not None
            self.refresh_failure = None
        self.refresh_in_background()

    def rebuild(self) -> None:
        """
        :meth:`refresh`, then mark the rebuild :meth:`refresh_in_background` started as
        finished, however it ended.
        """
        with BackgroundRebuild(site=self):
            self.refresh()

    def refresh(self) -> None:
        """
        Build the site anew, keeping the current build when that fails.
        """
        with self.build_lock:
            self.build()

    def build(self) -> None:
        """
        Build the site into a directory of its own, and serve it once it succeeded.

        .. note:: The caller holds :attr:`build_lock`.
        """
        self.attempted_at = self.clock()
        self.attempts += 1
        output = self.directory / RecordedBuild.directory_name(number=self.attempts)
        next_build = self.take_next_build()
        self.failure = next_build.build(output=output)
        if next_build is self.requested_build:
            self.refresh_failure = self.failure
        if self.failure is not None:
            DirectoryTree(root=output).remove()
            return
        previous, self.current = self.current, output
        self.built_at = self.attempted_at
        RecordedBuild(number=self.attempts, built_at=self.built_at).write(
            directory=self.directory
        )
        # The previous build stays for requests still reading it.
        self.remove_builds_except(previous, self.current)

    def take_next_build(self) -> SiteBuild:
        """
        :return: What the next build is made by, which answers an open request.
        """
        with self.state_lock:
            is_requested, self.is_request_open = self.is_request_open, False
        if is_requested and self.requested_build is not None:
            return self.requested_build
        return self.site_build

    def remove_builds_except(self, *kept: Path | None) -> None:
        """
        Remove every build directory in :attr:`directory` but those *kept*.
        """
        for build in self.directory.iterdir():
            if build.is_dir() and build not in kept:
                DirectoryTree(root=build).remove()


@dataclass(frozen=True, kw_only=True)
class BackgroundRebuild:
    """
    The rebuild :meth:`LocalSite.refresh_in_background` started, which marks its site
    idle again when it ends, by an error too.
    """

    site: LocalSite
    """
    The site being rebuilt.
    """

    def __enter__(self) -> None:
        """
        Nothing to do: :meth:`LocalSite.refresh_in_background` marked the rebuild
        running.
        """

    def __exit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        """
        Mark the rebuild finished, with the error that ended it as the site's failure,
        and start the one asked for meanwhile.

        :return: ``False``, so the error still reaches the caller.
        """
        site = self.site
        with site.state_lock:
            if error is not None:
                site.failure = str(error)
            site.rebuilding = site.is_request_open
            if not site.rebuilding:
                site.idle.set()
                return False
        site.start_rebuild(site.rebuild)
        return False
