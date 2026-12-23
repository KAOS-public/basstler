"""Messages of one command that does several things to several bookings."""

from store import Store


def test_one_command_sends_in_the_order_of_booking_numbers():
    store = Store()
    store.add_room("blue", 8)
    for start in (0, 10, 20):
        store.book("blue", start, start + 10, "ann", 1)
    with store.sending_messages():
        store.cancel(3)
        store.book("blue", 40, 50, "ann", 1)
        store.move(2, "blue", 60, 70)
        store.cancel(1)
    sent = [(m["kind"], m["booking"]) for m in store.messages_to("ann")]
    assert sent == [
        ("cancelled", 1), ("moved", 2), ("cancelled", 3), ("booked", 4),
    ]
