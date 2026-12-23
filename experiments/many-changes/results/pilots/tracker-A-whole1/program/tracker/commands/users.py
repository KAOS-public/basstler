"""Commands about users, what they may do and what they work on."""

from tracker import values
from tracker.errors import require
from tracker.model import User, require_active
from tracker.registry import writes


@writes("add_user")
def add_user(workspace, command):
    require(command["user"] not in workspace.users, "exists")
    workspace.users[command["user"]] = User()
    return {}


@writes("remove_user")
def remove_user(workspace, command):
    name = command["user"]
    workspace.user(name)
    for item in workspace.items.values():
        if item.assigned_to(name):
            if item.archived:
                item.assignee_removed = True
            else:
                item.assign(None)
    del workspace.users[name]
    return {}


@writes("assign", takes_item=True)
def assign(workspace, command):
    item = workspace.item(command["item"])
    if command["user"] is not None:
        workspace.user(command["user"])
    require_active(item)
    item.assign(command["user"])
    return {}


@writes("set_role")
def set_role(workspace, command):
    role = values.one_of(command["role"], values.ROLES)
    workspace.user(command["user"]).role = role
    return {}


@writes("protect")
def protect(workspace, command):
    workspace.protected = command["on"]
    return {}


@writes("set_limit")
def set_limit(workspace, command):
    limit = command["limit"]
    if limit is not None:
        limit = values.whole_number(limit, 0)
    workspace.user(command["user"]).limit = limit
    return {}


def item_and_watcher(workspace, command):
    item = workspace.item(command["item"])
    user = workspace.user(command["user"])
    require_active(item)
    return item, user


@writes("watch", takes_item=True)
def watch(workspace, command):
    item, user = item_and_watcher(workspace, command)
    user.watching.add(item.item)
    return {}


@writes("unwatch", takes_item=True)
def unwatch(workspace, command):
    item, user = item_and_watcher(workspace, command)
    user.watching.discard(item.item)
    return {}
