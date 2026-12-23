def test_new_item_shows_every_field(client):
    assert client.ok("create", title="  Paint the door ") == {"item": 1}
    assert client.show(1) == {
        "item": 1, "title": "Paint the door", "state": "open", "priority": 3,
        "labels": [], "assignee": None, "blocked_by": [], "parent": None,
        "archived": False, "estimate": 0, "sprint": None}
    assert client.changes(1) == []


def test_errors_of_single_items(client):
    client.refused("bad_value", "create", title="  ")
    client.refused("unknown_item", "show", item=1)
    client.refused("unknown_command", "fly")
    client.refused("bad_value", "edit", item=9, title=" ")


def test_states(client):
    client.items(1)
    client.refused("wrong_state", "reopen", item=1)
    client.ok("start", item=1)
    client.refused("wrong_state", "start", item=1)
    client.ok("close", item=1)
    client.refused("wrong_state", "close", item=1)
    client.ok("reopen", item=1)
    assert client.show(1)["state"] == "open"


def test_list_is_sorted_and_filtered(client):
    client.items(3)
    client.ok("set_priority", item=3, priority=1)
    client.ok("start", item=2)
    assert client.numbers() == [3, 1, 2]
    assert client.numbers(state="doing") == [2]
    client.refused("bad_value", "list", state="gone")
    client.refused("bad_value", "set_priority", item=1, priority=6)
    client.refused("bad_value", "set_priority", item=1, priority=1.5)


def test_labels_and_journal(client):
    client.items(1)
    client.ok("add_label", item=1, label=" Outside ")
    client.ok("add_label", item=1, label="outside")
    client.ok("add_label", item=1, label="a")
    client.ok("remove_label", item=1, label="missing")
    client.refused("bad_value", "add_label", item=1, label=" ")
    assert client.changes(1) == [
        ("labels", [], ["outside"]), ("labels", ["outside"], ["a", "outside"])]


def test_rename_label_leaves_archived_items(client):
    client.items(3)
    for item in (1, 2, 3):
        client.ok("add_label", item=item, label="old")
    client.ok("add_label", item=2, label="new")
    client.ok("close", item=3)
    client.ok("archive", item=3)
    client.ok("rename_label", label="OLD", name="New")
    assert [client.show(n)["labels"] for n in (1, 2, 3)] == [
        ["new"], ["new"], ["old"]]


def test_search(client):
    client.ok("create", title="Paint the DOOR")
    client.ok("create", title="Sweep")
    client.ok("add_user", user="ann")
    client.ok("assign", item=2, user="ann")
    client.ok("add_label", item=1, label="outside")
    assert client.numbers("search", text="door", label="Outside") == [1]
    assert client.numbers("search", assignee=None) == [1]
    assert client.numbers("search", assignee="ann", state="open") == [2]
    client.refused("unknown_user", "search", assignee="bob")
    client.refused("bad_value", "search", assignee="bob", state="gone")
