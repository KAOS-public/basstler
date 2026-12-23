def test_hold_release_capture(ann):
    ann.ok("set_fee", kind="withdraw", amount=5)
    assert ann.ok("hold", account="ann", amount=600) == {"hold": 1}
    assert ann.ok("available", account="ann") == {"available": 400}
    assert ann.balance("ann") == 1000
    assert ann.error("withdraw", account="ann", amount=396) == "insufficient"
    assert ann.error("hold", account="ann", amount=401) == "insufficient"
    assert ann.ok("hold", account="ann", amount=400) == {"hold": 2}
    ann.ok("capture", hold=1)
    assert ann.moves("ann")[-1] == (2, "capture", -600)
    ann.ok("release", hold=2)
    assert ann.ok("available", account="ann") == {"available": 400}
    for number in [1, 2, 3, True]:
        assert ann.error("release", hold=number) == "unknown_hold"


def test_holds_block_limit_and_closing(ann):
    ann.ok("set_limit", account="bob", limit=100)
    ann.ok("hold", account="bob", amount=50)
    assert ann.error("set_limit", account="bob", limit=49) == "insufficient"
    assert ann.error("close", account="bob") == "not_empty"


def test_refused_capture_keeps_the_hold(ann):
    ann.ok("hold", account="ann", amount=600)
    ann.ok("freeze", account="ann")
    assert ann.error("capture", hold=1) == "frozen"
    assert ann.ok("available", account="ann") == {"available": 400}
