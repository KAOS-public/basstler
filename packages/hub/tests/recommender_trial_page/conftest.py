"""
The fixtures of the trial page's tests.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from basstler_testing.browser_fixtures import PAGE_TIMEOUT_MILLISECONDS, WebScheme
from playwright.sync_api import Browser

from .fake_database import FakeDatabase
from .trial_page import Device, TrialPage

# %% devices


def open_device(*, browser: Browser, database: FakeDatabase) -> Iterator[Device]:
    """
    :param browser: The browser the device runs.
    :param database: The documents behind its pages.
    :return: A device that reaches no network and whose pages must raise no error.
    """
    context = browser.new_context()
    context.set_default_timeout(PAGE_TIMEOUT_MILLISECONDS)
    context.route(
        lambda address: WebScheme.is_scheme_of(address=address),
        lambda route: route.abort(),
    )
    device = Device(context=context, database=database)
    yield device
    context.close()
    assert device.errors == []


@pytest.fixture
def database() -> FakeDatabase:
    """
    :return: A database holding the sample documents.
    """
    return FakeDatabase.with_samples()


@pytest.fixture
def device(browser: Browser, database: FakeDatabase) -> Iterator[Device]:
    """
    :return: The reader's device.
    """
    yield from open_device(browser=browser, database=database)


@pytest.fixture
def other_device(browser: Browser, database: FakeDatabase) -> Iterator[Device]:
    """
    :return: Another device of the same reader, with the same database behind it.
    """
    yield from open_device(browser=browser, database=database)


@pytest.fixture
def trial_page(device: Device) -> TrialPage:
    """
    :return: The trial page on the reader's device, not yet loaded.
    """
    return device.new_tab()


@pytest.fixture
def daily_page(device: Device) -> TrialPage:
    """
    :return: The page over all the daily documents, not yet loaded.
    """
    device.database.answer_everything_from(other=FakeDatabase.with_daily_samples())
    return device.new_tab()


@pytest.fixture
def further_page(device: Device) -> TrialPage:
    """
    :return: The page over the daily documents with all they may hold, not yet loaded.
    """
    device.database.answer_everything_from(other=FakeDatabase.with_further_samples())
    return device.new_tab()


@pytest.fixture
def linked_page(device: Device) -> TrialPage:
    """
    :return: The page over the further documents with links to the work they name, not
        yet loaded.
    """
    device.database.answer_everything_from(other=FakeDatabase.with_linked_samples())
    return device.new_tab()


@pytest.fixture
def full_page(device: Device) -> TrialPage:
    """
    :return: The page over five entries with all they can have, not yet loaded.
    """
    device.database.answer_everything_from(other=FakeDatabase.with_full_samples())
    return device.new_tab()
