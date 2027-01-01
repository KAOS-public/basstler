"""
Tests for basstler.plan.model_scale_command: showing and picking the scale a person's
plan items are recommended on.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pydantic

import pytest

from basstler.github.client import GitHubPath
from basstler.github.pull_request_record import AccountField
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.plan import model_scale_command
from basstler.plan.exceptions import ModelScaleTableMissingError
from basstler.plan.model_scale import ModelScale, ModelScaleSetting
from basstler.plan.model_scale_command import (
    ModelScaleExitCode,
    set_scale,
    set_table,
    show_scale,
)
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.github.path_answering_client import PathAnsweringClient
from basstler_testing.scratch_repository import ScratchRepository
from .test_model_scale import ModelScaleTableFile

# %% the notes branch

SETTING_FILE = PurePosixPath(ProjectLocation.MODEL_SCALE)
"""
Where the scale setting sits on the notes branch.
"""

RULES_FILE = PurePosixPath(ProjectLocation.PLAN_RULES)
"""
A file the notes branch holds beside the scale setting.
"""

SHARED_NOTES = Repository.parse(text="an-owner/a-team-project")
"""
A notes repository shared by the people below.
"""

NOTES_OWNER = SHARED_NOTES.owner
"""
The login of the person who owns :data:`SHARED_NOTES`.
"""

MAX_SUBSCRIBER = "a-max-subscriber"
"""
The login of a person on Claude Max.
"""

PRO_SUBSCRIBER = "a-pro-subscriber"
"""
The login of a person on Claude Pro, who picked no scale.
"""


def personal_file(login: str) -> PurePosixPath:
    """
    :param login: A GitHub login.
    :return: Where the notes branch holds that person's own scale setting.
    """
    return PurePosixPath(ProjectLocation.PERSONAL_MODEL_SCALES) / f"{login}.yaml"


def work_as(monkeypatch: pytest.MonkeyPatch, login: str | None) -> None:
    """
    Make the commands run as the GitHub account *login*, or as one GitHub does not name.

    :param monkeypatch: Replaces the client the commands ask GitHub with.
    :param login: The account's login, ``None`` when GitHub refuses to say.
    """
    answers = (
        {}
        if login is None
        else {str(GitHubPath.AUTHENTICATED_USER): {AccountField.LOGIN.value: login}}
    )
    monkeypatch.setattr(
        model_scale_command,
        "GitHubRestClient",
        lambda: PathAnsweringClient(answers=answers),
    )


@pytest.fixture
def notes_repository(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: A scratch repository, entered, whose notes branch holds no scale setting.
    """
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={RULES_FILE: TextFile(path=DatasetLocation.REPOSITORY_RULES).read()}
    )
    scratch_repository.resolve_notes_remote_to()
    scratch_repository.serve_notes_remote_as(clone_url=SHARED_NOTES.clone_url)
    monkeypatch.chdir(scratch_repository.project_root)
    work_as(monkeypatch, MAX_SUBSCRIBER)
    return scratch_repository


def published_setting(
    repository: ScratchRepository, file: PurePosixPath
) -> ModelScaleSetting:
    """
    :param file: A scale setting's path on the notes branch.
    :return: The scale setting the notes remote carries there now.
    """
    return ModelScaleSetting.from_yaml(text=repository.published_file(path=file) or "")


# %% picking a scale


@pytest.mark.parametrize("scale", list(ModelScale))
def test_a_picked_scale_is_pushed_as_the_person_s_own(
    notes_repository: ScratchRepository, scale
):
    """
    ``set`` writes the scale to the file of the person who picked it, whichever scale it
    is.
    """
    status = set_scale(scale)

    assert (
        status,
        published_setting(notes_repository, personal_file(MAX_SUBSCRIBER)),
    ) == (ModelScaleExitCode.SUCCESS, ModelScaleSetting(scale))


def test_picking_a_scale_leaves_the_branch_default_alone(
    notes_repository: ScratchRepository,
):
    """
    The branch's own setting file, the default for people who picked none, is not
    written.
    """
    set_scale(ModelScale.MAX)

    assert notes_repository.published_file(path=SETTING_FILE) is None


@pytest.mark.parametrize("file_of", [personal_file, lambda login: SETTING_FILE])
def test_the_owner_s_pick_is_also_the_branch_default(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch, file_of
):
    """
    The owner of the notes branch picks for the plan site too, so ``set`` writes their
    own file and the branch default.
    """
    work_as(monkeypatch, NOTES_OWNER)

    set_scale(ModelScale.MAX)

    assert published_setting(notes_repository, file_of(NOTES_OWNER)) == (
        ModelScaleSetting(scale=ModelScale.MAX)
    )


def test_picking_a_scale_leaves_a_colleague_s_as_it_was(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    Two people on one notes branch each keep the scale they picked.
    """
    set_scale(ModelScale.MAX)
    work_as(monkeypatch, PRO_SUBSCRIBER)

    set_scale(ModelScale.STANDARD)

    assert published_setting(
        notes_repository, personal_file(MAX_SUBSCRIBER)
    ) == ModelScaleSetting(scale=ModelScale.MAX)


def test_without_a_login_the_scale_is_picked_for_the_branch(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    With no login to name a file after, ``set`` writes the branch's default file, as it
    always did.
    """
    work_as(monkeypatch, None)

    set_scale(ModelScale.MAX)

    assert published_setting(notes_repository, SETTING_FILE) == ModelScaleSetting(
        scale=ModelScale.MAX
    )


def test_without_a_login_the_branch_default_is_shown(
    notes_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    With no login, ``show`` prints the branch's default scale.
    """
    notes_repository.update_notes_branch_file(
        relative_path=SETTING_FILE,
        content=ModelScaleSetting(scale=ModelScale.MAX).render(),
    )
    work_as(monkeypatch, None)

    show_scale()

    assert capsys.readouterr().out.strip() == ModelScale.MAX.describe()


def test_picking_a_scale_leaves_the_other_notes_as_they_are(
    notes_repository: ScratchRepository,
):
    """
    The setting is one file of the notes branch; the others are untouched.
    """
    set_scale(ModelScale.MAX)

    assert (
        notes_repository.published_file(path=RULES_FILE)
        == TextFile(path=DatasetLocation.REPOSITORY_RULES).read()
    )


# %% showing the scale


def test_the_standard_scale_is_shown_until_one_is_picked(
    notes_repository: ScratchRepository, capsys: pytest.CaptureFixture[str]
):
    """
    ``show`` works on a notes branch that holds no setting file.
    """
    show_scale()

    assert capsys.readouterr().out.strip() == ModelScale.STANDARD.describe()


def test_the_branch_default_is_shown_to_a_person_who_picked_none(
    notes_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    The branch's setting file applies to everyone who has no file of their own.
    """
    notes_repository.update_notes_branch_file(
        relative_path=SETTING_FILE,
        content=ModelScaleSetting(scale=ModelScale.MAX).render(),
    )
    work_as(monkeypatch, PRO_SUBSCRIBER)

    show_scale()

    assert capsys.readouterr().out.strip() == ModelScale.MAX.describe()


def test_a_person_s_own_scale_wins_over_the_branch_default(
    notes_repository: ScratchRepository, capsys: pytest.CaptureFixture[str]
):
    """
    A person who picked a scale reads it, whatever the branch default says.
    """
    notes_repository.update_notes_branch_file(
        relative_path=SETTING_FILE,
        content=ModelScaleSetting(scale=ModelScale.MAX).render(),
    )
    set_scale(ModelScale.STANDARD)
    capsys.readouterr()

    show_scale()

    assert capsys.readouterr().out.strip() == ModelScale.STANDARD.describe()


def test_the_picked_scale_is_shown_with_its_choice_for_each_difficulty(
    notes_repository: ScratchRepository, capsys: pytest.CaptureFixture[str]
):
    """
    ``show`` reads back what ``set`` pushed.
    """
    set_scale(ModelScale.MAX)
    capsys.readouterr()

    show_scale()

    assert capsys.readouterr().out.strip() == ModelScale.MAX.describe()


# %% a person's own table


@pytest.fixture
def own_setting() -> ModelScaleSetting:
    """
    :return: The setting :attr:`ModelScaleTableFile.OWN` holds.
    """
    return ModelScaleSetting.from_file(path=ModelScaleTableFile.OWN)


def test_a_picked_table_is_pushed_as_the_person_s_own(
    notes_repository: ScratchRepository, own_setting: ModelScaleSetting
):
    """
    ``set-table`` writes the table to the file of the person who picked it.
    """
    status = set_table(ModelScaleTableFile.OWN)

    assert (
        status,
        published_setting(notes_repository, personal_file(MAX_SUBSCRIBER)),
    ) == (ModelScaleExitCode.SUCCESS, own_setting)


def test_a_table_missing_a_difficulty_is_not_pushed(
    notes_repository: ScratchRepository,
):
    """
    A refused table leaves the notes branch without the person's file.
    """
    with pytest.raises(pydantic.ValidationError):
        set_table(ModelScaleTableFile.WITHOUT_DESIGN)

    assert notes_repository.published_file(path=personal_file(MAX_SUBSCRIBER)) is None


def test_a_table_file_that_does_not_exist_is_not_pushed(
    notes_repository: ScratchRepository,
):
    """
    A mistyped path is an error, not a setting of the defaults.
    """
    with pytest.raises(FileNotFoundError):
        set_table(ModelScaleTableFile.OWN.parent / "absent.yaml")

    assert notes_repository.published_file(path=personal_file(MAX_SUBSCRIBER)) is None


@pytest.mark.parametrize(
    "file_name",
    ["empty_file.yaml", "named_scale.yaml"],
)
def test_a_file_without_a_table_is_not_pushed(
    notes_repository: ScratchRepository, file_name: str
):
    """
    A file that holds no table of the person's own never becomes a named scale.
    """
    with pytest.raises(ModelScaleTableMissingError):
        set_table(ModelScaleTableFile.OWN.parent / file_name)

    assert notes_repository.published_file(path=personal_file(MAX_SUBSCRIBER)) is None


def test_the_picked_table_is_shown_difficulty_by_difficulty(
    notes_repository: ScratchRepository,
    capsys: pytest.CaptureFixture[str],
    own_setting: ModelScaleSetting,
):
    """
    ``show`` prints the table in force, which ``set-table`` pushed.
    """
    set_table(ModelScaleTableFile.OWN)
    capsys.readouterr()

    show_scale()

    assert capsys.readouterr().out.strip() == own_setting.scale.describe()
