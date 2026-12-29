"""
Tests for :class:`basstler.github.release_version.PublishedReleases`: which release a
repository has published last, and whether an installed release is behind it.
"""

from __future__ import annotations

import importlib.metadata
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.github.release_version import (
    InstalledBuild,
    PublishedReleases,
    ReleaseVersion,
    SharedPublishedReleases,
)
from basstler.package_map import Distribution
from basstler.shared_read import SharedRead

# %% a repository with tags

PUBLISHED_TAGS = ("v1.2.3", "v1.10.0", "v1.9.9", "not-a-release", "v2")
"""
The tags the repository holds: three releases, one other tag and one malformed version.
"""


@pytest.fixture
def published(tmp_path: Path) -> PublishedReleases:
    """
    :return: The releases of a repository carrying :data:`PUBLISHED_TAGS`.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(
        GitOption.CONFIGURATION,
        f"{GitConfigurationKey.USER_NAME}=a",
        GitOption.CONFIGURATION,
        f"{GitConfigurationKey.USER_EMAIL}=a@example.com",
        GitSubcommand.COMMIT,
        GitOption.QUIET,
        GitOption.ALLOW_EMPTY,
        GitOption.MESSAGE,
        "first",
    )
    for tag in PUBLISHED_TAGS:
        git.run(GitSubcommand.TAG, tag)
    return PublishedReleases(git=git, remote=str(tmp_path))


# %% the latest release


def test_the_latest_release_is_the_highest_version_not_the_last_tag_alphabetically(
    published: PublishedReleases,
):
    """The latest release is the highest version not the last tag alphabetically."""
    assert published.latest() == ReleaseVersion(major=1, minor=10, patch=0)


def test_a_repository_without_releases_has_no_latest_release(tmp_path: Path):
    """A repository without releases has no latest release."""
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    assert PublishedReleases(git=git, remote=str(tmp_path)).latest() is None


def test_the_latest_release_reachable_is_the_latest_one(published: PublishedReleases):
    """The latest release reachable is the latest one."""
    assert published.latest_if_reachable() == published.latest()


def test_an_unreachable_repository_names_no_latest_release(tmp_path: Path):
    """
    A repository that cannot be reached, as when offline, names no release.
    """
    unreachable = PublishedReleases(
        git=GitCommandRunner(working_directory=tmp_path), remote=str(tmp_path / "gone")
    )

    assert unreachable.latest_if_reachable() is None


def test_shared_releases_are_listed_once_and_others_every_time(
    published: PublishedReleases, monkeypatch: pytest.MonkeyPatch
):
    """
    A process that ends soon shares the answer; one that runs on sees a new release.
    """
    monkeypatch.setattr(SharedRead, "answers", {})
    shared = SharedPublishedReleases(git=published.git, remote=published.remote)
    before = shared.latest()
    newer = ReleaseVersion(major=2, minor=0, patch=0)
    published.git.run(GitSubcommand.TAG, newer.tag)

    assert shared.latest() == shared.latest_if_reachable() == before
    assert published.latest() == newer


# %% an installed release behind it


@pytest.mark.parametrize(
    ("installed", "behind"),
    [
        (ReleaseVersion(major=1, minor=9, patch=9), True),
        (ReleaseVersion(major=1, minor=10, patch=0), False),
        (ReleaseVersion(major=1, minor=11, patch=0), False),
        (None, False),
    ],
    ids=["older", "the latest", "newer", "not a release"],
)
def test_an_installed_release_is_behind_only_when_an_older_release(
    published: PublishedReleases, installed: ReleaseVersion | None, behind: bool
):
    """An installed release is behind only when an older release."""
    assert published.is_ahead_of(installed=installed) is behind


# %% an installed build that may lack it


@pytest.mark.parametrize(
    ("version", "missing"),
    [
        ("1.10.0.dev2+gabc123", ReleaseVersion(major=1, minor=10, patch=0)),
        ("1.10.1.dev2+gabc123", None),
        ("0.0.1.dev1+gabc123", ReleaseVersion(major=1, minor=10, patch=0)),
        ("0.1.dev2+gabc123", ReleaseVersion(major=1, minor=10, patch=0)),
        ("1.11.0rc1", ReleaseVersion(major=1, minor=10, patch=0)),
    ],
    ids=[
        "made before the latest release",
        "made after the latest release",
        "of a clone without tags",
        "of a clone without tags, in two numbers",
        "naming no release",
    ],
)
def test_a_build_lacks_the_latest_release_unless_its_version_tells_it_does_not(
    published: PublishedReleases, version: str, missing: ReleaseVersion | None
):
    """
    A build between two releases names the one it comes before.
    """
    assert published.latest_not_in(build=InstalledBuild(version=version)) == missing


def test_a_build_lacks_nothing_where_nothing_is_released(tmp_path: Path):
    """
    Without a release there is none a build could be older than.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    unreleased = PublishedReleases(git=git, remote=str(tmp_path))

    assert (
        unreleased.latest_not_in(build=InstalledBuild(version="1.10.0.dev2+gabc123"))
        is None
    )


@pytest.mark.parametrize(
    ("version", "upcoming"),
    [
        ("1.10.1.dev2+gabc123", ReleaseVersion(major=1, minor=10, patch=1)),
        ("1.10.1", ReleaseVersion(major=1, minor=10, patch=1)),
        ("0.1.dev2+gabc123", ReleaseVersion(major=0, minor=1, patch=0)),
        ("1.11.0rc1", None),
        ("1.11.0rc1.dev2+gabc123", None),
        ("1.10.0+local", None),
    ],
)
def test_the_release_a_build_was_made_on_the_way_to(
    version: str, upcoming: ReleaseVersion | None
):
    """
    A release candidate and a build with a suffix of its own name no such release.
    """
    assert InstalledBuild(version=version).upcoming_release == upcoming


# %% the installed release


@pytest.mark.parametrize(
    ("installed_version", "release"),
    [
        ("3.29.5", ReleaseVersion(major=3, minor=29, patch=5)),
        ("3.29.6.dev2+gabc123", None),
    ],
    ids=["a release", "a build past one"],
)
def test_the_installed_release_is_read_from_the_package_version(
    monkeypatch: pytest.MonkeyPatch,
    installed_version: str,
    release: ReleaseVersion | None,
):
    """The installed release is read from the package version."""
    monkeypatch.setattr(
        importlib.metadata, "version", lambda distribution: installed_version
    )
    assert ReleaseVersion.installed() == release


def test_the_installed_release_is_read_from_the_named_distribution(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A distribution installed without the meta package reads its own release.
    """
    installed = {Distribution.HUB: "4.8.0"}
    monkeypatch.setattr(importlib.metadata, "version", installed.__getitem__)

    assert ReleaseVersion.installed(distribution=Distribution.HUB) == ReleaseVersion(
        major=4, minor=8, patch=0
    )
