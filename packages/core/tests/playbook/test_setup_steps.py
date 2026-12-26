"""
Tests for :mod:`basstler.playbook.setup_steps`.
"""

from __future__ import annotations

from pathlib import Path

from basstler.playbook.playbook import Playbook
from basstler.playbook.setup_steps import RepositoryCheckout, SetupChecklist

from .components import LabelledComponent, StepsNamingTheCheckout, TitledStep

CHECKOUT = RepositoryCheckout(working_tree=Path("/projects/clone"), environment={})
"""
The repository checkout every checklist below is worked out for.
"""


def test_the_checklist_lists_every_contributed_step_in_playbook_order():
    """
    Every setup steps component adds its steps, in playbook order.
    """
    playbook = Playbook(
        components=(
            StepsNamingTheCheckout(prefix="first for"),
            LabelledComponent(label="not a setup step"),
            StepsNamingTheCheckout(prefix="then for"),
        )
    )

    assert SetupChecklist.from_repository_checkout(
        playbook=playbook, repository_checkout=CHECKOUT
    ) == SetupChecklist(
        steps=(
            TitledStep(step_title="first for clone"),
            TitledStep(step_title="then for clone"),
        )
    )


def test_the_checklist_numbers_each_step_under_its_heading():
    """
    The printed checklist numbers the steps from one under its heading.
    """
    first, second = TitledStep(step_title="first"), TitledStep(step_title="second")

    assert SetupChecklist(steps=(first, second)).render() == "\n\n".join(
        [SetupChecklist.heading, first.render(number=1), second.render(number=2)]
    )
