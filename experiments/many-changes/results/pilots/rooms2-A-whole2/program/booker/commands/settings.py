"""Opening hours, confirmation and the clock."""

from booker import changes, fields
from booker.times import DAY


def set_hours(state, command):
    opens = fields.whole(command["open"])
    closes = fields.whole(command["close"], least=opens + 1, most=DAY)
    before = dict(zip(("open", "close"), state.hours))
    state.hours = (opens, closes)
    return {"before": before}


def set_confirm(state, command):
    minutes = fields.whole_or_none(command["minutes"], least=1)
    before, state.confirm_minutes = state.confirm_minutes, minutes
    return {"before": before}


def _unconfirmed_and_due(state):
    if state.confirm_minutes is None:
        return []
    due = range(state.now, state.now + state.confirm_minutes)
    return [b for b in state.bookings.values() if not b.confirmed and b.start in due]


def now(state, command):
    state.now = fields.whole(command["time"], least=state.now)
    state.waiting = {
        number: request
        for number, request in state.waiting.items()
        if not state.has_started(request)
    }
    changes.cancel(state, _unconfirmed_and_due(state))
    return {}
