"""Writes the journals of items and the inboxes of the users watching them."""


def record(before, after, by):
    for number in sorted(before.items):
        item = after.items[number]
        for entry in changes(before.items[number], item, by):
            item.journal.append(entry)
            notify_watchers(after, number, entry)


def changes(old, new, by):
    old_fields, new_fields = old.shown_fields(), new.shown_fields()
    return [{"field": name, "from": old_fields[name], "to": new_fields[name], "by": by}
            for name in sorted(new_fields) if old_fields[name] != new_fields[name]]


def notify_watchers(workspace, number, entry):
    for name, user in workspace.users.items():
        if number in user.watching and name != entry["by"]:
            user.inbox.append({"item": number, "field": entry["field"]})
