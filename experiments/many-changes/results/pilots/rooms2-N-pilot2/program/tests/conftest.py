import pytest

import commands
from state import State


@pytest.fixture
def run():
    """Rooms blue and red, joined as hall; green stands apart."""
    state = State()

    def send(do, **fields):
        return commands.answer(state, {"do": do, **fields})

    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=4)
    send("add_room", room="green", seats=2)
    assert send("join", room="hall", parts=["blue", "red"]) == {"ok": True}
    return send
