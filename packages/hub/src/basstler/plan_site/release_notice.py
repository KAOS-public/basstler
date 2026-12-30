"""
Telling the viewer of the local site that a newer basstler release is out.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from basstler.github.release_version import PublishedReleases, ReleaseVersion
from basstler.setup.plugin_updates import SessionPluginRecord

# %% the notice


@dataclass(kw_only=True)
class ReleaseNotice:
    """
    The release serving the site, and the newest one seen published.
    """

    served_release: ReleaseVersion | None
    """
    The release serving the site, ``None`` for a build that is no release.
    """

    published: PublishedReleases
    """
    The releases basstler has published.
    """

    check_every: timedelta = field(default=timedelta(hours=1))
    """
    How long :meth:`keep_checking` waits between two reads of the published releases.
    """

    newest_published: ReleaseVersion | None = None
    """
    The newest release the last check read, ``None`` before one read any.
    """

    plugin_record: Path | None = None
    """
    Where sessions record the plugin they run, ``None`` to tell nothing of it.
    """

    @property
    def newer_release(self) -> ReleaseVersion | None:
        """
        The newest published release when it is newer than the one serving the site.
        """
        if self.served_release is None or self.newest_published is None:
            return None
        if self.newest_published <= self.served_release:
            return None
        return self.newest_published

    @property
    def session_plugin(self) -> SessionPluginRecord | None:
        """
        The plugin the last session ran, ``None`` when none is recorded.
        """
        if self.plugin_record is None:
            return None
        return SessionPluginRecord.read(path=self.plugin_record)

    def plugin_behind(
        self, *, release: ReleaseVersion | None
    ) -> SessionPluginRecord | None:
        """
        :param release: A release the site runs or may update to.
        :return: The plugin the last session ran when its release is older than
            *release*, ``None`` otherwise or when none is recorded.
        """
        plugin = self.session_plugin
        if release is None or plugin is None or plugin.release is None:
            return None
        if plugin.release >= release:
            return None
        return plugin

    def check(self) -> None:
        """
        Read the newest published release, keeping the last one read when unreachable.
        """
        self.newest_published = (
            self.published.latest_if_reachable() or self.newest_published
        )

    def keep_checking(self) -> None:
        """
        Check now and every :attr:`check_every`, for as long as the process runs.
        """
        while True:
            self.check()
            time.sleep(self.check_every.total_seconds())
