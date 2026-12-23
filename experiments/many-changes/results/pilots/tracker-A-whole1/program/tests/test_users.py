def with_ann(client, items=2):
    client.items(items)
    client.ok("add_user", user="ann")


def test_users_and_load(client):
    with_ann(client)
    client.refused("exists", "add_user", user="ann")
    client.refused("unknown_item", "assign", item=9, user="bob")
    client.refused("unknown_user", "assign", item=1, user="bob")
    client.ok("assign", item=1, user="ann")
    client.ok("set_estimate", item=1, hours=5)
    client.refused("bad_value", "set_estimate", item=1, hours=-1)
    assert client.ok("load", user="ann") == {"hours": 5, "count": 1}


def test_work_limit(client):
    with_ann(client)
    client.ok("assign", item=1, user="ann")
    client.ok("start", item=1)
    client.ok("start", item=2)
    client.ok("set_limit", user="ann", limit=0)
    client.refused("too_much_work", "assign", item=2, user="ann")
    client.ok("assign", item=1, user="ann")
    client.ok("set_limit", user="ann", limit=None)
    client.ok("assign", item=2, user="ann")


def test_protection(client):
    with_ann(client)
    client.ok("add_user", user="gus")
    client.ok("set_role", user="gus", role="guest")
    client.ok("protect", on=True)
    client.refused("not_allowed", "close", item=1)
    client.refused("not_allowed", "close", item=9, by="gus")
    client.refused("not_allowed", "create", title="x")
    client.ok("create", title="x", by="gus")
    client.ok("close", item=1, by="ann")
    client.ok("show", item=1)
    assert client.ok("journal", item=1)["entries"] == [
        {"field": "state", "from": "open", "to": "done", "by": "ann"}]


def test_watching_and_inbox(client):
    with_ann(client)
    for item in (2, 1):
        client.ok("watch", item=item, user="ann")
    client.ok("start", item=1, by="ann")
    client.ok("bulk", items=[2, 1], change={"do": "set_priority", "priority": 1})
    assert client.ok("inbox", user="ann")["notices"] == [
        {"item": 1, "field": "priority"}, {"item": 2, "field": "priority"}]
    client.ok("close", item=1)
    client.ok("archive", item=1)
    assert client.ok("inbox", user="ann")["notices"] == [
        {"item": 2, "field": "priority"}]


def test_removed_user_leaves_nothing_to_a_new_one(client):
    with_ann(client)
    for item in (1, 2):
        client.ok("assign", item=item, user="ann")
        client.ok("watch", item=item, user="ann")
    client.ok("close", item=1)
    client.ok("archive", item=1)
    client.ok("set_role", user="ann", role="guest")
    client.ok("remove_user", user="ann")
    assert client.show(1)["assignee"] == "ann"
    assert client.show(2)["assignee"] is None
    client.ok("add_user", user="ann")
    client.ok("unarchive", item=1)
    client.ok("reopen", item=1)
    assert client.numbers("search", assignee="ann") == []
    assert client.ok("load", user="ann") == {"hours": 0, "count": 0}
    assert client.ok("inbox", user="ann") == {"notices": []}
    client.ok("assign", item=1, user="ann")
    assert client.numbers("search", assignee="ann") == [1]
