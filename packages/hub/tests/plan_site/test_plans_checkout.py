"""
Checking a notes branch's plans out, when the fetch left their contents on the remote.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteAction
from basstler.locations import ProjectLocation
from basstler.plan.model import PlanDocument
from basstler.plan_site.__main__ import HubSite
from basstler.plan_site.exceptions import PlansCheckoutFailedError
from basstler.plan_site.publication_scope import EveryRepository
from basstler.plan_site.hub import (
    NotesBranch,
    PlanHub,
    SiteAddress,
)
from basstler.setup.steps import PersonalNotesSetting
from basstler.recommender.priority_policy import DefaultPriorityPolicy
from basstler_testing.checkout_state import CheckoutState
from basstler_testing.started_by_git import GitStart, add_linked_worktree
from basstler.text_file import TextFile
from basstler_testing.constants.site import SitePlan, SiteSampleText
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .test_hub import PLAN_MANIFEST, REGISTRY, publish_notes

MANIFEST_PATH = Path(SitePlan.FIRST) / PlanDocument.MANIFEST
"""
The one plan the published notes branch holds.
"""


def fetched_without_contents(tmp_path: Path, files: dict[Path, str]) -> NotesBranch:
    """
    :param tmp_path: A directory of the test's own.
    :param files: The plans directory's files on the published notes branch.
    :return: The branch, fetched the way the site fetches it: the remote serves the
        filtered fetch and objects asked for by id, as GitHub does, so no file content
        is downloaded until it is needed.
    """
    publish_notes(tmp_path / "remotes", REGISTRY, files)
    remote = GitCommandRunner(
        working_directory=Path(REGISTRY.clone_url_under(root=str(tmp_path / "remotes")))
    )
    remote.run(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.UPLOAD_PACK_FILTER, "true"
    )
    remote.run(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.UPLOAD_PACK_ANY_COMMIT, "true"
    )
    return NotesBranch.fetch(
        repository=REGISTRY,
        branch=PersonalNotesSetting.BRANCH.default,
        remote_root=(tmp_path / "remotes").as_uri(),
        scratch=tmp_path / "scratch",
    )


def cut_off(notes: NotesBranch) -> None:
    """
    Point the scratch repository's remote at nothing, so no content can be downloaded.

    :param notes: The fetched branch.
    """
    notes.git.run(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        NotesBranch.remote,
        "file:///nowhere/at/all.git",
    )


def test_one_prefetch_downloads_every_plan_file(tmp_path: Path):
    """
    One prefetch downloads every plan file.
    """
    notes = fetched_without_contents(
        tmp_path, {MANIFEST_PATH: PLAN_MANIFEST.read_text(encoding="utf-8")}
    )
    contents = notes.git.run(
        GitSubcommand.LIST_TREE,
        GitOption.RECURSIVE,
        GitOption.OBJECT_NAME_FORMAT,
        str(NotesBranch.tip),
    ).split()

    notes.prefetch(contents=contents)
    cut_off(notes)

    plans_directory = notes.check_out_plans()
    assert (plans_directory / MANIFEST_PATH).read_text(
        encoding="utf-8"
    ) == PLAN_MANIFEST.read_text(encoding="utf-8")


def test_plans_whose_contents_cannot_be_downloaded_are_refused(tmp_path: Path):
    """
    Plans whose contents cannot be downloaded are refused.
    """
    notes = fetched_without_contents(
        tmp_path, {MANIFEST_PATH: PLAN_MANIFEST.read_text(encoding="utf-8")}
    )
    cut_off(notes)

    with pytest.raises(PlansCheckoutFailedError) as refused:
        notes.check_out_plans()

    assert refused.value.repository == REGISTRY
    assert refused.value.error_output


def test_a_file_whose_content_cannot_be_downloaded_is_not_taken_as_absent(
    tmp_path: Path,
):
    """
    The branch lists the file, so failing to download it is an error.
    """
    notes = fetched_without_contents(
        tmp_path, {MANIFEST_PATH: TextFile(path=PLAN_MANIFEST).read()}
    )
    cut_off(notes)

    with pytest.raises(GitCommandFailed):
        notes.read(path=ProjectLocation.PLANS / MANIFEST_PATH)


def test_a_branch_without_plans_checks_out_an_empty_directory(tmp_path: Path):
    """
    A branch without plans checks out an empty directory.
    """
    notes = fetched_without_contents(tmp_path, {})

    plans_directory = notes.check_out_plans()

    assert plans_directory == notes.git.working_directory / ProjectLocation.PLANS
    assert list(plans_directory.iterdir()) == []


def test_a_repository_whose_plans_cannot_be_checked_out_says_so_on_its_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    A repository whose plans cannot be checked out says so on its card.
    """
    publish_notes(
        tmp_path / "remotes",
        REGISTRY,
        {MANIFEST_PATH: PLAN_MANIFEST.read_text(encoding="utf-8")},
    )

    def refuse(notes: NotesBranch) -> Path:
        """
        Stand in for :meth:`NotesBranch.check_out_plans`, refusing as git does for an
        unreadable object.
        """
        raise PlansCheckoutFailedError(
            repository=notes.repository, error_output="unable to read sha1 file"
        )

    monkeypatch.setattr(NotesBranch, "check_out_plans", refuse)
    summary = HubSite(
        address=SiteAddress(site_url=SiteSampleText.SITE_URL),
        pull_request_source=RecordedPullRequestSource(),
        hub=PlanHub(
            registry=str(REGISTRY),
            repositories=[str(REGISTRY)],
            site_url=SiteSampleText.SITE_URL.value,
        ),
        publication_scope=EveryRepository(),
        remote_root=str(tmp_path / "remotes"),
        priority_policy=DefaultPriorityPolicy.read_shipped(),
    ).build(output=tmp_path / "site")

    [card] = summary.repositories
    assert (
        card.left_out_reason == "cannot check out its plans: unable to read sha1 file"
    )


# %% started by git itself


@pytest.mark.parametrize("start", GitStart)
def test_a_temporary_clone_works_in_its_own_repository(
    fork_checkout: ForkCheckout, tmp_path: Path, start: GitStart
):
    """
    The plans are written out there whatever git's environment names.
    """
    manifest = TextFile(path=PLAN_MANIFEST).read()
    publish_notes(tmp_path / "remotes", REGISTRY, {MANIFEST_PATH: manifest})
    checkout = add_linked_worktree(checkout=fork_checkout.project_root, branch="linked")
    before = CheckoutState.read(checkout=checkout)

    with start.start_this_process(checkout=checkout):
        plans = NotesBranch.fetch(
            repository=REGISTRY,
            branch=PersonalNotesSetting.BRANCH.default,
            remote_root=(tmp_path / "remotes").as_uri(),
            scratch=tmp_path / "scratch",
        ).check_out_plans()

    assert plans == tmp_path / "scratch" / ProjectLocation.PLANS
    assert TextFile(path=plans / MANIFEST_PATH).read() == manifest
    assert CheckoutState.read(checkout=checkout) == before
