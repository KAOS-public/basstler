"""Undo and batches."""

DEPOSIT = {"do": "deposit", "account": "ann", "amount": 5}


def test_undo_restores_numbers_and_lists(two):
    two("hold", account="ann", amount=1)
    assert two("undo") == {"ok": True}
    assert two("hold", account="ann", amount=1)["hold"] == 1
    two("undo")
    two("undo")
    assert two("audit")["commands"] == ["open", "deposit"]


def test_undo_to_the_start(two):
    while two("undo")["ok"]:
        pass
    assert two.refused("undo", by="") == "nothing_to_undo"
    assert two.refused("balance", account="ann") == "unknown_account"


def test_batch(two):
    answer = two("batch", commands=[DEPOSIT, DEPOSIT])
    assert [r["balance"] for r in answer["results"]] == [1005, 1010]
    assert two("audit")["commands"][-1] == "batch"
    two("undo")
    assert two.balance("ann") == 1000


def test_refused_batch_changes_nothing(two):
    before = two("history", account="ann")
    bad = {"do": "withdraw", "account": "ann", "amount": 9999}
    assert two("batch", commands=[DEPOSIT, bad]) == {
        "ok": False, "error": "insufficient", "at": 1}
    assert two("history", account="ann") == before
    assert two("audit")["commands"] == ["open", "deposit", "open"]


def test_batch_in_batch(two):
    assert two("batch", commands=[DEPOSIT, {"do": "undo"}], by="") == {
        "ok": False, "error": "bad_command"}
