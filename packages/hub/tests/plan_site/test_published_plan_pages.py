"""
Tests for :mod:`basstler.plan_site.published_plan_pages`: where linked plan pages are
published.
"""

from __future__ import annotations

from basstler_testing.plan.other_repository_notes import NotesRepository

from .plan_page_builders import SITE_PLAN_PAGES

# %% a plan's page address


def test_a_plan_of_the_linking_page_s_notes_is_published_under_its_repository():
    assert SITE_PLAN_PAGES.plan_page_url("a-plan") == (
        SITE_PLAN_PAGES.site_address.plan_url(
            SITE_PLAN_PAGES.notes_repository, "a-plan"
        )
    )


def test_a_plan_of_another_repository_s_notes_is_published_under_that_repository():
    other = NotesRepository.OTHER.repository
    assert SITE_PLAN_PAGES.plan_page_url(
        "a-plan", other
    ) == SITE_PLAN_PAGES.site_address.plan_url(other, "a-plan")
