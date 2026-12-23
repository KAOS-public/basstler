import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from commands import answer  # noqa: E402
from store import Store  # noqa: E402


@pytest.fixture
def ask():
    """Send a command to one fresh program state and return the answer."""
    store = Store()

    def send(do, **fields):
        return answer(store, {"do": do, **fields})

    return send


@pytest.fixture
def blue(ask):
    """Like `ask`, with the room "blue" already added."""
    ask("add_room", room="blue", seats=8)
    return ask
