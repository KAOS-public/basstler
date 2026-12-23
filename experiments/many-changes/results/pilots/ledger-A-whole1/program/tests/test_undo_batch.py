def test_undo_restores_numbers_and_goes_to_the_start(ann):
    ann.ok("hold", account="ann", amount=1)
    ann.ok("undo")
    assert ann.ok("hold", account="ann", amount=1) == {"hold": 1}
    ann.ok("balance", account="ann")
    for _ in range(4):
        assert ann("undo") == {"ok": True}
    assert ann.ok("audit") == {"commands": []}
    assert ann.error("balance", account="ann") == "unknown_account"
    assert ann.error("undo") == "nothing_to_undo"


def test_batch(ann):
    answer = ann.ok("batch", commands=[
        {"do": "deposit", "account": "bob", "amount": 5},
        {"do": "balance", "account": "bob"}])
    assert answer["results"] == [{"ok": True, "balance": 5}] * 2
    assert ann.ok("audit")["commands"][-1] == "batch"
    ann.ok("undo")
    assert ann.balance("bob") == 0


def test_refused_batch_changes_nothing(ann):
    before = ann.ok("audit")
    answer = ann("batch", commands=[
        {"do": "hold", "account": "ann", "amount": 5},
        {"do": "deposit", "account": "bob", "amount": 5},
        {"do": "withdraw", "account": "bob", "amount": 6}])
    assert answer == {"ok": False, "error": "insufficient", "at": 2}
    assert ann.ok("audit") == before
    assert ann.balance("bob") == 0
    assert ann.moves("bob") == []
    assert ann.ok("hold", account="ann", amount=1) == {"hold": 1}


def test_batch_must_not_nest_or_undo(ann):
    for inner in ["batch", "undo"]:
        answer = ann("batch", commands=[{"do": "nope"}, {"do": inner}])
        assert answer == {"ok": False, "error": "bad_command"}
