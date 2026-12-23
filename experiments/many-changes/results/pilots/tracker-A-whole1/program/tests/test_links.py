def test_blocked_items_cannot_advance(client):
    client.items(2)
    client.ok("block", item=1, blocker=2)
    client.ok("block", item=1, blocker=2)
    client.refused("blocked", "start", item=1)
    client.refused("blocked", "close", item=1)
    client.refused("cycle", "block", item=2, blocker=1)
    client.refused("cycle", "block", item=2, blocker=2)
    client.ok("close", item=2)
    client.ok("close", item=1)


def test_done_item_gets_no_new_blocker(client):
    client.items(2)
    client.ok("close", item=1)
    client.refused("wrong_state", "block", item=1, blocker=2)
    client.ok("unblock", item=1, blocker=2)


def test_open_parts_and_reopening_upwards(client):
    client.items(2)
    client.ok("set_parent", item=2, parent=1)
    client.ok("create", title="Third", parent=2)
    client.refused("cycle", "set_parent", item=1, parent=3)
    client.refused("open_parts", "close", item=1)
    for item in (3, 2, 1):
        client.ok("close", item=item)
    client.ok("reopen", item=3)
    assert [client.show(n)["state"] for n in (1, 2)] == ["open", "open"]
    assert client.changes(1)[-1] == ("state", "done", "open")


def test_blocked_comes_before_open_parts(client):
    client.items(3)
    client.ok("set_parent", item=2, parent=1)
    client.ok("block", item=1, blocker=3)
    client.refused("blocked", "close", item=1)


def test_merge(client):
    client.items(4)
    client.ok("add_label", item=1, label="a")
    client.ok("add_label", item=2, label="b")
    client.ok("set_parent", item=3, parent=1)
    client.ok("block", item=4, blocker=1)
    client.ok("merge", item=1, into=2)
    assert client.show(1)["state"] == "done"
    assert client.show(2)["labels"] == ["a", "b"]
    assert client.show(3)["parent"] == 2
    assert client.show(4)["blocked_by"] == [2]


def test_merge_refusals(client):
    client.items(3)
    client.refused("bad_value", "merge", item=9, into=9)
    client.ok("block", item=2, blocker=1)
    client.refused("cycle", "merge", item=1, into=2)
    client.ok("set_parent", item=3, parent=1)
    client.refused("cycle", "merge", item=1, into=3)
    client.ok("close", item=3)
    client.refused("wrong_state", "merge", item=1, into=3)


def test_merge_would_change_archived_waiter(client):
    client.items(3)
    client.ok("close", item=3)
    client.ok("reopen", item=3)
    client.ok("block", item=3, blocker=1)
    client.ok("close", item=1)
    client.ok("close", item=3)
    client.ok("reopen", item=1)
    client.ok("archive", item=3)
    client.refused("archived", "merge", item=1, into=2)
