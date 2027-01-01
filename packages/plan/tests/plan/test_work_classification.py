"""
Tests for what kind of work an item is, which focus it serves and how large it is
expected to be: the values ``plan.yaml`` accepts, and how an item's focus follows its
plan's.
"""

from __future__ import annotations


import pytest

from basstler.plan.exceptions import (
    InvalidFocus,
    ItemServesSeveralAreas,
    MissingRequiredKey,
    PlanValidationError,
    UnknownManifestValue,
)
from basstler.plan.model import ManifestKey
from basstler.plan.structure import Plan
from basstler.plan.validation import PlanValidator
from basstler.plan.validation_configuration import ValidationConfiguration
from basstler.plan.work_classification import WorkKind, NewItemRequirement
from basstler.playbook.playbook import DefaultPlaybook

from basstler_testing.manifest_builders import manifest_item, minimal_plan

AREA = "research"
"""
An area of work a plan under test serves.
"""

OTHER_AREA = "tooling"
"""
A second area of work a plan under test serves.
"""

SIZE_BUCKET_NAME = "M"
"""
The size bucket an item under test is expected to fall in.
"""

# %% accepted values


@pytest.mark.parametrize("kind", list(WorkKind))
def test_validation_accepts_every_item_kind(kind):
    """
    Validation accepts every item kind.
    """
    items = [manifest_item("a", kind=kind.value)]
    PlanValidator(manifest=minimal_plan(items=items)).validate()


def test_validation_accepts_several_focuses_on_one_plan():
    """
    Validation accepts several focuses on one plan.
    """
    PlanValidator(manifest=minimal_plan(focus=[AREA, OTHER_AREA])).validate()


def test_validation_accepts_one_focus_on_an_item():
    """
    Validation accepts one focus on an item.
    """
    items = [manifest_item("a", focus=OTHER_AREA)]
    PlanValidator(manifest=minimal_plan(focus=[AREA], items=items)).validate()


def test_validation_accepts_a_size_bucket_name_on_an_item():
    """
    Any name is accepted: which buckets exist is the priority policy's to say.
    """
    items = [manifest_item("a", size=SIZE_BUCKET_NAME)]
    PlanValidator(manifest=minimal_plan(items=items)).validate()


# %% refused values


def test_validation_rejects_an_unknown_item_kind():
    """
    Validation rejects an unknown item kind.
    """
    items = [manifest_item("a", kind="chore")]
    problems = PlanValidator(manifest=minimal_plan(items=items)).problems
    assert problems == [
        UnknownManifestValue(key=ManifestKey.KIND, value="chore", item_identifier="a")
    ]


def test_validation_rejects_a_plan_focus_that_is_no_list():
    """
    Validation rejects a plan focus that is no list.
    """
    problems = PlanValidator(manifest=minimal_plan(focus=AREA)).problems
    assert problems == [InvalidFocus(value=AREA, item_identifier=None)]


def test_validation_rejects_a_plan_focus_entry_that_is_no_area_name():
    """
    Validation rejects a plan focus entry that is no area name.
    """
    problems = PlanValidator(manifest=minimal_plan(focus=[AREA, 3])).problems
    assert problems == [InvalidFocus(value=[AREA, 3], item_identifier=None)]


def test_validation_rejects_an_item_focus_that_is_no_area_name():
    """
    Validation rejects an item focus that is no area name.
    """
    items = [manifest_item("a", focus=3)]
    problems = PlanValidator(manifest=minimal_plan(items=items)).problems
    assert problems == [InvalidFocus(value=3, item_identifier="a")]


def test_validation_rejects_several_focuses_on_one_item():
    """
    Validation rejects several focuses on one item.
    """
    focus = [AREA, OTHER_AREA]
    items = [manifest_item("a", focus=focus)]
    problems = PlanValidator(manifest=minimal_plan(items=items)).problems
    assert problems == [ItemServesSeveralAreas(item_identifier="a", areas=focus)]


def test_validation_rejects_an_item_size_that_is_no_bucket_name():
    """
    An item falls in one bucket, so a list of them is refused.
    """
    size = [SIZE_BUCKET_NAME]
    items = [manifest_item("a", size=size)]
    problems = PlanValidator(manifest=minimal_plan(items=items)).problems
    assert problems == [
        UnknownManifestValue(key=ManifestKey.SIZE, value=size, item_identifier="a")
    ]


def test_a_rejected_classification_is_reported_with_the_other_problems():
    """
    A rejected classification is reported with the other problems.
    """
    items = [manifest_item("a", kind="chore")]
    with pytest.raises(PlanValidationError) as error:
        PlanValidator(manifest=minimal_plan(focus=AREA, items=items)).validate()
    assert error.value.problems == [
        InvalidFocus(value=AREA, item_identifier=None),
        UnknownManifestValue(key=ManifestKey.KIND, value="chore", item_identifier="a"),
    ]


# %% a new item must say what kind it is


def test_a_save_requires_a_kind_on_an_item_the_saved_plan_lacks():
    """
    A save requires a kind on an item the saved plan lacks.
    """
    items = [manifest_item("old", kind=None), manifest_item("new", kind=None)]
    validator = PlanValidator(
        manifest=minimal_plan(items=items), saved_item_identifiers=frozenset({"old"})
    )
    assert validator.problems == [
        MissingRequiredKey(item_identifier="new", key=ManifestKey.KIND)
    ]


def test_a_save_accepts_a_new_item_that_has_a_kind():
    """
    A save accepts a new item that has a kind.
    """
    items = [manifest_item("new", kind=WorkKind.BUG.value)]
    PlanValidator(
        manifest=minimal_plan(items=items), saved_item_identifiers=frozenset()
    ).validate()


def test_a_playbook_without_the_requirement_leaves_the_kind_optional():
    """
    A playbook without the requirement leaves the kind optional.
    """
    playbook = DefaultPlaybook().without_components(*NewItemRequirement.defaults)
    items = [manifest_item("new", kind=None)]
    PlanValidator(
        manifest=minimal_plan(items=items),
        saved_item_identifiers=frozenset(),
        configuration=ValidationConfiguration.from_playbook(playbook=playbook),
    ).validate()


def test_the_default_playbook_requires_what_the_defaults_name():
    """
    The default playbook requires what the defaults name.
    """
    assert DefaultPlaybook().components_of(kind=NewItemRequirement) == (
        NewItemRequirement.defaults
    )


# %% how a plan reads its classification


def test_an_item_without_a_focus_serves_its_plans():
    """
    An item without a focus serves its plans.
    """
    focus = [AREA, OTHER_AREA]
    plan = Plan.from_mapping(data=minimal_plan(focus=focus))
    assert plan.items[0].focus == focus


def test_an_item_focus_replaces_its_plans():
    """
    An item focus replaces its plans.
    """
    items = [manifest_item("a", focus=OTHER_AREA)]
    plan = Plan.from_mapping(data=minimal_plan(focus=[AREA], items=items))
    assert plan.items[0].focus == [OTHER_AREA]


def test_an_item_and_plan_without_focus_serve_none():
    """
    An item and plan without focus serve none.
    """
    plan = Plan.from_mapping(data=minimal_plan())
    assert plan.items[0].focus == []


def test_an_item_reads_its_kind():
    """
    An item reads its kind.
    """
    items = [manifest_item("a", kind=WorkKind.BUG.value)]
    assert (
        Plan.from_mapping(data=minimal_plan(items=items)).items[0].kind == WorkKind.BUG
    )


def test_an_item_without_a_kind_has_none():
    """
    An item without a kind has none.
    """
    items = [manifest_item("a", kind=None)]
    assert Plan.from_mapping(data=minimal_plan(items=items)).items[0].kind is None


def test_an_item_reads_its_size_estimate():
    """
    The manifest's ``size`` is the item's estimate.
    """
    items = [manifest_item("a", size=SIZE_BUCKET_NAME)]
    plan = Plan.from_mapping(data=minimal_plan(items=items))
    assert plan.items[0].size_estimate == SIZE_BUCKET_NAME


def test_an_item_without_a_size_has_no_estimate():
    """
    The builders' item names no size.
    """
    assert Plan.from_mapping(data=minimal_plan()).items[0].size_estimate is None
