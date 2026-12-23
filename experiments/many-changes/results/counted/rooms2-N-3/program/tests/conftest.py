import pytest

from protocol import answer
from store import Store


@pytest.fixture
def send():
    """Send one command to a fresh program state and return its answer."""
    store = Store()

    def send_command(do, **fields):
        return answer(store, {"do": do, **fields})

    return send_command


@pytest.fixture
def blue(send):
    """The `send` function, with a room named blue already added."""
    send("add_room", room="blue", seats=8)
    return send
