import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from booking_system import BookingSystem  # noqa: E402


@pytest.fixture
def run():
    """Send one command, given as keywords, to a fresh system."""
    system = BookingSystem()

    def send(do, **fields):
        return system.answer({"do": do, **fields})

    return send


@pytest.fixture
def blue(run):
    """A system that already has the room `blue`."""
    run("add_room", room="blue", seats=8)
    return run
