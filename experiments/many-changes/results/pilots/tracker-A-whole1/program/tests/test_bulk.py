def test_bulk_is_all_or_nothing(client):
    client.items(2)
    client.ok("close", item=2)
    answer = client.send("bulk", items=[1, 2], change={"do": "close"})
    assert answer == {"ok": False, "error": "wrong_state", "item": 2}
    assert client.show(1)["state"] == "open"
    assert client.changes(1) == []


def test_bulk_journals_only_the_net_change(client):
    client.items(1)
    client.ok("bulk", items=[1, 1], change={"do": "add_label", "label": "a"})
    assert client.changes(1) == [("labels", [], ["a"])]


def test_bulk_needs_a_writing_command_for_items(client):
    for do in ("show", "journal", "create", "bulk", "fly"):
        client.refused("bad_value", "bulk", items=[], change={"do": do})
