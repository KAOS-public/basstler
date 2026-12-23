def test_quota_is_per_week_and_set_answers_before(blue):
    assert blue("set_quota", person="ann", minutes=60) == {"ok": True, "before": None}
    assert blue.book()["ok"]
    assert blue.book(700, 701)["error"] == "over_quota"
    assert blue.book(10080, 10140)["ok"]
    assert blue.error("move", booking=1, room="blue", start=0, end=61) == "over_quota"
    assert blue("set_quota", person="ann", minutes=None)["before"] == 60


def test_rename_merges_persons(blue):
    blue.book()
    blue.book(600, 660, person="bob")
    blue.book(700, 760)
    blue("set_quota", person="ann", minutes=500)
    assert blue("rename_person", person="ann", name="bob") == {"ok": True}
    sent = blue("messages", person="bob")["messages"]
    assert [m["booking"] for m in sent] == [1, 2, 3]
    assert blue.kinds("ann") == []
    assert blue("set_quota", person="bob", minutes=None)["before"] == 500


def test_rename_keeps_the_quota_of_the_new_name(blue):
    blue("set_quota", person="ann", minutes=1)
    blue("set_quota", person="bob", minutes=2)
    blue("rename_person", person="ann", name="bob")
    assert blue("set_quota", person="bob", minutes=2)["before"] == 2
    blue("rename_person", person="bob", name="bob")
    assert blue("set_quota", person="bob", minutes=None)["before"] == 2
