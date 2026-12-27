"""
Tests for :mod:`basstler.plan_site.published_plan_pages`: where linked plan pages are
published.
"""

from __future__ import annotations

from basstler_testing.plan.other_repository_notes import NotesRepository

from .plan_page_builders import SITE_PLAN_PAGES

# %% a plan's page address


def test_a_plan_of_the_linking_page_s_notes_is_published_under_its_repository():
    """
    A plan of the linking page s notes is published under its repository.
    """
    assert SITE_PLAN_PAGES.plan_page_url(plan_id="a-plan") == (
        SITE_PLAN_PAGES.site_address.plan_url(
            repository=SITE_PLAN_PAGES.notes_repository, plan_identifier="a-plan"
        )
    )


def test_a_plan_of_another_repository_s_notes_is_published_under_that_repository():
    """
    A plan of another repository s notes is published under that repository.
    """
    other = NotesRepository.OTHER.repository
    assert SITE_PLAN_PAGES.plan_page_url(
        plan_id="a-plan", notes_repository=other
    ) == SITE_PLAN_PAGES.site_address.plan_url(
        repository=other, plan_identifier="a-plan"
    )
