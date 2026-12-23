def archived_item(client):
    client.items(2)
    client.ok("close", item=1)
    client.ok("archive", item=1)


def test_archived_item_is_hidden_but_readable(client):
    archived_item(client)
    assert client.numbers() == [2]
    assert client.numbers("search") == [2]
    assert client.show(1)["archived"] is True
    assert client.changes(1)[-1] == ("archived", False, True)


def test_commands_naming_archived_items_are_refused(client):
    archived_item(client)
    client.refused("archived", "reopen", item=1)
    client.refused("archived", "archive", item=1)
    client.refused("archived", "block", item=2, blocker=1)
    client.refused("archived", "set_parent", item=2, parent=1)
    client.refused("archived", "create", title="x", parent=1)
    client.refused("wrong_state", "unarchive", item=2)
    client.ok("unarchive", item=1)


def test_reopening_must_not_change_an_archived_item(client):
    client.items(3)
    client.ok("set_parent", item=2, parent=1)
    client.ok("set_parent", item=3, parent=2)
    for item in (3, 2, 1):
        client.ok("close", item=item)
    client.ok("archive", item=1)
    client.refused("archived", "reopen", item=3)
    assert client.show(2)["state"] == "done"


def test_archived_blocker_counts_as_done(client):
    client.items(2)
    client.ok("block", item=2, blocker=1)
    client.ok("close", item=1)
    client.ok("archive", item=1)
    client.ok("close", item=2)
