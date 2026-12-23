"""Commands that only read."""

import copy

from tracker import values
from tracker.model import summaries
from tracker.registry import reads
from tracker.rules import sprint_hours


@reads("show", takes_item=True)
def show(workspace, command):
    return workspace.item(command["item"]).shown_fields()


@reads("journal", takes_item=True)
def journal(workspace, command):
    return {"entries": copy.deepcopy(workspace.item(command["item"]).journal)}


@reads("list")
def list_items(workspace, command):
    conditions = state_condition(command)
    return matching_items(workspace, conditions)


@reads("search")
def search(workspace, command):
    conditions = state_condition(command)
    if "text" in command:
        text = command["text"].casefold()
        conditions.append(lambda item: text in item.title.casefold())
    if "label" in command:
        label = values.label(command["label"])
        conditions.append(lambda item: label in item.labels)
    if "assignee" in command:
        conditions.append(assignee_condition(workspace, command["assignee"]))
    return matching_items(workspace, conditions)


def state_condition(command):
    if "state" not in command:
        return []
    state = values.one_of(command["state"], values.STATES)
    return [lambda item: item.state == state]


def assignee_condition(workspace, name):
    if name is None:
        return lambda item: item.assignee is None
    workspace.user(name)
    return lambda item: item.assigned_to(name)


def matching_items(workspace, conditions):
    return {"items": summaries(
        item for item in workspace.active_items()
        if all(condition(item) for condition in conditions))}


@reads("load")
def load(workspace, command):
    workspace.user(command["user"])
    unfinished = [item for item in workspace.assigned_items(command["user"])
                  if not item.is_done()]
    return {"hours": sum(item.estimate for item in unfinished),
            "count": len(unfinished)}


@reads("sprint")
def sprint(workspace, command):
    name = command["sprint"]
    workspace.sprint(name)
    return {"items": summaries(workspace.sprint_items(name)),
            "hours": sprint_hours(workspace, name)}


@reads("inbox")
def inbox(workspace, command):
    notices = workspace.user(command["user"]).inbox
    return {"notices": [dict(notice) for notice in notices
                        if not workspace.items[notice["item"]].archived]}
