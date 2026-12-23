def test_rename_keeps_everything(ann):
    ann.ok("schedule", from_="ann", to="bob", amount=1, day=2)
    ann.ok("hold", account="ann", amount=5)
    ann.ok("rename", account="ann", name="anna")
    assert ann.ok("payments")["payments"][0]["from"] == "anna"
    assert ann.ok("available", account="anna") == {"available": 995}
    assert ann.error("rename", account="anna", name="anna") == "exists"
    assert ann.error("rename", account="bank", name="x") == "reserved"
    ann.ok("open", account="ann")
    assert ann.moves("ann") == []


def test_owner_protects_taking_and_changing(ann):
    ann.ok("set_owner", account="ann", owner="Ann Lee")
    refused = [
        ("withdraw", {"account": "ann", "amount": 1}),
        ("transfer", {"from_": "ann", "to": "bob", "amount": 1}),
        ("split", {"from_": "ann", "to": [{"account": "bob", "weight": 1}],
                   "amount": 1}),
        ("schedule", {"from_": "ann", "to": "bob", "amount": 1, "day": 2}),
        ("hold", {"account": "ann", "amount": 1}),
        ("freeze", {"account": "ann"}),
        ("unfreeze", {"account": "ann"}),
        ("set_limit", {"account": "ann", "limit": 1}),
        ("set_minimum", {"account": "ann", "amount": 1}),
        ("set_daily_limit", {"account": "ann", "amount": 1}),
        ("set_owner", {"account": "ann", "owner": None}),
        ("rename", {"account": "ann", "name": "x"}),
        ("close", {"account": "ann"}),
    ]
    for do, fields in refused:
        assert ann.error(do, **fields) == "not_allowed", do
        assert ann.error(do, by="Bob", **fields) == "not_allowed", do
    ann.ok("deposit", account="ann", amount=1)
    ann.ok("transfer", from_="bank", to="ann", amount=1)
    ann.ok("hold", account="ann", amount=1, by="Ann Lee")
    ann.ok("schedule", from_="ann", to="bob", amount=1, day=2, by="Ann Lee")
    for do, fields in [("release", {"hold": 1}), ("capture", {"hold": 1}),
                       ("cancel_payment", {"payment": 1})]:
        assert ann.error(do, **fields) == "not_allowed", do
    assert ann.ok("next_day")["failed"] == []
    assert ann.balance("bob") == 1


def test_minimum(ann):
    ann.ok("set_limit", account="ann", limit=500)
    ann.ok("set_minimum", account="ann", amount=200)
    assert ann.ok("available", account="ann") == {"available": 800}
    assert ann.error("withdraw", account="ann", amount=801) == "insufficient"
    ann.ok("set_limit", account="ann", limit=0)
    assert ann.error("set_minimum", account="ann",
                     amount=1001) == "insufficient"
    ann.ok("withdraw", account="ann", amount=800)
    assert ann.error("close", account="ann") == "not_empty"
    assert ann.error("set_minimum", account="bank", amount=0) == "reserved"


def test_overdrawn_account_may_have_no_minimum(ann):
    ann.ok("set_limit", account="bob", limit=10)
    ann.ok("withdraw", account="bob", amount=10)
    ann.ok("set_minimum", account="bob", amount=0)
