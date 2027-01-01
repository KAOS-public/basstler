"""
Tests for plan_site/hub.py: the hub file, and reading a listed repository's notes
branch.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import pytest
import yaml

from basstler.git.commands import GitCommandRunner
from basstler.github.login_lending import GitHubLoginLendingRunner
from basstler.github.repository import GitHubAddress, Repository
from basstler.locations import ProjectLocation
from basstler.plan_site.build_progress import ProgressTeller
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan.model import PlanDocument
from basstler.plan_site.exceptions import (
    MalformedHubEntryError,
    MalformedHubListError,
    MissingHubFileKeyError,
    RegistryUnreadableError,
)
from basstler.plan_site.hub import (
    HubCommand,
    HubFileKey,
    NotesBranch,
    PlanHistory,
    PlanHub,
    SiteAddress,
    main,
)
from basstler.plan.structure import Item
from basstler.plan_site.workflows import PlanSiteSecret
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.site import SitePlan, SiteRepository, SiteSampleText
from basstler_testing.fixture_plans import ForeignItemId
from basstler_testing.password_wanting_server import PasswordWantingServer
from basstler_testing.password_window import PasswordWindow
from basstler_testing.plan_site.notes_remote import publish_notes

REGISTRY = SiteRepository.NOTES.value
"""
The repository whose notes hold the hub file under test.
"""

PLAN_MANIFEST = SitePlan.FIRST.directory / PlanDocument.MANIFEST
"""
The manifest a published notes branch carries.
"""

# %% the hub file


def test_register_lists_a_repository_once():
    """
    Register lists a repository once.
    """
    hub = PlanHub(registry=str(REGISTRY))

    assert hub.register(repository=str(REGISTRY))
    assert not hub.register(repository=str(REGISTRY))
    assert hub.repositories == [str(REGISTRY)]


def test_register_finds_a_repository_listed_in_another_letter_case():
    """
    A repository listed in another letter case is not listed again.
    """
    hub = PlanHub(registry=str(REGISTRY), repositories=[str(REGISTRY)])

    assert not hub.register(repository=str(REGISTRY).upper())
    assert hub.repositories == [str(REGISTRY)]


def test_a_repository_listed_in_two_spellings_is_read_once_and_both_are_named(
    capsys: pytest.CaptureFixture,
):
    """
    Two spellings of one repository are one entry, as spelled first, and the reader is
    told both.
    """
    other_spelling = str(REGISTRY).upper()
    text = PlanHub(
        registry=str(REGISTRY), repositories=[str(REGISTRY), other_spelling]
    ).to_text()

    assert PlanHub.from_yaml(text=text).repositories == [str(REGISTRY)]
    [warning] = capsys.readouterr().err.splitlines()
    assert str(REGISTRY) in warning
    assert other_spelling in warning


def test_the_hub_file_round_trips(tmp_path: Path):
    """
    The hub file round trips.
    """
    hub = PlanHub(
        registry=str(REGISTRY),
        repositories=[str(REGISTRY)],
        site_url=SiteSampleText.SITE_URL.value,
    )
    path = tmp_path / SiteProjectLocation.PLAN_HUB.name
    path.write_text(hub.to_text(), encoding="utf-8")

    assert PlanHub.load(path=path) == hub


def test_a_missing_hub_file_loads_as_none(tmp_path: Path):
    """
    A missing hub file loads as none.
    """
    assert PlanHub.load(path=tmp_path / SiteProjectLocation.PLAN_HUB.name) is None


def test_the_hub_file_is_read_off_the_registry_notes_branch(tmp_path: Path):
    """
    The hub file is read off the registry notes branch.
    """
    hub = PlanHub(registry=str(REGISTRY), repositories=[str(REGISTRY)])
    publish_notes(
        tmp_path, REGISTRY, {Path(SiteProjectLocation.PLAN_HUB.name): hub.to_text()}
    )

    assert PlanHub.from_registry(registry=REGISTRY, remote_root=str(tmp_path)) == hub


def test_a_registry_without_a_hub_file_reads_as_none(tmp_path: Path):
    """
    A registry without a hub file reads as none.
    """
    publish_notes(tmp_path, REGISTRY, {})

    assert PlanHub.from_registry(registry=REGISTRY, remote_root=str(tmp_path)) is None


def test_a_registry_whose_notes_cannot_be_fetched_is_refused(tmp_path: Path):
    """
    A registry whose notes cannot be fetched is refused.
    """
    with pytest.raises(RegistryUnreadableError) as refused:
        PlanHub.from_registry(
            registry=SiteRepository.MISSING.value, remote_root=str(tmp_path)
        )
    assert refused.value.registry == SiteRepository.MISSING.value


@pytest.mark.parametrize(
    ("notes_branch_name", "is_the_registry_s_copy"),
    [(PersonalNotesSetting.BRANCH.default, True), ("another-notes-branch", False)],
)
def test_only_the_registry_s_own_notes_branch_says_itself_what_is_listed(
    tmp_path: Path, notes_branch_name: str, is_the_registry_s_copy: bool
):
    """
    Another branch of the same repository may hold an older copy.
    """
    copy, published = (
        PlanHub(registry=str(REGISTRY), repositories=[str(listed.value)])
        for listed in (SiteRepository.PROJECT, SiteRepository.PRIVATE)
    )
    publish_notes(
        tmp_path,
        REGISTRY,
        {Path(SiteProjectLocation.PLAN_HUB.name): published.to_text()},
    )

    others = copy.other_published_repositories(
        notes_repository=REGISTRY,
        notes_branch_name=notes_branch_name,
        remote_root=tmp_path.as_posix(),
    )

    answering = copy if is_the_registry_s_copy else published
    assert [other.full_name for other in others] == answering.repositories


def test_an_unreadable_registry_says_how_the_build_reads_a_private_one(
    tmp_path: Path,
):
    """
    A private registry fails the same way, so the correction names the read token.
    """
    with pytest.raises(RegistryUnreadableError) as refused:
        PlanHub.from_registry(
            registry=SiteRepository.MISSING.value, remote_root=str(tmp_path)
        )
    assert PlanSiteSecret.private_repository_correction in (
        refused.value.suggest_correction()
    )


# %% a listed repository's notes


def test_a_fetched_notes_branch_reads_and_checks_out_its_plans(tmp_path: Path):
    """
    A fetched notes branch reads and checks out its plans.
    """
    manifest_path = Path(SitePlan.FIRST) / PlanDocument.MANIFEST
    publish_notes(
        tmp_path, REGISTRY, {manifest_path: PLAN_MANIFEST.read_text(encoding="utf-8")}
    )

    notes = NotesBranch.fetch(
        repository=REGISTRY,
        branch=PersonalNotesSetting.BRANCH.default,
        remote_root=str(tmp_path),
        scratch=tmp_path / "scratch",
    )
    plans_directory = notes.check_out_plans()

    assert notes.read(path=ProjectLocation.PLANS / manifest_path) == (
        PLAN_MANIFEST.read_text(encoding="utf-8").strip()
    )
    assert (plans_directory / manifest_path).read_text(
        encoding="utf-8"
    ) == PLAN_MANIFEST.read_text(encoding="utf-8")


def test_a_notes_branch_is_read_with_the_viewers_github_login(tmp_path: Path):
    """
    Git asks ``gh`` for a GitHub credential while it fetches and reads the notes, so a
    private repository's notes are read as the viewer without any git configuration.
    """
    publish_notes(tmp_path, REGISTRY, {})

    notes = NotesBranch.fetch(
        repository=REGISTRY,
        branch=PersonalNotesSetting.BRANCH.default,
        remote_root=str(tmp_path),
        scratch=tmp_path / "scratch",
    )
    helpers = notes.git.run(
        "config", "--get-urlmatch", "credential.helper", f"{GitHubAddress.WEB}/o/n.git"
    )

    assert helpers.splitlines()[-1] == GitHubLoginLendingRunner.credential_helper


def test_a_notes_branch_is_fetched_without_asking_for_a_password(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Nobody is there to type one while a site is built; why it failed is told.
    """
    window = PasswordWindow.put_in_place(folder=tmp_path, monkeypatch=monkeypatch)
    progress = ProgressTeller()

    with PasswordWantingServer.answering() as server:
        notes = NotesBranch.fetch(
            repository=SiteRepository.PROJECT.value,
            branch=PersonalNotesSetting.BRANCH.default,
            remote_root=server.address,
            scratch=tmp_path / "scratch",
            progress=progress,
        )

    assert notes is None
    assert not window.was_opened
    [unread] = progress.progress.unread_sources
    assert unread.name == SiteRepository.PROJECT.value.full_name
    assert "terminal prompts disabled" in unread.reason


def test_a_file_is_read_off_the_registry_notes_branch(tmp_path: Path):
    """
    Any file of the notes branch, not only the hub file, as git prints it.
    """
    manifest_path = Path(SitePlan.FIRST) / PlanDocument.MANIFEST
    manifest = TextFile(path=PLAN_MANIFEST).read()
    publish_notes(tmp_path, REGISTRY, {manifest_path: manifest})

    assert (
        NotesBranch.read_registry_file(
            registry=REGISTRY,
            path=ProjectLocation.PLANS / manifest_path,
            remote_root=str(tmp_path),
        )
        == manifest.strip()
    )


def test_a_file_the_registry_notes_branch_lacks_reads_as_none(tmp_path: Path):
    """
    A registry whose notes branch is there but holds no such file.
    """
    publish_notes(tmp_path, REGISTRY, {})

    assert (
        NotesBranch.read_registry_file(
            registry=REGISTRY,
            path=ProjectLocation.PLANS / PlanDocument.MANIFEST,
            remote_root=str(tmp_path),
        )
        is None
    )


def test_a_repository_that_cannot_be_fetched_reads_as_none(tmp_path: Path):
    """
    A repository with no notes branch to fetch gives no branch to read.
    """
    notes = NotesBranch.fetch(
        repository=SiteRepository.MISSING.value,
        branch=PersonalNotesSetting.BRANCH.default,
        remote_root=str(tmp_path),
        scratch=tmp_path / "scratch",
    )

    assert notes is None


def commit_plan_change(
    remote_root: Path, repository: Repository, relative_path: Path, committed_at: str
) -> None:
    """
    Change a file of a notes branch :func:`publish_notes` created, as a commit made at a
    given time, and push it.

    :param remote_root: The directory standing in for GitHub.
    :param repository: The repository whose notes branch to change.
    :param relative_path: The file's path inside the plans directory.
    :param committed_at: The commit time, in ISO 8601.
    """
    work = Path(repository.clone_url_under(root=str(remote_root))).with_suffix(".work")
    path = work / ProjectLocation.PLANS / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"{path.read_text(encoding='utf-8') if path.exists() else ''}# {committed_at}\n",
        encoding="utf-8",
    )
    git = GitCommandRunner(working_directory=work)
    git.run("add", "--all")
    dates = {"GIT_AUTHOR_DATE": committed_at, "GIT_COMMITTER_DATE": committed_at}
    git.run(
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@t",
        "commit",
        "--quiet",
        "-m",
        "n",
        environment=dates,
    )
    git.run(
        "push",
        "--quiet",
        Path(repository.clone_url_under(root=str(remote_root))).as_posix(),
        f"HEAD:{PersonalNotesSetting.BRANCH.default}",
    )


def test_a_plan_is_dated_by_its_first_and_latest_commit(tmp_path: Path):
    """
    A plan is dated by its first and latest commit.
    """
    manifest_path = Path(SitePlan.FIRST) / PlanDocument.MANIFEST
    created, modified = "2026-10-01T09:00:00+00:00", "2026-11-03T17:30:00+01:00"
    publish_notes(tmp_path, REGISTRY, {})
    commit_plan_change(tmp_path, REGISTRY, manifest_path, created)
    commit_plan_change(
        tmp_path, REGISTRY, Path(SitePlan.SECOND) / PlanDocument.MANIFEST, modified
    )
    commit_plan_change(tmp_path, REGISTRY, manifest_path, modified)

    notes = NotesBranch.fetch(
        repository=REGISTRY,
        branch=PersonalNotesSetting.BRANCH.default,
        remote_root=str(tmp_path),
        scratch=tmp_path / "scratch",
    )

    assert notes.history_of(plan_directory_name=SitePlan.FIRST) == PlanHistory(
        created_at=datetime.fromisoformat(created),
        modified_at=datetime.fromisoformat(modified),
    )


def test_a_plan_s_history_is_read_where_git_shows_signatures(
    tmp_path: Path, signed_commits_shown: None
):
    """
    Only the dates of the commits are read, not what git says about their signatures.
    """
    committed_at = "2026-10-01T09:00:00+00:00"
    publish_notes(tmp_path, REGISTRY, {})
    commit_plan_change(
        tmp_path, REGISTRY, Path(SitePlan.FIRST) / PlanDocument.MANIFEST, committed_at
    )

    notes = NotesBranch.fetch(
        repository=REGISTRY,
        branch=PersonalNotesSetting.BRANCH.default,
        remote_root=str(tmp_path),
        scratch=tmp_path / "scratch",
    )

    assert notes.history_of(plan_directory_name=SitePlan.FIRST) == PlanHistory(
        created_at=datetime.fromisoformat(committed_at),
        modified_at=datetime.fromisoformat(committed_at),
    )


def test_a_plan_the_branch_never_held_has_no_history(tmp_path: Path):
    """
    A plan the branch never held has no history.
    """
    publish_notes(tmp_path, REGISTRY, {})

    notes = NotesBranch.fetch(
        repository=REGISTRY,
        branch=PersonalNotesSetting.BRANCH.default,
        remote_root=str(tmp_path),
        scratch=tmp_path / "scratch",
    )

    assert notes.history_of(plan_directory_name=SitePlan.FIRST) is None


# %% the address of every page on the site

SITE = SiteAddress(site_url=SiteSampleText.SITE_URL.value)
"""
The site under test's address.
"""


def test_every_page_address_joins_the_site_address_whether_or_not_it_ends_in_a_slash():
    """
    Every page address joins the site address whether or not it ends in a slash.
    """
    without_slash = SiteAddress(site_url=SiteSampleText.SITE_URL.rstrip("/"))

    assert without_slash.plan_url(
        repository=REGISTRY, plan_identifier=SitePlan.FIRST
    ) == SITE.plan_url(repository=REGISTRY, plan_identifier=SitePlan.FIRST)
    assert SITE.plan_url(repository=REGISTRY, plan_identifier=SitePlan.FIRST) == (
        f"{SiteSampleText.SITE_URL}{REGISTRY}/{SitePlan.FIRST}/"
    )


def test_a_plan_page_sits_under_its_repository_page():
    """
    A plan page sits under its repository page.
    """
    assert SITE.plan_url(repository=REGISTRY, plan_identifier=SitePlan.FIRST) == (
        f"{SITE.repository_url(repository=REGISTRY)}{SitePlan.FIRST}/"
    )


def test_a_repository_page_is_addressed_as_the_hub_file_spells_the_repository():
    """
    A listed repository named in another letter case has the address of the page the
    site publishes, and one the hub file does not list keeps its spelling.
    """
    site = PlanHub(
        registry=str(REGISTRY),
        repositories=[str(REGISTRY)],
        site_url=SiteSampleText.SITE_URL.value,
    ).site_address
    unlisted = f"{REGISTRY}-OF-ANOTHER-NAME"

    assert site.repository_url(repository=str(REGISTRY).upper()) == SITE.repository_url(
        repository=REGISTRY
    )
    assert site.repository_url(repository=unlisted) == f"{SITE.hub_url}{unlisted}/"


def test_an_item_address_names_its_card_on_the_plan_page():
    """
    An item address names its card on the plan page.
    """
    assert SITE.item_url(
        repository=REGISTRY,
        plan_identifier=SitePlan.FIRST,
        item_identifier=ForeignItemId.READY,
    ) == (
        f"{SITE.plan_url(repository=REGISTRY, plan_identifier=SitePlan.FIRST)}#{Item.anchor_of(identifier=ForeignItemId.READY)}"
    )


def write_hub(directory: Path, site_url: str | None) -> Path:
    """
    :param directory: Where to write the hub file.
    :param site_url: The site address it names.
    :return: The written hub file.
    """
    path = directory / SiteProjectLocation.PLAN_HUB.name
    path.write_text(
        PlanHub(registry=str(REGISTRY), site_url=site_url).to_text(), encoding="utf-8"
    )
    return path


def run_page_url(
    monkeypatch: pytest.MonkeyPatch, hub_path: Path, *arguments: str
) -> int:
    """
    Run the hub command's page address subcommand in process.

    :param hub_path: The hub file it reads.
    :param arguments: The page's arguments after the hub file and repository.
    :return: The command's exit status.
    """
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "hub",
            HubCommand.PAGE_URL,
            f"--hub={hub_path}",
            f"--repository={REGISTRY}",
            *arguments,
        ],
    )
    return main()


def test_the_page_url_command_prints_a_plan_page_address(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    """
    The page url command prints a plan page address.
    """
    hub_path = write_hub(tmp_path, SiteSampleText.SITE_URL.value)

    status = run_page_url(monkeypatch, hub_path, f"--plan={SitePlan.FIRST}")

    assert status == 0
    assert capsys.readouterr().out.strip() == SITE.plan_url(
        repository=REGISTRY, plan_identifier=SitePlan.FIRST
    )


def test_the_page_url_command_prints_an_item_address(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    """
    The page url command prints an item address.
    """
    hub_path = write_hub(tmp_path, SiteSampleText.SITE_URL.value)

    run_page_url(
        monkeypatch,
        hub_path,
        f"--plan={SitePlan.FIRST}",
        f"--item={ForeignItemId.READY}",
    )

    assert capsys.readouterr().out.strip() == SITE.item_url(
        repository=REGISTRY,
        plan_identifier=SitePlan.FIRST,
        item_identifier=ForeignItemId.READY,
    )


def test_the_page_url_command_prints_the_repository_page_without_a_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    """
    The page url command prints the repository page without a plan.
    """
    hub_path = write_hub(tmp_path, SiteSampleText.SITE_URL.value)

    run_page_url(monkeypatch, hub_path)

    assert capsys.readouterr().out.strip() == SITE.repository_url(repository=REGISTRY)


def test_the_page_url_command_prints_the_address_the_hub_file_spells(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    """
    A repository named in another letter case gets the address of its published page.
    """
    hub_path = tmp_path / SiteProjectLocation.PLAN_HUB.name
    TextFile(path=hub_path).write(
        text=PlanHub(
            registry=str(REGISTRY),
            repositories=[str(REGISTRY).upper()],
            site_url=SiteSampleText.SITE_URL.value,
        ).to_text()
    )

    run_page_url(monkeypatch, hub_path)

    assert capsys.readouterr().out.strip() == SITE.repository_url(
        repository=str(REGISTRY).upper()
    )


def test_the_page_url_command_fails_when_the_hub_names_no_site(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    """
    The page url command fails when the hub names no site.
    """
    hub_path = write_hub(tmp_path, None)

    status = run_page_url(monkeypatch, hub_path, f"--plan={SitePlan.FIRST}")

    assert status != 0
    assert capsys.readouterr().out == ""


# %% the command listing a repository

HUB_TEXT = PlanHub(
    registry=REGISTRY.full_name, repositories=[REGISTRY.full_name]
).to_text()
"""
A hub file listing :data:`REGISTRY`, as this release writes it.
"""


def run_register(monkeypatch: pytest.MonkeyPatch, hub_path: Path) -> None:
    """
    Run the hub command's listing subcommand in process, writing the hub file it reads.

    :param hub_path: The hub file, listing :data:`REGISTRY` or not.
    """
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "hub",
            HubCommand.REGISTER,
            f"--hub={hub_path}",
            f"--repository={REGISTRY}",
            f"--output={hub_path}",
        ],
    )
    main()


@pytest.mark.parametrize(
    ("listed", "is_changed"),
    [
        ([REGISTRY.full_name], False),
        ([], True),
        ([REGISTRY.full_name, REGISTRY.full_name.upper()], True),
    ],
)
def test_the_register_command_says_whether_the_hub_file_changed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
    listed: list[str],
    is_changed: bool,
):
    """
    Dropping the second spelling of a listed repository is a change too.
    """
    hub_path = tmp_path / SiteProjectLocation.PLAN_HUB.name
    TextFile(path=hub_path).write(
        text=PlanHub(registry=REGISTRY.full_name, repositories=listed).to_text()
    )

    run_register(monkeypatch, hub_path)

    assert json.loads(capsys.readouterr().out) == {"changed": is_changed}
    assert PlanHub.load(path=hub_path).repositories == [REGISTRY.full_name]


def test_the_register_command_says_a_hub_file_it_creates_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    """
    A file that did not exist is written, so it is one to save.
    """
    hub_path = tmp_path / SiteProjectLocation.PLAN_HUB.name

    run_register(monkeypatch, hub_path)

    assert json.loads(capsys.readouterr().out) == {"changed": True}


@pytest.mark.parametrize(
    "written_differently",
    [
        HUB_TEXT.removeprefix(PlanHub.file_header),
        yaml.safe_dump(yaml.safe_load(HUB_TEXT), default_flow_style=True),
    ],
    ids=["without its comment", "in flow style"],
)
def test_the_register_command_says_a_hub_file_it_lays_out_anew_changed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
    written_differently: str,
):
    """
    The file is written as this release writes one, though it lists the same.
    """
    hub_path = tmp_path / SiteProjectLocation.PLAN_HUB.name
    TextFile(path=hub_path).write(text=written_differently)

    run_register(monkeypatch, hub_path)

    assert json.loads(capsys.readouterr().out) == {"changed": True}
    assert TextFile(path=hub_path).read() == HUB_TEXT


# %% a hub file with an entry that names no repository

MALFORMED_ENTRY = "oops"
"""
An entry a hand edited hub file may hold, which is no ``owner/repo``.
"""


def test_an_entry_that_names_no_repository_stops_only_what_reads_every_repository():
    """
    A page address and a further listing need no other entry, and the entry stays in the
    file for its writer to correct.
    """
    hub = PlanHub.from_yaml(
        text=PlanHub(
            registry=REGISTRY.full_name,
            repositories=[MALFORMED_ENTRY],
            site_url=SiteSampleText.SITE_URL.value,
        ).to_text()
    )

    assert hub.register(repository=REGISTRY.full_name)
    assert hub.repositories == [MALFORMED_ENTRY, REGISTRY.full_name]
    assert hub.site_address.repository_url(repository=REGISTRY) == SITE.repository_url(
        repository=REGISTRY
    )


def test_an_entry_that_names_no_repository_is_named_with_its_file():
    """
    The reader is told which file to correct, and which entry.
    """
    hub = PlanHub(registry=REGISTRY.full_name, repositories=[MALFORMED_ENTRY])

    with pytest.raises(MalformedHubEntryError) as raised:
        assert hub.listed_repositories

    assert raised.value == MalformedHubEntryError(
        hub_path=SiteProjectLocation.PLAN_HUB, entry=MALFORMED_ENTRY
    )
    assert SiteProjectLocation.PLAN_HUB.as_posix() in str(raised.value)
    assert MALFORMED_ENTRY in str(raised.value)


ENTRIES_THAT_ARE_NO_TEXT = (
    DatasetLocation.HUB_FILES.value / "entries-that-are-no-text.yaml"
)
"""
A hub file listing a number, nothing and a mapping beside one repository.
"""


def test_an_entry_that_is_no_text_is_named_with_its_file():
    """
    A dash with a number behind it is one more entry to correct.
    """
    hub = PlanHub.load(path=ENTRIES_THAT_ARE_NO_TEXT)

    with pytest.raises(MalformedHubEntryError) as raised:
        assert hub.listed_repositories

    assert raised.value == MalformedHubEntryError(
        hub_path=SiteProjectLocation.PLAN_HUB, entry=hub.repositories[0]
    )


def test_a_page_address_needs_no_entry_that_is_no_text(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    """
    The page of another repository is where it was.
    """
    status = run_page_url(monkeypatch, ENTRIES_THAT_ARE_NO_TEXT)

    site_url = PlanHub.load(path=ENTRIES_THAT_ARE_NO_TEXT).site_url
    assert (status, capsys.readouterr().out.strip()) == (
        0,
        SiteAddress(site_url=site_url).repository_url(repository=REGISTRY),
    )


def test_registering_keeps_every_entry_that_is_no_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    What a person wrote stays in the file for them to correct.
    """
    hub_path = tmp_path / SiteProjectLocation.PLAN_HUB.name
    written = TextFile(path=ENTRIES_THAT_ARE_NO_TEXT).read()
    TextFile(path=hub_path).write(text=written)

    run_register(monkeypatch, hub_path)

    assert yaml.safe_load(TextFile(path=hub_path).read())[HubFileKey.REPOSITORIES] == [
        *yaml.safe_load(written)[HubFileKey.REPOSITORIES],
        REGISTRY.full_name,
    ]


# %% a hub file whose repositories are no list


@pytest.mark.parametrize(
    "file_name", ["repository-without-a-dash.yaml", "repositories-as-keys.yaml"]
)
def test_registering_leaves_a_hub_file_without_a_list_of_repositories_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, file_name: str
):
    """
    A forgotten dash is the writer's to add, never read as something else.
    """
    hub_path = tmp_path / SiteProjectLocation.PLAN_HUB.name
    written = TextFile(path=DatasetLocation.HUB_FILES.value / file_name).read()
    TextFile(path=hub_path).write(text=written)

    with pytest.raises(MalformedHubListError) as raised:
        run_register(monkeypatch, hub_path)

    assert raised.value == MalformedHubListError(
        hub_path=SiteProjectLocation.PLAN_HUB,
        listed=yaml.safe_load(written)[HubFileKey.REPOSITORIES],
    )
    assert SiteProjectLocation.PLAN_HUB.as_posix() in str(raised.value)
    assert TextFile(path=hub_path).read() == written


# %% a hub file that says too little


def test_a_hub_file_without_its_registry_says_so():
    """
    The reader is told which file to correct, and what it lacks.
    """
    with pytest.raises(MissingHubFileKeyError) as raised:
        PlanHub.from_yaml(text=f"{HubFileKey.SITE_URL}: https://an-owner.github.io/\n")

    assert raised.value == MissingHubFileKeyError(
        hub_path=SiteProjectLocation.PLAN_HUB, key=HubFileKey.REGISTRY
    )
    assert SiteProjectLocation.PLAN_HUB.as_posix() in str(raised.value)


def test_a_hub_file_that_is_no_yaml_is_named_by_its_path():
    """
    PyYAML names the text it was given only where that has a name.
    """
    with pytest.raises(yaml.MarkedYAMLError) as raised:
        PlanHub.from_yaml(text="repositories: [")

    assert raised.value.problem_mark.name == SiteProjectLocation.PLAN_HUB.as_posix()
