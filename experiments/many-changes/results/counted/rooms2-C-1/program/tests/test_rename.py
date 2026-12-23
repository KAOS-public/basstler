import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hotel import Booking, Hotel  # noqa: E402


def test_rename_keeps_the_order_of_waiting_requests_and_changes():
    hotel = Hotel()
    hotel.add_room("blue", 8)
    for person in ("ann", "bo", "ann"):
        hotel.wait_for(Booking("blue", 0, 10, person, 1))
    hotel.rename_person("ann", "anna")
    assert [(number, b.person) for number, b in hotel.waiting_in("blue")] == [(3, "anna"), (2, "bo"), (1, "anna")]
    assert hotel.changes == {}
