import pytest


@pytest.fixture
def team(run):
    """Two users; items 1 and 2 are ann's, 3 is bob's, 4 is nobody's."""
    for user in ("ann", "bob"):
        run("add_user", user=user)
    for number, (user, hours) in enumerate(
        [("ann", 2), ("ann", 3), ("bob", 4), (None, 1)], start=1
    ):
        run("create", title="Paint")
        run("assign", item=number, user=user)
        run("set_estimate", item=number, hours=hours)
    return run


def load(run, user="ann"):
    answer = run("load", user=user)
    assert answer.pop("ok")
    return answer


def test_estimate_starts_at_0_and_set_answers_before(run):
    run("create", title="Paint")
    assert run("show", item=1)["estimate"] == 0
    assert run("set_estimate", item=1, hours=5) == {"ok": True, "before": 0}
    assert run("set_estimate", item=1, hours=0) == {"ok": True, "before": 5}
    assert run("show", item=1)["estimate"] == 0


def test_whole_float_is_stored_as_int(run):
    run("create", title="Paint")
    run("set_estimate", item=1, hours=5.0)
    assert type(run("show", item=1)["estimate"]) is int


@pytest.mark.parametrize("hours", [-1, 1.5, float("inf"), float("nan")])
@pytest.mark.parametrize("item", [1, 9])
def test_bad_hours(run, hours, item):
    run("create", title="Paint")
    answer = run("set_estimate", item=item, hours=hours)
    assert answer == {"ok": False, "error": "bad_value"}
    assert run("show", item=1)["estimate"] == 0


def test_set_estimate_refusals(run):
    assert run("set_estimate", item=1, hours=1)["error"] == "unknown_item"
    run("create", title="Paint")
    run("close", item=1)
    run("archive", item=1)
    assert run("set_estimate", item=1, hours=1)["error"] == "archived"


def test_estimate_is_journalled(run):
    run("create", title="Paint")
    run("set_estimate", item=1, hours=5)
    assert run("journal", item=1)["entries"] == [
        {"field": "estimate", "from": 0, "to": 5, "by": None}
    ]


def test_load(team):
    assert load(team) == {"hours": 5, "count": 2, "share": 50}
    assert load(team, " bob ") == {"hours": 4, "count": 1, "share": 40}


def test_share_is_rounded_down(team):
    team("set_estimate", item=4, hours=0)
    assert load(team)["share"] == 55


def test_done_hours_count_nowhere_until_reopened(team):
    team("close", item=1)
    assert load(team) == {"hours": 3, "count": 1, "share": 37}
    assert team("set_estimate", item=1, hours=100) == {"ok": True, "before": 2}
    assert load(team) == {"hours": 3, "count": 1, "share": 37}
    team("archive", item=1)
    assert load(team) == {"hours": 3, "count": 1, "share": 37}
    team("unarchive", item=1)
    team("reopen", item=1)
    assert load(team)["hours"] == 103


def test_share_is_100_without_any_hours(run):
    run("add_user", user="ann")
    assert load(run) == {"hours": 0, "count": 0, "share": 100}


def test_load_of_unknown_user(run):
    assert run("load", user="ann") == {"ok": False, "error": "unknown_user"}
