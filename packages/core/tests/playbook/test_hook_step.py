"""
Tests for :mod:`basstler.playbook.hook_step`: the hook steps distributions register,
each imported once it is its turn, and refused when it is registered wrongly.
"""

from __future__ import annotations

from importlib.metadata import EntryPoint
from pathlib import Path

import pytest
from basstler_testing.constants.paths import DatasetLocation, PlaybookSnippet
from basstler_testing.plugin_hooks import ending_turn

from basstler.class_property import classproperty
from basstler.playbook import contribution
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import (
    ContributionEntryPointGroup,
    PackageContribution,
    RegisteredHookSteps,
)
from basstler.playbook.exceptions import MisregisteredHookStep
from basstler.playbook.hook_step import HookStepGroup
from basstler.playbook.playbook import DefaultPlaybook, Playbook, PlaybookFile
from basstler.playbook.turn_end import TurnEnd, TurnEndPhase, TurnEndStep

from .components import LabelledComponent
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


# %% a step is imported when it is its turn


def test_a_step_a_turn_never_reaches_is_not_imported(tmp_path: Path, register):
    """
    A turn kept going by its first step ends before the later step's missing module is
    looked for.
    """
    register(
        entry_naming(ReviewAskingStep, HookStepGroup.TURN_END_CHANGE_THE_WORK),
        MISNAMED_STEP,
    )
    turn = ending_turn(DatasetLocation.TURN_AWAITING_NO_SUBAGENT)

    answer = TurnEnd(playbook=RegisteredHookSteps()).run(
        project_root=tmp_path, turn=turn
    )

    assert answer == ReviewAskingStep().run(project_root=tmp_path, turn=turn)


def test_a_misnamed_step_is_refused_at_its_turn(register):
    """
    Reaching a step whose module does not exist raises, naming the module.
    """
    register(MISNAMED_STEP)

    with pytest.raises(ModuleNotFoundError) as refusal:
        list(TurnEnd(playbook=RegisteredHookSteps()).ordered_steps)

    assert MISNAMED_STEP.module == refusal.value.name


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
    A hook never reads the contributions, so a step in one is refused rather than left
    out of the turn's end.
    """
    register(entry_naming(StepContribution, ContributionEntryPointGroup.CONTRIBUTIONS))

    with pytest.raises(MisregisteredHookStep) as refusal:
        DefaultPlaybook()

    assert refusal.value.registration == StepContribution.__name__


# %% the same steps, whichever way they are read


def test_the_default_playbook_holds_the_registered_steps(register):
    """
    A project building on the default playbook finds the registered steps in it.
    """
    register(entry_naming(ReviewAskingStep, HookStepGroup.TURN_END_CHANGE_THE_WORK))

    assert DefaultPlaybook().components_of(kind=TurnEndStep) == (ReviewAskingStep(),)


def test_a_project_without_a_playbook_module_reads_the_registered_steps(
    tmp_path: Path,
):
    """
    Without a playbook module, a hook reads the registrations alone.
    """
    source = PlaybookFile(project_root=tmp_path).hook_steps()

    assert source == RegisteredHookSteps()


def test_a_project_with_a_playbook_module_runs_only_the_steps_it_holds(register):
    """
    A project's own playbook without the registered step keeps it from running.
    """
    register(entry_naming(ReviewAskingStep, HookStepGroup.TURN_END_CHANGE_THE_WORK))
    source = PlaybookFile(project_root=PlaybookSnippet.EMPTY).hook_steps()

    assert list(TurnEnd(playbook=source).ordered_steps) == []


def test_a_playbook_lists_the_steps_of_one_group():
    """
    A playbook answers with its steps of the group asked for, and no other component.
    """
    playbook = Playbook(
        components=(LabelledComponent(label="no step"), ReviewAskingStep())
    )

    assert {
        phase: tuple(playbook.steps_in_group(kind=TurnEndStep, group=phase.value))
        for phase in TurnEndPhase
    } == {
        TurnEndPhase.CHANGE_THE_WORK: (ReviewAskingStep(),),
        TurnEndPhase.ACT_ON_PUSHED_WORK: (),
    }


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
