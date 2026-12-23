"""Commands about persons: their quotas, names and messages."""
from dataclasses import replace

from roombook import values


def set_quota(state, command):
    minutes = values.whole_or_null(command["minutes"])
    if minutes is None:
        state.quotas.pop(command["person"], None)
    else:
        state.quotas[command["person"]] = minutes


def rename_person(state, command):
    old, new = command["person"], command["name"]
    if old == new:
        return
    for kept in (state.bookings, state.waiting):
        for number, item in kept.items():
            if item.person == old:
                kept[number] = replace(item, person=new)
    for message in state.messages:
        if message["person"] == old:
            message["person"] = new
    quota = state.quotas.pop(old, None)
    if quota is not None:
        state.quotas.setdefault(new, quota)


def messages(state, command):
    return {"messages": [
        {key: value for key, value in message.items() if key != "person"}
        for message in state.messages
        if message["person"] == command["person"]
    ]}
