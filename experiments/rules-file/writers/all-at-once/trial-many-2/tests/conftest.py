import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import answer  # noqa: E402
from model import House  # noqa: E402


@pytest.fixture
def ask():
    """Sends one request to a fresh house: ask("book", room="r1", ...)."""
    house = House()

    def send(action, **fields):
        fields = {key.rstrip("_"): value for key, value in fields.items()}
        return answer(house, {"action": action, **fields})

    return send


@pytest.fixture
def hotel(ask):
    """A house with the rooms r1 (2 beds, 5000) and r2 (3 beds, 8000)."""
    ask("add_room", room="r1", beds=2, price=5000)
    ask("add_room", room="r2", beds=3, price=8000)
    return ask
