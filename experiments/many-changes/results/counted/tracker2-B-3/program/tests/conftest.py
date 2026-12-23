"""Fixtures shared by the test files."""
import pytest

from tracker import Tracker


@pytest.fixture
def send():
    """A tracker with items 1 and 2, assigned to ann, and the users ann and bob."""
    tracker = Tracker()

    def send_command(do, **fields):
        return tracker.answer({"do": do, **fields})

    for user in ["ann", "bob"]:
        send_command("add_user", user=user)
    for number, title in enumerate(["a", "b"], start=1):
        send_command("create", title=title)
        send_command("assign", item=number, user="ann")
    return send_command
