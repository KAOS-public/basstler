from items import Items
from main import answer, roles_needed


def test_a_command_added_later_is_protected_unless_it_only_reads():
    assert roles_needed("some_new_command") == ("member",)
    assert roles_needed("list") is None


def test_trying_a_command_for_an_unknown_giver_changes_nothing():
    items = Items()
    answer(items, {"do": "create", "title": "a"})
    assert answer(items, {"do": "close", "item": 1, "by": "bob"}) == {"ok": False, "error": "unknown_user"}
    assert answer(items, {"do": "show", "item": 1})["state"] == "open"
