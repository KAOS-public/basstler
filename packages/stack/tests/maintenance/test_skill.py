"""
The maintenance skill names no repository, which would make it operate on somebody
else's fork; computed from this checkout's own remotes.
"""

from __future__ import annotations

import subprocess

from basstler.bash import LocatedProgram
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteAction
from basstler.github.repository import Repository
from basstler.github.stack_configuration import CommittedStackConfiguration

from basstler_testing.constants.paths import RepositoryLocation, SkillDirectory

MAINTENANCE_SKILL_DOCUMENT = (
    RepositoryLocation.PLUGIN
    / SkillDirectory.STACKED_PULL_REQUEST_MAINTENANCE
    / "SKILL.md"
)
"""
The instructions a maintenance pass follows.
"""


def candidate_forks() -> set[Repository]:
    """
    Every repository this checkout could be operating on: the ones its remotes name,
    minus the upstream, read from the remotes so a checkout nobody set up still has
    some.

    :return: The candidate forks, empty if the checkout has no repository remote at all.
    """
    configuration = CommittedStackConfiguration(
        project_root=RepositoryLocation.ROOT.value
    )
    upstreams = (
        {configuration.upstream_repository()}
        if configuration.project_file.is_file()
        else set()
    )
    listed = subprocess.run(
        [LocatedProgram.GIT, GitSubcommand.REMOTE],
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout.split()
    urls = (
        subprocess.run(
            [LocatedProgram.GIT, GitSubcommand.REMOTE, RemoteAction.GET_URL, name],
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout.strip()
        for name in listed
    )
    named = {
        Repository.from_remote_url(url=url)
        for url in urls
        if Repository.names_a_repository(url=url)
    }
    return named - upstreams


def test_the_skill_names_no_fork_of_its_own():
    """
    The fork is configuration, so the skill has to read it rather than spell it out.
    """
    skill = MAINTENANCE_SKILL_DOCUMENT.read_text(encoding="utf-8")

    for fork in candidate_forks():
        assert fork.owner not in skill
        assert str(fork) not in skill


def test_the_skill_writes_no_tooling_into_the_checkout():
    """
    The tooling is the plugin's and the package's, so a pass never has to bring it into
    the working tree - and anything it did bring there, on a branch whose next commit is a
    restack merge, would be carried into somebody's feature branch.
    """
    skill = MAINTENANCE_SKILL_DOCUMENT.read_text(encoding="utf-8")

    assert "git restore --source=" not in skill
    assert "git checkout <ref> --" not in skill
