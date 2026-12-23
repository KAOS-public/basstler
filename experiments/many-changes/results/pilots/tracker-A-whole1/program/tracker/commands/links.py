"""Commands about how items relate: blocking, parts and merging."""

from tracker.errors import require
from tracker.model import reaches, require_active
from tracker.registry import writes


def item_and_blocker(workspace, command):
    item = workspace.item(command["item"])
    blocker = workspace.item(command["blocker"])
    require_active(item, blocker)
    return item, blocker


@writes("block", takes_item=True)
def block(workspace, command):
    item, blocker = item_and_blocker(workspace, command)
    if blocker.item in item.blocked_by:
        return {}
    require(not item.is_done(), "wrong_state")
    require(item is not blocker
            and not reaches(blocker.item, item.item, workspace.blockers_of), "cycle")
    item.blocked_by = sorted([*item.blocked_by, blocker.item])
    return {}


@writes("unblock", takes_item=True)
def unblock(workspace, command):
    item, blocker = item_and_blocker(workspace, command)
    item.blocked_by = [n for n in item.blocked_by if n != blocker.item]
    return {}


@writes("set_parent", takes_item=True)
def set_parent(workspace, command):
    item = workspace.item(command["item"])
    if command["parent"] is None:
        require_active(item)
        item.parent = None
        return {}
    parent = workspace.item(command["parent"])
    require_active(item, parent)
    require(item is not parent
            and not reaches(parent.item, item.item, workspace.parents_of), "cycle")
    item.parent = parent.item
    return {}


@writes("merge", takes_item=True)
def merge(workspace, command):
    require(command["item"] != command["into"], "bad_value")
    source = workspace.item(command["item"])
    target = workspace.item(command["into"])
    parts = workspace.parts_of(source.item)
    waiting = workspace.waiting_for(source.item)
    require_active(source, target, *parts, *waiting)
    require(not source.is_done() and not target.is_done(), "wrong_state")

    target.labels = sorted({*target.labels, *source.labels})
    for part in parts:
        part.parent = target.item
    for item in waiting:
        item.blocked_by = sorted({*item.blocked_by} - {source.item} | {target.item})
    source.blocked_by = []
    source.state = "done"
    require_no_cycles(workspace)
    return {}


def require_no_cycles(workspace):
    for neighbours in (workspace.blockers_of, workspace.parents_of):
        require(not any(reaches(n, n, neighbours) for n in workspace.items), "cycle")
