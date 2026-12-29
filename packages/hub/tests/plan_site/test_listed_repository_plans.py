"""
Tests for :mod:`basstler.plan_site.listed_repository_plans`: the plans of the
repositories the site publishes.
"""

from __future__ import annotations

from basstler.github.repository import Repository
from basstler.plan.dependencies import PlanDirectory
from basstler.plan_site.listed_repository_plans import ListedRepositoryPlans
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.plan.other_repository_notes import NotesRepository

# %% reading a listed repository's plans


def listed_other_repository() -> tuple[ListedRepositoryPlans, PlanDirectory]:
    """
    :return: A listing of :attr:`NotesRepository.OTHER`'s plans, and those plans.
    """
    plans = PlanDirectory(
        directory=DatasetLocation.PLANS, repository=NotesRepository.OTHER.repository
    )
    listed = ListedRepositoryPlans()
    listed.add(repository=NotesRepository.OTHER.repository, plans=plans)
    return listed, plans


def test_a_listed_repository_s_plans_are_read_from_the_listing():
    """
    A listed repository s plans are read from the listing.
    """
    listed, plans = listed_other_repository()
    assert listed.read(repository=NotesRepository.OTHER.repository) is plans


def test_a_listed_repository_named_in_another_case_is_read_too():
    """
    GitHub names a repository regardless of case.
    """
    listed, plans = listed_other_repository()
    other = NotesRepository.OTHER.repository
    assert (
        listed.read(repository=Repository.parse(text=other.full_name.upper())) is plans
    )


def test_a_repository_not_listed_cannot_be_read():
    """
    A repository not listed cannot be read.
    """
    listed, _ = listed_other_repository()
    assert listed.read(repository=NotesRepository.UNREADABLE.repository) is None
