import pytest

from bank import Bank
from commands import answer


@pytest.fixture
def send():
    """Send one command to a fresh bank that lasts for the test."""
    bank = Bank()

    def send_command(do, **values):
        return answer(bank, {"do": do, **values})

    return send_command
