"""
Tests for basstler.plan.model_scale: the model and effort each scale chooses for a
difficulty, and the setting that picks a person's scale.
"""

from __future__ import annotations

from pathlib import Path

import pydantic
import pytest

from basstler.locations import PathEnumeration, ProjectLocation
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.model_alias import ModelAlias
from basstler.plan.model_scale import (
    EffortLevel,
    ModelChoice,
    ModelScale,
    ModelScaleSetting,
)
from basstler.plan.own_scale import OwnScale
from basstler.text_file import TextFile

# %% scales


@pytest.mark.parametrize("scale", list(ModelScale))
def test_a_scale_chooses_for_every_difficulty(scale: ModelScale):
    """
    A scale leaves no difficulty without a model, in the order of the levels.
    """
    assert list(scale.choices) == list(ItemDifficulty)


def test_the_max_scale_chooses_level_by_level():
    """
    The scale for a Claude Max subscription, level by level.
    """
    assert ModelScale.MAX.choices == {
        ItemDifficulty.MECHANICAL: ModelChoice(
            model=ModelAlias.SONNET, effort=EffortLevel.MEDIUM
        ),
        ItemDifficulty.ROUTINE: ModelChoice(
            model=ModelAlias.OPUS, effort=EffortLevel.MEDIUM
        ),
        ItemDifficulty.INTRICATE: ModelChoice(
            model=ModelAlias.OPUS, effort=EffortLevel.HIGH
        ),
        ItemDifficulty.DESIGN: ModelChoice(
            model=ModelAlias.OPUS, effort=EffortLevel.EXTRA_HIGH
        ),
        ItemDifficulty.OPEN_ENDED: ModelChoice(
            model=ModelAlias.FABLE, effort=EffortLevel.MEDIUM
        ),
    }


@pytest.mark.parametrize("scale", list(ModelScale))
def test_no_scale_chooses_fable_above_medium_effort(scale: ModelScale):
    """
    Fable is capped at medium effort, whatever scale is added.
    """
    fable_efforts = {
        choice.effort
        for choice in scale.choices.values()
        if choice.model is ModelAlias.FABLE
    }

    assert fable_efforts <= {EffortLevel.LOW, EffortLevel.MEDIUM}


def test_a_choice_is_labelled_by_its_model_and_its_effort():
    """
    The label a picker shows names both halves of the choice.
    """
    choice = ModelChoice(model=ModelAlias.OPUS, effort=EffortLevel.EXTRA_HIGH)

    assert choice.label == f"{ModelAlias.OPUS.label} · {EffortLevel.EXTRA_HIGH}"


@pytest.mark.parametrize("scale", list(ModelScale))
def test_a_scale_describes_itself_by_its_name_and_its_choice_for_each_difficulty(
    scale: ModelScale,
):
    """
    What ``basstler model-scale show`` prints for a scale.
    """
    assert scale.describe().splitlines() == [
        f"{scale}:",
        *(
            f"  {difficulty}: {choice.label}"
            for difficulty, choice in scale.choices.items()
        ),
    ]


# %% the personal setting


def test_no_setting_is_the_standard_scale():
    """
    A person who picked no scale is on the standard one.
    """
    assert ModelScaleSetting.from_yaml(text="") == ModelScaleSetting(
        scale=ModelScale.STANDARD
    )


@pytest.mark.parametrize("scale", list(ModelScale))
def test_a_setting_reads_back_what_it_renders(scale: ModelScale):
    """
    The file a setting writes is one it reads.
    """
    setting = ModelScaleSetting(scale=scale)

    assert ModelScaleSetting.from_yaml(text=setting.render()) == setting


def test_a_setting_naming_no_shipped_scale_is_refused():
    """
    A scale basstler does not ship is an error, not a fallback to the default.
    """
    rendered = ModelScaleSetting(scale=ModelScale.MAX).render()

    with pytest.raises(pydantic.ValidationError):
        ModelScaleSetting.from_yaml(text=rendered.replace(ModelScale.MAX, "unlimited"))


def test_a_missing_setting_file_is_the_default_setting(tmp_path: Path):
    """
    The plan site builds for an owner who never picked a scale.
    """
    assert (
        ModelScaleSetting.from_file(path=tmp_path / "absent.yaml")
        == ModelScaleSetting()
    )


# %% a person's own setting in a checked-out plans directory

BUILDER_LOGIN = "a-builder"
"""
The login of a person whose own scale file a plans directory may hold.
"""

BRANCH_DEFAULT = ModelScale.MAX
"""
The scale the branch's ``_model-scale.yaml`` holds in :func:`plans_directory`, which is
not :attr:`ModelScale.STANDARD`, so a result that is it can only come from that file.
"""

OWN_PICK = ModelScale.STANDARD
"""
The scale :data:`BUILDER_LOGIN` picked for themselves in :func:`plans_directory`.
"""


@pytest.fixture
def plans_directory(tmp_path: Path) -> Path:
    """
    :return: A plans directory whose branch default is :data:`BRANCH_DEFAULT` and whose
        builder picked :data:`OWN_PICK`.
    """
    TextFile(path=tmp_path / ProjectLocation.MODEL_SCALE.name).write(
        text=ModelScaleSetting(scale=BRANCH_DEFAULT).render()
    )
    personal = tmp_path / ProjectLocation.PERSONAL_MODEL_SCALES.name
    personal.mkdir()
    TextFile(
        path=personal / ModelScaleSetting.personal_file_name(login=BUILDER_LOGIN)
    ).write(text=ModelScaleSetting(scale=OWN_PICK).render())
    return tmp_path


@pytest.mark.parametrize(
    ("login", "expected"),
    [
        pytest.param(BUILDER_LOGIN, OWN_PICK, id="own file"),
        pytest.param(
            "someone-who-picked-none",
            BRANCH_DEFAULT,
            id="none picked: the branch default",
        ),
        pytest.param(None, BRANCH_DEFAULT, id="no login: the branch default"),
    ],
)
def test_a_plans_directory_gives_a_person_their_own_scale_else_the_default(
    plans_directory: Path, login: str | None, expected: ModelScale
):
    """
    The person's own file wins; with none, or with no login, the branch default applies.
    """
    assert (
        ModelScaleSetting.from_plans_directory(
            plans_directory=plans_directory, login=login
        ).scale
        == expected
    )


@pytest.mark.parametrize(
    "login",
    [
        pytest.param(BUILDER_LOGIN, id="a login"),
        pytest.param(None, id="no login"),
    ],
)
def test_the_scale_is_standard_when_neither_the_person_nor_the_branch_picked_one(
    tmp_path: Path, login: str | None
):
    """
    A plans directory with no personal file and no branch default file is on the safe
    side, the standard scale.
    """
    assert (
        ModelScaleSetting.from_plans_directory(
            plans_directory=tmp_path, login=login
        ).scale
        == ModelScale.STANDARD
    )


# %% a person's own table


class ModelScaleTableFile(PathEnumeration):
    """
    The table files a person might hand to ``set-table``.
    """

    OWN = Path(__file__).parent / "model_scale_tables" / "own_table.yaml"
    """
    The YAML that spells :func:`own_table` as a person writes it.
    """

    WITHOUT_DESIGN = (
        Path(__file__).parent / "model_scale_tables" / "table_without_design.yaml"
    )
    """
    A table file that leaves a difficulty out.
    """


@pytest.fixture
def own_table() -> dict[ItemDifficulty, ModelChoice]:
    """
    :return: A table that differs from every shipped scale.
    """
    return {
        ItemDifficulty.MECHANICAL: ModelChoice(
            model=ModelAlias.SONNET, effort=EffortLevel.MEDIUM
        ),
        ItemDifficulty.ROUTINE: ModelChoice(
            model=ModelAlias.SONNET, effort=EffortLevel.MEDIUM
        ),
        ItemDifficulty.INTRICATE: ModelChoice(
            model=ModelAlias.OPUS, effort=EffortLevel.MEDIUM
        ),
        ItemDifficulty.DESIGN: ModelChoice(
            model=ModelAlias.FABLE, effort=EffortLevel.MEDIUM
        ),
        ItemDifficulty.OPEN_ENDED: ModelChoice(
            model=ModelAlias.OPUS, effort=EffortLevel.MEDIUM
        ),
    }


def test_a_setting_reads_the_table_a_person_wrote(own_table):
    """
    A file with ``choices`` carries one model and effort per difficulty.
    """
    setting = ModelScaleSetting.from_yaml(
        text=TextFile(path=ModelScaleTableFile.OWN).read()
    )

    assert setting.choices == own_table


def test_an_own_scale_chooses_by_its_table(own_table):
    """
    With ``scale: own`` the choices in force are the table's.
    """
    setting = ModelScaleSetting(scale=OwnScale.OWN, choices=own_table)

    assert setting.choices_in_force == own_table


@pytest.mark.parametrize("scale", list(ModelScale))
def test_a_table_beside_a_named_scale_is_refused(scale: ModelScale, own_table):
    """
    A file cannot name a scale and carry a table, so no reader has to pick one.
    """
    with pytest.raises(pydantic.ValidationError, match="choices"):
        ModelScaleSetting(scale=scale, choices=own_table)


def test_an_own_scale_without_a_table_is_refused():
    """
    ``scale: own`` with no table to choose by is an error, not the standard scale.
    """
    with pytest.raises(pydantic.ValidationError, match="choices"):
        ModelScaleSetting.from_yaml(text="scale: own\n")


@pytest.mark.parametrize("scale", list(ModelScale))
def test_without_a_table_the_choices_in_force_are_the_scales(scale: ModelScale):
    """
    ``scale: standard | max`` works as it always did.
    """
    assert ModelScaleSetting(scale=scale).choices_in_force == scale.choices


def test_a_setting_reads_back_the_table_it_renders(own_table):
    """
    The file a table setting writes is one it reads.
    """
    setting = ModelScaleSetting(scale=OwnScale.OWN, choices=own_table)

    assert ModelScaleSetting.from_yaml(text=setting.render()) == setting


@pytest.mark.parametrize("missing", list(ItemDifficulty))
def test_a_table_missing_a_difficulty_is_refused(missing: ItemDifficulty, own_table):
    """
    No difficulty falls back to another choice, which could be a dearer one.
    """
    table = {
        difficulty: choice
        for difficulty, choice in own_table.items()
        if difficulty is not missing
    }

    with pytest.raises(pydantic.ValidationError, match=missing.value):
        ModelScaleSetting(scale=OwnScale.OWN, choices=table)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        pytest.param("model: opus", "model: gpt", id="unknown model"),
        pytest.param("effort: medium", "effort: enormous", id="unknown effort"),
        pytest.param("intricate:", "difficult:", id="unknown difficulty"),
    ],
)
def test_a_table_naming_something_unknown_is_refused(old: str, new: str):
    """
    A model, an effort or a difficulty basstler does not know is an error.
    """
    text = TextFile(path=ModelScaleTableFile.OWN).read().replace(old, new, 1)

    with pytest.raises(pydantic.ValidationError):
        ModelScaleSetting.from_yaml(text=text)


@pytest.mark.parametrize(
    "table_file",
    sorted(ModelScaleTableFile.OWN.parent.glob("refused_*.yaml")),
    ids=lambda path: path.stem,
)
def test_a_table_set_out_wrong_is_refused(table_file: Path):
    """
    A malformed table never reads as the standard scale.
    """
    with pytest.raises(pydantic.ValidationError):
        ModelScaleSetting.from_yaml(text=TextFile(path=table_file).read())


def test_a_table_that_is_not_a_mapping_is_refused():
    """
    A malformed table is an error, not an empty one.
    """
    with pytest.raises(pydantic.ValidationError):
        ModelScaleSetting.from_yaml(text="choices: [sonnet, opus]")


def test_a_setting_with_a_table_describes_it_difficulty_by_difficulty(own_table):
    """
    What ``basstler model-scale show`` prints for a person's own table.
    """
    lines = (
        ModelScaleSetting(scale=OwnScale.OWN, choices=own_table).describe().splitlines()
    )

    assert lines[1:] == [
        f"  {difficulty}: {choice.label}" for difficulty, choice in own_table.items()
    ]


def test_a_setting_without_a_table_describes_its_scale():
    """
    ``show`` prints a named scale as it always did.
    """
    assert (
        ModelScaleSetting(scale=ModelScale.MAX).describe() == ModelScale.MAX.describe()
    )


def test_a_plans_directory_gives_a_person_their_own_table(tmp_path: Path, own_table):
    """
    A person's file holding a table is read the way a named scale is.
    """
    personal = tmp_path / ProjectLocation.PERSONAL_MODEL_SCALES.name
    personal.mkdir()
    TextFile(
        path=personal / ModelScaleSetting.personal_file_name(login=BUILDER_LOGIN)
    ).write(text=ModelScaleSetting(scale=OwnScale.OWN, choices=own_table).render())

    setting = ModelScaleSetting.from_plans_directory(
        plans_directory=tmp_path, login=BUILDER_LOGIN
    )

    assert setting.choices_in_force == own_table
