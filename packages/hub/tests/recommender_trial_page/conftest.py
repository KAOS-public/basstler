"""
The fixtures of the trial page's tests.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from playwright.sync_api import Page

from .trial_page import FakeDatabase, TrialPage

# %% the page with the sample documents


@pytest.fixture
def trial_page(browser_page: Page) -> Iterator[TrialPage]:
    """
    :param browser_page: A fresh page in the browser.
    :return: The trial page, not yet loaded, whose scripts must raise no error.
    """
    trial_page = TrialPage(page=browser_page, database=FakeDatabase.with_samples())
    yield trial_page
    assert trial_page.errors == []
