"""
Tests for the ``basstler find-work`` commands on a sample project, without a defect and
with one planted for each finder.
"""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest

from basstler.text_file import TextFile
from basstler.work_finding.command_line import (
    FindWorkExitCode,
    check_finding,
    print_every_finding,
    print_next_work,
    record_tests,
    search_project,
)

from basstler_testing.constants.paths import DatasetLocation

# %% planted defects


@dataclass(frozen=True, kw_only=True)
class PlantedDefect:
    """
    One defect put into the sample project.
    """

    finder_name: str
    """
    The finder that finds it, which is also the directory of the files planting it.
    """

    identifier: str
    """
    What the finding is named, after the finder's name.
    """

    def plant_in(self, *, root: Path) -> None:
        """
        :param root: The sample project to put the defect into.
        """
        shutil.copytree(
            DatasetLocation.PLANTED_DEFECTS.value / self.finder_name,
            root,
            dirs_exist_ok=True,
        )


PLANTED_DEFECTS = [
    PlantedDefect(
        finder_name="missing-command",
        identifier="README.md:basstler shop price --land DE",
    ),
    PlantedDefect(
        finder_name="undocumented-command",
        identifier="basstler_playbook.py:basstler shop price",
    ),
    PlantedDefect(
        finder_name="unread-setting",
        identifier="shop/shipping.py:Shipping.is_express",
    ),
    PlantedDefect(
        finder_name="error-without-next-step",
        identifier="shop/shipping.py:NothingToSend",
    ),
    PlantedDefect(finder_name="broken-reference", identifier="shop/shipping.py:Parcel"),
    PlantedDefect(
        finder_name="untested-function",
        identifier="shop/shipping.py:Shipping.cost_abroad",
    ),
    PlantedDefect(
        finder_name="repeated-function",
        identifier="shop/shipping.py:Shipping.weight_cost",
    ),
    PlantedDefect(
        finder_name="unused-definition",
        identifier="shop/shipping.py:Shipping.is_domestic",
    ),
]
"""
One defect for each finder.
"""


@pytest.fixture(params=PLANTED_DEFECTS, ids=lambda defect: defect.finder_name)
def planted_defect(request: pytest.FixtureRequest) -> PlantedDefect:
    """
    :return: Each planted defect in turn.
    """
    return request.param


@pytest.fixture
def printed(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    """
    :return: What the commands print.
    """
    caplog.set_level(logging.INFO)
    return caplog


# %% the loop's end


def test_a_defect_is_found_for_every_finder(clean_project, monkeypatch):
    """
    Each finder has a planted defect, so a finder added without one is noticed.
    """
    monkeypatch.chdir(clean_project)

    finders = search_project(runs=clean_project / "runs").finders

    assert {finder.finder_name for finder in finders} == {
        defect.finder_name for defect in PLANTED_DEFECTS
    }


def test_nothing_is_left_in_a_project_without_a_defect(clean_project, monkeypatch):
    """
    Once its tests are recorded, the project without a defect ends the loop.
    """
    monkeypatch.chdir(clean_project)
    runs = clean_project.parent / "runs"
    record_tests(runs, "-q")

    assert print_next_work(runs=runs) is FindWorkExitCode.NOTHING_LEFT


def test_only_the_planted_defect_is_found(
    planted_defect, clean_project, monkeypatch, printed
):
    """
    A planted defect is found by its finder and by no other.
    """
    planted_defect.plant_in(root=clean_project)
    monkeypatch.chdir(clean_project)
    runs = clean_project.parent / "runs"
    record_tests(runs, "-q")

    found = print_every_finding(runs=runs)

    assert found is FindWorkExitCode.SUCCESS
    assert printed.messages == [
        f"{planted_defect.finder_name}:{planted_defect.identifier}"
    ]


# %% one finding


def test_the_check_fails_until_the_defect_is_fixed(clean_project, monkeypatch):
    """
    The check of a finding fails while the defect is there and passes without it.
    """
    [defect] = [
        defect
        for defect in PLANTED_DEFECTS
        if defect.finder_name == "unused-definition"
    ]
    identifier = f"{defect.finder_name}:{defect.identifier}"
    monkeypatch.chdir(clean_project)

    fixed = check_finding(identifier)
    defect.plant_in(root=clean_project)
    planted = check_finding(identifier)

    assert (fixed, planted) == (
        FindWorkExitCode.SUCCESS,
        FindWorkExitCode.STILL_FOUND,
    )


@pytest.mark.parametrize("finder_name", ["untested-function", "misspelt-finder"])
def test_a_finding_whose_finder_does_not_run_is_not_called_fixed(
    finder_name, clean_project, monkeypatch
):
    """
    Without a record no untested function is searched for, so none is called fixed.
    """
    monkeypatch.chdir(clean_project)

    checked = check_finding(f"{finder_name}:shop/order.py:Order.total")

    assert checked is FindWorkExitCode.NOT_CHECKED


def test_a_finding_set_aside_is_not_proposed_again(clean_project, monkeypatch):
    """
    A finding whose name the set-aside file holds no longer keeps the loop going.
    """
    [defect] = [
        defect
        for defect in PLANTED_DEFECTS
        if defect.finder_name == "unused-definition"
    ]
    defect.plant_in(root=clean_project)
    monkeypatch.chdir(clean_project)
    set_aside = clean_project.parent / "set-aside.txt"
    TextFile(path=set_aside).write(text=f"{defect.finder_name}:{defect.identifier}\n")

    assert print_next_work() is FindWorkExitCode.SUCCESS
    assert print_next_work(set_aside=set_aside) is FindWorkExitCode.NOTHING_LEFT


def test_work_outside_the_areas_asked_for_is_not_proposed(clean_project, monkeypatch):
    """
    A defect in one directory is not proposed when another is asked for.
    """
    [defect] = [
        defect
        for defect in PLANTED_DEFECTS
        if defect.finder_name == "unused-definition"
    ]
    defect.plant_in(root=clean_project)
    monkeypatch.chdir(clean_project)

    assert print_next_work("README.md") is FindWorkExitCode.NOTHING_LEFT
    assert print_next_work("shop") is FindWorkExitCode.SUCCESS
