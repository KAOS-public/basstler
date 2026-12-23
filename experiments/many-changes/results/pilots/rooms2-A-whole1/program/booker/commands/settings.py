"""Settings, the clock and persons. Every `set_` command answers `before`."""

from booker import changes, fields
from booker.times import DAY


def set_hours(state, command):
    opens = fields.whole(command["open"], 0)
    closes = fields.whole(command["close"], opens + 1)
    fields.require(closes <= DAY)
    before = {"open": state.open, "close": state.close}
    state.open, state.close = opens, closes
    return {"before": before}


def set_gap(state, command):
    minutes = fields.whole(command["minutes"], 0)
    room = state.room(command["room"])
    before, room.gap = room.gap, minutes
    return {"before": before}


def set_quota(state, command):
    minutes = fields.whole_or_none(command["minutes"], 0)
    person = command["person"]
    before = state.quotas.pop(person, None)
    if minutes is not None:
        state.quotas[person] = minutes
    return {"before": before}


def set_confirm(state, command):
    minutes = fields.whole_or_none(command["minutes"], 1)
    before, state.confirm_minutes = state.confirm_minutes, minutes
    return {"before": before}


def now(state, command):
    state.now = fields.whole(command["time"], state.now)
    expired = [n for n, w in state.waiting.items() if w.start < state.now]
    for number in expired:
        del state.waiting[number]
    _cancel_unconfirmed(state)
    return {}


def _cancel_unconfirmed(state):
    if state.confirm_minutes is None:
        return
    deadline = state.now + state.confirm_minutes
    late = [
        b
        for b in changes.not_started(state, state.bookings.values())
        if not b.confirmed and b.start < deadline
    ]
    changes.end(state, late)


def rename_person(state, command):
    old, new = command["person"], command["name"]
    records = [*state.bookings.values(), *state.waiting.values()]
    for record in records:
        if record.person == old:
            record.person = new
    for message in state.messages:
        if message["person"] == old:
            message["person"] = new
    quota = state.quotas.pop(old, None)
    if quota is not None:
        state.quotas.setdefault(new, quota)
    return {}


COMMANDS = {
    "set_hours": (set_hours, None),
    "set_gap": (set_gap, None),
    "set_quota": (set_quota, None),
    "set_confirm": (set_confirm, None),
    "now": (now, None),
    "rename_person": (rename_person, None),
}
