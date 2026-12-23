"""
Tests for :mod:`basstler.playbook.hook_step`: the hook steps distributions register,
each imported once it is its turn, and refused when it is registered wrongly.
"""

from __future__ import annotations

from importlib.metadata import EntryPoint

import pytest

from basstler.class_property import classproperty
from basstler.playbook import contribution
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import (
    ContributionEntryPointGroup,
    PackageContribution,
)
from basstler.playbook.exceptions import MisregisteredHookStep
from basstler.playbook.hook_step import HookStepGroup
from basstler.playbook.playbook import DefaultPlaybook
from basstler.playbook.turn_end import TurnEndStep

from .turn_end_steps import ReviewAskingStep, SecondReviewAskingStep

# %% registering steps


def entry_naming(
    registered_class: type,
    group: HookStepGroup | ContributionEntryPointGroup,
    *,
    entry_name: str = "step",
) -> EntryPoint:
    """
    :param registered_class: The class the entry names.
    :param group: The group it is registered under.
    :param entry_name: The name it is registered by.
    :return: The entry a distribution registers it with.
    """
    return EntryPoint(
        entry_name,
        f"{registered_class.__module__}:{registered_class.__name__}",
        group,
    )


MISNAMED_STEP = EntryPoint(
    "misnamed",
    "basstler.no_such_module:NoSuchStep",
    HookStepGroup.TURN_END_ACT_ON_PUSHED_WORK,
)
"""
An entry naming a module nothing holds, in the last phase of a turn's end.
"""


@pytest.fixture
def register(monkeypatch: pytest.MonkeyPatch):
    """
    :return: Makes the entries it is given the only ones installed.
    """

    def register_only(*entries: EntryPoint) -> None:
        """
        :param entries: The entries to answer with, whatever is installed.
        """
        monkeypatch.setattr(
            contribution,
            contribution.entry_points.__name__,
            lambda group: [entry for entry in entries if entry.group == group],
        )

    return register_only


# %% registrations no hook could run


def test_a_misnamed_step_is_refused_by_every_reader_of_the_default_playbook(register):
    """
    The default playbook, which running a ``basstler`` command and the plugin's build
    read, holds every registered step, so a wrong name is found without ending a turn.
    """
    register(MISNAMED_STEP)

    with pytest.raises(ModuleNotFoundError):
        DefaultPlaybook()


@pytest.mark.parametrize(
    ("registered_class", "group"),
    [
        (ReviewAskingStep, HookStepGroup.TURN_END_ACT_ON_PUSHED_WORK),
        (PlaybookComponent, HookStepGroup.TURN_END_CHANGE_THE_WORK),
    ],
)
def test_an_entry_in_a_group_it_does_not_run_in_is_refused(
    registered_class: type, group: HookStepGroup, register
):
    """
    A step under another phase's group, or something that is no step, is refused.
    """
    entry = entry_naming(registered_class, group)
    register(entry)

    with pytest.raises(MisregisteredHookStep) as refusal:
        DefaultPlaybook()

    assert (refusal.value.step_path, refusal.value.registration) == (entry.value, group)


class StepContribution(PackageContribution):
    """
    A contribution holding a hook step instead of registering it.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (ReviewAskingStep(),)


def test_a_step_held_by_a_contribution_is_refused(register):
    """
    A hook looks for its steps among the registered ones, so a step in a contribution is
    refused rather than left out.
    """
    register(entry_naming(StepContribution, ContributionEntryPointGroup.CONTRIBUTIONS))

    with pytest.raises(MisregisteredHookStep) as refusal:
        DefaultPlaybook()

    assert refusal.value.registration == StepContribution.__name__


# %% where a registered step is found


def test_the_default_playbook_holds_the_registered_steps(register):
    """
    A project building on the default playbook finds the registered steps in it.
    """
    register(entry_naming(ReviewAskingStep, HookStepGroup.TURN_END_CHANGE_THE_WORK))

    assert DefaultPlaybook().components_of(kind=TurnEndStep) == (ReviewAskingStep(),)


def test_the_steps_of_a_group_are_in_the_order_of_their_entry_point_names(register):
    """
    The order installed distributions are listed in differs between machines.
    """
    group = HookStepGroup.TURN_END_CHANGE_THE_WORK
    register(
        entry_naming(ReviewAskingStep, group, entry_name="second"),
        entry_naming(SecondReviewAskingStep, group, entry_name="first"),
    )

    assert DefaultPlaybook().components_of(kind=TurnEndStep) == (
        SecondReviewAskingStep(),
        ReviewAskingStep(),
    )
