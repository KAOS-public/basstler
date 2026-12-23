import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from booking import commands, rooms


@pytest.fixture
def run():
    """Sends commands to a building that has the room blue with 8 seats."""
    building = rooms.Building()

    def send(do, **fields):
        return commands.answer(building, {"do": do, **fields})

    send("add_room", room="blue", seats=8)
    return send
