"""
What the tests of GitHub's clients share.
"""

from __future__ import annotations

import pytest

from .api_stand_in import RecordingApiServer


@pytest.fixture
def api_server():
    """
    Serve a recording stand-in for the API while the test runs.
    """
    with RecordingApiServer().serving() as server:
        yield server
