"""Commands about sprints."""

from tracker import values
from tracker.errors import require
from tracker.model import Sprint, require_active
from tracker.registry import writes


@writes("add_sprint")
def add_sprint(workspace, command):
    capacity = values.whole_number(command["capacity"], 0)
    require(command["sprint"] not in workspace.sprints, "exists")
    workspace.sprints[command["sprint"]] = Sprint(capacity)
    return {}


@writes("plan", takes_item=True)
def plan(workspace, command):
    item = workspace.item(command["item"])
    if command["sprint"] is not None:
        workspace.open_sprint(command["sprint"])
    require_active(item)
    item.sprint = command["sprint"]
    return {}


@writes("close_sprint")
def close_sprint(workspace, command):
    name, into = command["sprint"], command["into"]
    require(name != into, "bad_value")
    sprint = workspace.open_sprint(name)
    if into is not None:
        workspace.open_sprint(into)
    for item in workspace.sprint_items(name):
        if not item.is_done():
            item.sprint = into
    sprint.closed = True
    return {}
