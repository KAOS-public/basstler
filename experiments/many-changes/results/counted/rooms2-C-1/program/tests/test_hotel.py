import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hotel import Booking, Hotel  # noqa: E402


def test_messages_of_several_changes_are_sent_in_the_order_of_the_booking_numbers():
    """No command changes bookings out of the order of their numbers, so the hotel is asked directly."""
    hotel = Hotel()
    for number in (2, 1, 3):
        hotel.put(number, Booking("blue", number, number + 1, "ann", 1), "moved")
    hotel.send_messages()
    hotel.send_messages()
    assert [message["booking"] for message in hotel.messages_to("ann")] == [1, 2, 3]
