"""What belongs to persons: messages, quotas and names."""

from booker import fields


def messages(state, command):
    listed = [
        {
            "kind": m.kind,
            "booking": m.booking,
            "room": m.room,
            "start": m.start,
            "end": m.end,
        }
        for m in state.messages
        if m.person == command["person"]
    ]
    return {"messages": listed}


def set_quota(state, command):
    minutes = fields.whole_or_none(command["minutes"], least=0)
    person = command["person"]
    before = state.quotas.pop(person, None)
    if minutes is not None:
        state.quotas[person] = minutes
    return {"before": before}


def rename_person(state, command):
    old, new = command["person"], command["name"]
    owned = [*state.bookings.values(), *state.waiting.values(), *state.messages]
    for item in owned:
        if item.person == old:
            item.person = new
    if old in state.quotas:
        state.quotas.setdefault(new, state.quotas.pop(old))
    return {}
