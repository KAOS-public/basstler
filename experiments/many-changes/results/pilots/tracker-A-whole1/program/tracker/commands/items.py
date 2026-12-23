"""Commands that create and change single items."""

from tracker import values
from tracker.errors import require
from tracker.model import Item, require_active
from tracker.registry import writes


@writes("create", open_to_guests=True)
def create(workspace, command):
    title = values.title(command["title"])
    parent = command.get("parent")
    if parent is not None:
        parent_item = workspace.item(parent)
        require_active(parent_item)
        parent = parent_item.item
    number = len(workspace.items) + 1
    workspace.items[number] = Item(number, title, parent=parent)
    return {"item": number}


def active_item(workspace, command):
    item = workspace.item(command["item"])
    require_active(item)
    return item


def change_state(workspace, command, sources, target):
    item = active_item(workspace, command)
    require(item.state in sources, "wrong_state")
    item.state = target
    return {}


@writes("start", takes_item=True)
def start(workspace, command):
    return change_state(workspace, command, ("open",), "doing")


@writes("close", takes_item=True)
def close(workspace, command):
    return change_state(workspace, command, ("open", "doing"), "done")


@writes("reopen", takes_item=True)
def reopen(workspace, command):
    return change_state(workspace, command, ("done",), "open")


@writes("set_priority", takes_item=True)
def set_priority(workspace, command):
    priority = values.whole_number(command["priority"], 1, 5)
    active_item(workspace, command).priority = priority
    return {}


@writes("set_estimate", takes_item=True)
def set_estimate(workspace, command):
    hours = values.whole_number(command["hours"], 0)
    active_item(workspace, command).estimate = hours
    return {}


@writes("edit", takes_item=True)
def edit(workspace, command):
    title = values.title(command["title"])
    active_item(workspace, command).title = title
    return {}


@writes("add_label", takes_item=True)
def add_label(workspace, command):
    label = values.label(command["label"])
    item = active_item(workspace, command)
    item.labels = sorted({*item.labels, label})
    return {}


@writes("remove_label", takes_item=True)
def remove_label(workspace, command):
    label = values.label(command["label"])
    item = active_item(workspace, command)
    item.labels = [kept for kept in item.labels if kept != label]
    return {}


@writes("rename_label")
def rename_label(workspace, command):
    label = values.label(command["label"])
    name = values.label(command["name"])
    for item in workspace.active_items():
        if label in item.labels:
            item.labels = sorted({*item.labels} - {label} | {name})
    return {}


@writes("archive", takes_item=True)
def archive(workspace, command):
    item = active_item(workspace, command)
    require(item.is_done(), "wrong_state")
    item.archived = True
    return {}


@writes("unarchive", takes_item=True)
def unarchive(workspace, command):
    item = workspace.item(command["item"])
    require(item.archived, "wrong_state")
    item.archived = False
    return {}
