"""What the tests share: the program's modules and a fresh program to ask."""
import pytest

from commands import answer
from store import Store


@pytest.fixture
def ask():
    """Return a function answering requests from one store kept in memory."""
    store = Store()
    return lambda request: answer(store, request)
