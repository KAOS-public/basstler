"""Commands about the present time and confirming in time."""
from roombook import values


def now(state, command):
    state.now = values.whole(command["time"], at_least=state.now)
    _end_late_waiting(state)
    _cancel_unconfirmed(state)


def set_confirm(state, command):
    state.confirm_within = values.whole_or_null(command["minutes"], at_least=1)


def _end_late_waiting(state):
    for request in list(state.waiting.values()):
        if request.start < state.now:
            del state.waiting[request.number]


def _cancel_unconfirmed(state):
    if state.confirm_within is None:
        return
    deadline = state.now + state.confirm_within
    state.cancel_bookings([
        booking for booking in state.bookings.values()
        if not booking.confirmed
        and not state.has_started(booking)
        and booking.start < deadline
    ])
