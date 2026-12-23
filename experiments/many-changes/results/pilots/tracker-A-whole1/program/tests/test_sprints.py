def with_sprint(client):
    client.items(2)
    client.ok("add_sprint", sprint="may", capacity=10)
    for item in (1, 2):
        client.ok("set_estimate", item=item, hours=6)
    client.ok("plan", item=1, sprint="may")


def test_capacity(client):
    with_sprint(client)
    client.refused("exists", "add_sprint", sprint="may", capacity=1)
    client.refused("unknown_sprint", "plan", item=1, sprint="june")
    client.refused("sprint_full", "plan", item=2, sprint="may")
    client.refused("sprint_full", "set_estimate", item=1, hours=11)
    assert client.ok("sprint", sprint="may")["hours"] == 6


def test_unarchiving_respects_capacity(client):
    with_sprint(client)
    client.ok("close", item=1)
    client.ok("archive", item=1)
    client.ok("plan", item=2, sprint="may")
    client.refused("sprint_full", "unarchive", item=1)


def test_closing_a_sprint(client):
    with_sprint(client)
    client.ok("add_sprint", sprint="june", capacity=5)
    client.refused("bad_value", "close_sprint", sprint="x", into="x")
    client.refused("sprint_full", "close_sprint", sprint="may", into="june")
    client.ok("close_sprint", sprint="may", into=None)
    assert client.show(1)["sprint"] is None
    assert client.ok("sprint", sprint="may") == {"items": [], "hours": 0}
    client.refused("unknown_sprint", "plan", item=1, sprint="may")
    client.refused("unknown_sprint", "close_sprint", sprint="june", into="may")
    client.refused("exists", "add_sprint", sprint="may", capacity=1)
