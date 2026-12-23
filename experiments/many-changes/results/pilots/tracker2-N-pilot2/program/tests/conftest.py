"""Fixtures that the tests share."""
import pytest

from tracker import Tracker


@pytest.fixture
def tracker():
    """A tracker that holds one item, number 1."""
    tracker = Tracker()
    tracker.handle({"do": "create", "title": "Paint the door"})
    return tracker
