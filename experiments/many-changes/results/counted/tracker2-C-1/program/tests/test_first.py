from first import with_first


def test_only_the_named_list_is_cut():
    handle = with_first(lambda items, command: {"entries": [1, 2, 3], "other": [4, 5]}, "entries")
    assert handle(None, {"first": 2}) == {"entries": [1, 2], "other": [4, 5]}
