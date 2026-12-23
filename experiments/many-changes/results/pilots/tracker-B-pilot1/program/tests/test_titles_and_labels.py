import pytest

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def shown(run, name):
    return run("show", item=1)[name]


def journal(run):
    return run("journal", item=1)["entries"]


@pytest.mark.parametrize("state_change", [None, "start", "close"])
def test_edit_changes_only_the_title_in_any_state(run, state_change):
    run("create", title="a")
    if state_change:
        run(state_change, item=1)
    before = run("show", item=1)
    assert run("edit", item=1, title="  Paint both doors ") == OK
    assert run("show", item=1) == {**before, "title": "Paint both doors"}


def test_edit_is_journaled_once_and_only_on_change(run):
    run("create", title="a")
    run("edit", item=1, title=" a ")
    run("edit", item=1, title="b")
    assert journal(run) == [
        {"field": "title", "from": "a", "to": "b", "by": None}]


@pytest.mark.parametrize("title", ["", " \t\n"])
def test_edit_refuses_an_empty_title(run, title):
    run("create", title="a")
    assert run("edit", item=1, title=title) == refused("bad_value")
    assert shown(run, "title") == "a"
    assert journal(run) == []


def test_labels_are_kept_clean_and_in_order(run):
    run("create", title="a")
    for label in [" Outside\t", "door", "PAINT"]:
        assert run("add_label", item=1, label=label) == OK
    assert shown(run, "labels") == ["door", "outside", "paint"]
    assert run("remove_label", item=1, label=" OutSide ") == OK
    assert shown(run, "labels") == ["door", "paint"]


def test_labels_are_journaled_as_whole_lists(run):
    run("create", title="a")
    run("add_label", item=1, label="b")
    run("add_label", item=1, label="a")
    run("remove_label", item=1, label="b")
    assert journal(run) == [
        {"field": "labels", "from": [], "to": ["b"], "by": None},
        {"field": "labels", "from": ["b"], "to": ["a", "b"], "by": None},
        {"field": "labels", "from": ["a", "b"], "to": ["a"], "by": None},
    ]


@pytest.mark.parametrize("do, label", [
    ("add_label", "X"), ("remove_label", "y"),
])
def test_label_command_without_effect_is_accepted(run, do, label):
    run("create", title="a")
    run("add_label", item=1, label="x")
    before = journal(run)
    assert run(do, item=1, label=label) == OK
    assert shown(run, "labels") == ["x"]
    assert journal(run) == before


@pytest.mark.parametrize("do", ["add_label", "remove_label"])
def test_empty_label_is_refused(run, do):
    run("create", title="a")
    assert run(do, item=1, label=" \t ") == refused("bad_value")
    assert shown(run, "labels") == []
    assert journal(run) == []


@pytest.mark.parametrize("do, field", [
    ("edit", "title"), ("add_label", "label"), ("remove_label", "label"),
])
def test_bad_value_comes_before_unknown_item(run, do, field):
    assert run(do, item=1, **{field: " "}) == refused("bad_value")
    assert run(do, item=1, **{field: "a"}) == refused("unknown_item")


def test_lists_do_not_show_labels(run):
    run("create", title="a")
    run("add_label", item=1, label="x")
    assert "labels" not in run("list")["items"][0]
