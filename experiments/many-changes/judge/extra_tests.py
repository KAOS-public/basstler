# Written from requirements.md only, before any final program was read.
def ok(**k): return {"ok": True, **k}
def no(code, **k): return {"ok": False, "error": code, **k}
def c(do, **k): return {"do": do, **k}
T = {"ledger2": {}, "rooms2": {}, "tracker2": {}}
def test(p):
    def add(f): T[p][f.__name__] = f(); return f
    return add

# %% ledger2
def op(a): return (c("open", account=a), ok())
def dep(a, n, bal): return (c("deposit", account=a, amount=n), ok(balance=bal))
def bal(a, n): return (c("balance", account=a), ok(balance=n))

@test("ledger2")
def left_counts_limit_hold_minimum():
    return [op("a"), op("b"), dep("a", 100, 100), (c("set_limit", account="a", limit=50), ok(before=0)),
            (c("hold", account="a", amount=20), ok(hold=1)), (c("withdraw", account="a", amount=10), ok(balance=90, left=120)),
            (c("set_minimum", account="a", amount=30), ok(before=0)), (c("transfer", **{"from": "a", "to": "b"}, amount=10), ok(left=30))]
@test("ledger2")
def bank_left_is_null_and_no_fee():
    return [op("a"), (c("transfer", **{"from": "bank", "to": "a"}, amount=10), ok(left=None)),
            (c("set_fee", kind="transfer", rate=5000), ok(before=0)), (c("withdraw", account="bank", amount=5), ok(balance=-15, left=None)), bal("bank", -15)]
@test("ledger2")
def fee_rounds_up_and_needs_money():
    return [op("a"), dep("a", 100, 100), (c("set_fee", kind="withdraw", rate=50), ok(before=0)),
            (c("withdraw", account="a", amount=100), no("insufficient")), (c("withdraw", account="a", amount=1), ok(balance=98, left=98)), bal("bank", 1)]
@test("ledger2")
def undo_rename_restores_and_numbers():
    return [op("a"), dep("a", 5, 5), (c("rename", account="a", name="z"), ok()), bal("a", None) if False else (c("balance", account="a"), no("unknown_account")),
            (c("undo"), ok()), bal("a", 5), (c("balance", account="z"), no("unknown_account")),
            (c("hold", account="a", amount=1), ok(hold=1)), (c("undo"), ok()), (c("hold", account="a", amount=2), ok(hold=1)),
            (c("undo"), ok()), (c("undo"), ok()), (c("history", account="a"), ok(entries=[])), (c("audit"), ok(commands=["open"]))]
@test("ledger2")
def undo_batch_and_next_day():
    return [op("a"), op("b"), dep("a", 10, 10), (c("schedule", **{"from": "a", "to": "b"}, amount=4, day=2), ok(payment=1)),
            (c("next_day"), ok(day=2, failed=[])), bal("b", 4), (c("undo"), ok()), bal("b", 0),
            (c("payments"), ok(payments=[{"payment": 1, "from": "a", "to": "b", "amount": 4, "day": 2}])),
            (c("next_day"), ok(day=2, failed=[])), bal("b", 4)]
@test("ledger2")
def batch_refused_changes_nothing():
    return [op("a"), (c("batch", commands=[c("deposit", account="a", amount=5), c("withdraw", account="a", amount=9)]), no("insufficient", at=1)), bal("a", 0),
            (c("history", account="a"), ok(entries=[])), (c("batch", commands=[c("undo")]), no("bad_command")), (c("audit"), ok(commands=["open"]))]
@test("ledger2")
def daily_limit_counts_capture_split_not_fee():
    return [op("a"), op("b"), dep("a", 100, 100), (c("set_fee", kind="transfer", rate=1000), ok(before=0)),
            (c("set_daily_limit", account="a", amount=20), ok(before=None)), (c("hold", account="a", amount=15), ok(hold=1)), (c("capture", hold=1), ok(left=85)),
            (c("split", **{"from": "a"}, to=[{"account": "b", "weight": 1}], amount=6), no("over_daily_limit")),
            (c("split", **{"from": "a"}, to=[{"account": "b", "weight": 1}], amount=5), ok(shares=[5], left=79)), (c("next_day"), ok(day=2, failed=[])),
            (c("withdraw", account="a", amount=20), ok(balance=59, left=59))]
@test("ledger2")
def close_drops_payment_and_hides():
    return [op("a"), op("b"), (c("schedule", **{"from": "a", "to": "b"}, amount=1, day=2), ok(payment=1)), (c("close", account="b"), ok()),
            (c("payments"), ok(payments=[])), (c("accounts"), ok(accounts=[{"account": "bank", "balance": 0}, {"account": "a", "balance": 0}])),
            (c("next_day"), ok(day=2, failed=[])), (c("cancel_payment", payment=1), no("unknown_payment")), (c("deposit", account="b", amount=1), no("closed")), bal("b", 0),
            (c("open", account="b"), no("exists"))]
@test("ledger2")
def owner_guards_and_order():
    return [op("a"), op("b"), dep("a", 50, 50), (c("set_owner", account="a", owner="  Ann "), ok(before=None)),
            (c("withdraw", account="a", amount=1), no("not_allowed")), (c("hold", account="a", amount=1), no("not_allowed")),
            (c("rename", account="a", name="c"), no("not_allowed")), (c("set_limit", account="a", limit=1), no("not_allowed")),
            (c("close", account="a"), no("not_allowed")), dep("a", 1, 51), (c("withdraw", account="a", amount=1, by="Ann"), ok(balance=50, left=50)),
            (c("withdraw", account="a", amount=999), no("not_allowed")), (c("set_owner", account="a", owner=None, by="Ann"), ok(before="Ann"))]
@test("ledger2")
def payment_from_frozen_fails_to_frozen_arrives():
    return [op("a"), op("b"), dep("a", 10, 10), (c("freeze", account="b"), ok()), (c("schedule", **{"from": "a", "to": "b"}, amount=3, day=2), ok(payment=1)),
            (c("schedule", **{"from": "b", "to": "a"}, amount=1, day=2), ok(payment=2)),
            (c("next_day"), ok(day=2, failed=[{"payment": 2, "error": "frozen"}])), bal("b", 3), (c("interest", rate=10000), ok(paid=10, left=None)), bal("b", 6)]
@test("ledger2")
def account_order_and_first():
    return [op("b"), op("a"), op("A"), (c("accounts"), ok(accounts=[{"account": n, "balance": 0} for n in ["bank", "A", "a", "b"]])),
            (c("accounts", first=2), ok(accounts=[{"account": "bank", "balance": 0}, {"account": "A", "balance": 0}])), (c("accounts", first=0), no("bad_amount"))]
@test("ledger2")
def holds_list_highest_first():
    return [op("a"), dep("a", 10, 10), (c("hold", account="a", amount=1), ok(hold=1)), (c("hold", account="a", amount=2), ok(hold=2)),
            (c("holds", account="a"), ok(holds=[{"hold": 2, "amount": 2}, {"hold": 1, "amount": 1}])), (c("release", hold=9), no("unknown_hold")),
            (c("available", account="a"), ok(available=7)), (c("close", account="a"), no("not_empty"))]
@test("ledger2")
def summary_in_out_fees():
    return [op("a"), dep("a", 100, 100), (c("set_fee", kind="withdraw", rate=1000), ok(before=0)), (c("withdraw", account="a", amount=20), ok(balance=78, left=78)),
            (c("summary", day=1), ok(accounts=[{"account": "bank", "start": 0, "in": 2, "out": 0, "fees": 0, "end": 2},
                                                {"account": "a", "start": 0, "in": 100, "out": 20, "fees": 2, "end": 78}])),
            (c("summary", day=2), no("bad_day")), (c("summary", day=0), no("bad_day"))]
@test("ledger2")
def bad_name_order_and_lookup():
    return [(c("open", account="   "), no("bad_name")), (c("open", account=" abcdefghijkl "), ok()), bal("abcdefghijkl", 0),
            (c("balance", account="abcdefghijklmnop"), no("unknown_account")), op("a"), (c("rename", account="a", name="x" * 13), no("bad_name")),
            (c("set_owner", account="a", owner="x" * 13), no("bad_name")), (c("rename", account="a", name=" a "), no("exists")),
            (c("rename", account="bank", name="q"), no("reserved"))]
@test("ledger2")
def rename_keeps_history_holds_payments():
    return [op("a"), op("b"), dep("a", 9, 9), (c("hold", account="a", amount=1), ok(hold=1)), (c("schedule", **{"from": "a", "to": "b"}, amount=2, day=2), ok(payment=1)),
            (c("rename", account="a", name="n"), ok()), (c("holds", account="n"), ok(holds=[{"hold": 1, "amount": 1}])), (c("next_day"), ok(day=2, failed=[])), bal("n", 7), op("a"),
            (c("history", account="a"), ok(entries=[]))]
@test("ledger2")
def frozen_blocks_only_outgoing():
    return [op("a"), op("b"), dep("a", 9, 9), (c("freeze", account="a"), ok()), (c("withdraw", account="a", amount=100), no("frozen")),
            dep("a", 1, 10), (c("hold", account="a", amount=1), ok(hold=1)), (c("capture", hold=1), no("frozen")),
            (c("transfer", **{"from": "a", "to": "a"}, amount=1), no("same_account"))]

# %% rooms2
def room(n, s=4): return (c("add_room", room=n, seats=s), ok())
def book(r, s, e, p, n, minutes, **k): return (c("book", room=r, start=s, end=e, person=p, **k), ok(booking=n, minutes=minutes))
def bk(i, s, e, p, k=1): return {"booking": i, "start": s, "end": e, "person": p, "people": k}
def msg(kind, i, r, s, e): return {"kind": kind, "booking": i, "room": r, "start": s, "end": e}

@test("rooms2")
def set_answers_before():
    return [room("a"), (c("set_hours", open=480, close=1080), ok(before={"open": 0, "close": 1440})), (c("set_gap", room="a", minutes=5), ok(before=0)),
            (c("set_gap", room="a", minutes=0), ok(before=5)), (c("set_quota", person="p", minutes=100), ok(before=None)),
            (c("set_quota", person="p", minutes=None), ok(before=100)), (c("set_confirm", minutes=5), ok(before=None)), (c("set_confirm", minutes=None), ok(before=5))]
@test("rooms2")
def errors_order():
    return [room("a", 1), (c("set_hours", open=100, close=200), ok(before={"open": 0, "close": 1440})),
            (c("book", room="a", start=10, end=20, person="p", people=2), no("too_small")), (c("book", room="a", start=10, end=20, person="p"), no("outside_hours")),
            (c("book", room="zz", start=5, end=5, person="p"), no("bad_value")), (c("now", time=150), ok()),
            (c("book", room="a", start=10, end=20, person="p", people=2), no("past"))]
@test("rooms2")
def rooms_sorted_most_seats_first():
    return [room("b", 2), room("a", 2), room("c", 9), (c("rooms"), ok(rooms=[{"room": "c", "seats": 9}, {"room": "a", "seats": 2}, {"room": "b", "seats": 2}])),
            (c("usage", week=0), ok(rooms=[{"room": "c", "minutes": 0}, {"room": "a", "minutes": 0}, {"room": "b", "minutes": 0}])),
            (c("find", people=1, minutes=10), ok(room="c", start=0))]
@test("rooms2")
def bookings_highest_number_order_is_start():
    return [room("a"), book("a", 100, 110, "p", 1, 10), book("a", 0, 10, "p", 2, 20),
            (c("bookings", room="a"), ok(bookings=[bk(2, 0, 10, "p"), bk(1, 100, 110, "p")]))]
@test("rooms2")
def joined_rooms_block_and_gap():
    return [room("a"), room("b"), (c("join", room="h", parts=["a", "b"]), ok()), book("a", 100, 110, "p", 1, 10),
            (c("book", room="h", start=105, end=120, person="q"), no("taken")), book("b", 100, 110, "q", 2, 10),
            (c("block", room="h", start=100, end=105), ok(block=1)), (c("bookings", room="a"), ok(bookings=[])), (c("bookings", room="b"), ok(bookings=[])),
            (c("blocks", room="a"), ok(blocks=[])), (c("book", room="a", start=100, end=101, person="p"), no("blocked")),
            (c("join", room="x", parts=["h", "a"]), no("bad_value")), (c("join", room="x", parts=["a", "a"]), no("bad_value"))]
@test("rooms2")
def gap_to_blocks():
    return [room("a"), (c("set_gap", room="a", minutes=10), ok(before=0)), (c("block", room="a", start=100, end=200), ok(block=1)),
            (c("book", room="a", start=200, end=260, person="p"), no("blocked")), book("a", 210, 260, "p", 1, 50),
            (c("free", room="a", day=0), ok(free=[{"start": 0, "end": 90}, {"start": 270, "end": 1440}]))]
@test("rooms2")
def waiting_is_promoted_after_cancel():
    return [room("a"), book("a", 0, 60, "p", 1, 60), (c("book", room="a", start=0, end=60, person="q", wait=True), ok(waiting=1)),
            (c("cancel", booking=1), ok()), (c("bookings", room="a"), ok(bookings=[bk(2, 0, 60, "q")])), (c("waiting", room="a"), ok(waiting=[])),
            (c("messages", person="q"), ok(messages=[msg("booked", 2, "a", 0, 60)])), (c("cancel_waiting", waiting=1), no("unknown_waiting"))]
@test("rooms2")
def waiting_after_hours_and_quota_change():
    return [room("a"), (c("set_quota", person="q", minutes=0), ok(before=None)), book("a", 0, 60, "p", 1, 60),
            (c("book", room="a", start=0, end=60, person="q", wait=True), no("over_quota")), (c("set_quota", person="q", minutes=60), ok(before=0)),
            (c("book", room="a", start=0, end=60, person="q", wait=True), ok(waiting=1)), (c("set_quota", person="q", minutes=0), ok(before=60)),
            (c("cancel", booking=1), ok()), (c("waiting", room="a"), ok(waiting=[{"waiting": 1, "start": 0, "end": 60, "person": "q", "people": 1}])),
            (c("set_quota", person="q", minutes=None), ok(before=0)), (c("bookings", room="a"), ok(bookings=[bk(2, 0, 60, "q")]))]
@test("rooms2")
def series_all_or_nothing_and_cancel():
    return [room("a"), book("a", 1440, 1500, "z", 1, 60), (c("book_series", room="a", start=0, end=60, person="p", every=1, times=3), no("taken")),
            (c("bookings", room="a"), ok(bookings=[bk(1, 1440, 1500, "z")])), (c("messages", person="p"), ok(messages=[])),
            (c("book_series", room="a", start=100, end=160, person="p", every=1, times=2), ok(series=1, bookings=[2, 3], minutes=120)),
            (c("cancel_series", series=1), ok(cancelled=2)), (c("cancel_series", series=1), no("unknown_series"))]
@test("rooms2")
def swap_minutes_messages_and_rules():
    return [room("a", 8), room("b", 2), book("a", 0, 30, "p", 1, 30, people=5), book("b", 100, 160, "q", 2, 60),
            (c("swap", first=1, second=2), no("too_small")), (c("swap", first=1, second=1), no("bad_value")),
            (c("move", booking=1, room="a", start=200, end=230), ok(minutes=30)), (c("messages", person="p"), ok(messages=[msg("booked", 1, "a", 0, 30), msg("moved", 1, "a", 200, 230)]))]
@test("rooms2")
def clock_protects_past():
    return [room("a"), book("a", 10, 60, "p", 1, 50), (c("now", time=20), ok()), (c("cancel", booking=1), no("past")),
            (c("move", booking=1, room="a", start=100, end=110), no("past")), (c("confirm", booking=1), no("past")), (c("now", time=19), no("bad_value")),
            (c("block", room="a", start=19, end=40), no("past")), (c("block", room="a", start=30, end=40), ok(block=1)),
            (c("bookings", room="a"), ok(bookings=[bk(1, 10, 60, "p")]))]
@test("rooms2")
def confirm_cancels_unconfirmed():
    return [room("a"), (c("set_confirm", minutes=50), ok(before=None)), book("a", 100, 110, "p", 1, 10), book("a", 200, 210, "p", 2, 20), (c("now", time=40), ok()),
            (c("bookings", room="a"), ok(bookings=[bk(1, 100, 110, "p"), bk(2, 200, 210, "p")])), (c("confirm", booking=2), ok()), (c("now", time=51), ok()),
            (c("bookings", room="a"), ok(bookings=[bk(2, 200, 210, "p")])), (c("move", booking=2, room="a", start=300, end=310), ok(minutes=10)),
            (c("now", time=270), ok()), (c("bookings", room="a"), ok(bookings=[]))]
@test("rooms2")
def remove_room_and_parts():
    return [room("a"), room("b"), (c("join", room="h", parts=["a", "b"]), ok()), book("h", 0, 30, "p", 1, 30),
            (c("remove_room", room="a"), ok()), (c("bookings", room="h"), no("unknown_room")), (c("messages", person="p"), ok(messages=[msg("booked", 1, "h", 0, 30), msg("cancelled", 1, "h", 0, 30)])),
            (c("rooms"), ok(rooms=[{"room": "b", "seats": 4}])), room("a"), (c("bookings", room="a"), ok(bookings=[])), book("b", 0, 30, "p", 2, 30)]
@test("rooms2")
def rename_person_merges():
    return [room("a"), book("a", 0, 10, "x", 1, 10), book("a", 20, 30, "y", 2, 10), (c("set_quota", person="x", minutes=25), ok(before=None)),
            (c("rename_person", person="x", name="y"), ok()), (c("messages", person="y"), ok(messages=[msg("booked", 1, "a", 0, 10), msg("booked", 2, "a", 20, 30)])),
            (c("messages", person="x"), ok(messages=[])), (c("book", room="a", start=40, end=50, person="y"), no("over_quota"))]
@test("rooms2")
def usage_joined_and_plan():
    return [room("a", 2), room("b", 3), (c("join", room="h", parts=["a", "b"]), ok()), book("h", 0, 30, "p", 1, 30), book("a", 100, 110, "q", 2, 10),
            (c("usage", week=0), ok(rooms=[{"room": "h", "minutes": 30}, {"room": "b", "minutes": 30}, {"room": "a", "minutes": 40}])),
            (c("plan", day=0), ok(bookings=[{"booking": 1, "room": "h", "start": 0, "end": 30, "person": "p", "people": 1, "confirmed": False},
                                            {"booking": 2, "room": "a", "start": 100, "end": 110, "person": "q", "people": 1, "confirmed": False}]))]
@test("rooms2")
def refused_changes_nothing_minutes_no_numbers_used():
    return [room("a"), book("a", 0, 10, "p", 1, 10), (c("book", room="a", start=5, end=15, person="p"), no("taken")), book("a", 10, 20, "p", 2, 20),
            (c("move", booking=1, room="a", start=15, end=25), no("taken")), (c("move", booking=1, room="a", start=1430, end=1450), no("outside_hours")),
            (c("bookings", room="a", first=1), ok(bookings=[bk(1, 0, 10, "p")]))]

# %% tracker2
def new(n, t="x", **k): return (c("create", title=t, **k), ok(item=n))
def li(i, st="open", pr=3, t="x"): return {"item": i, "title": t, "state": st, "priority": pr}
def shown(i, **k):
    d = {"item": i, "title": "x", "state": "open", "priority": 3, "labels": [], "assignee": None, "blocked_by": [], "parent": None, "archived": False, "estimate": 0, "sprint": None}
    d.update(k); return (c("show", item=i), ok(**d))
def A(do, **k): return (c(do, **k), ok())
def n_(i, f): return {"item": i, "field": f}
def e(f, a, b, by=None): return {"field": f, "from": a, "to": b, "by": by}

@test("tracker2")
def show_has_all_fields():
    return [new(1, "  x "), shown(1), (c("create", title="  "), no("bad_value"))]
@test("tracker2")
def journal_order_and_net_change():
    return [new(1), new(2), A("add_user", user="u"), A("start", item=1), A("add_label", item=1, label=" B "), A("add_label", item=1, label="b"),
            (c("journal", item=1), ok(entries=[e("labels", [], ["b"]), e("state", "open", "doing")]))]
@test("tracker2")
def set_before():
    return [new(1), new(2), A("add_user", user="u"), (c("set_priority", item=1, priority=5), ok(before=3)), (c("set_parent", item=2, parent=1), ok(before=None)),
            (c("set_estimate", item=1, hours=4), ok(before=0)), (c("set_role", user="u", role="guest"), ok(before="member")), (c("set_limit", user="u", limit=2), ok(before=None)),
            (c("set_limit", user="u", limit=None), ok(before=2))]
@test("tracker2")
def lists_priority_five_first():
    return [new(1), new(2), (c("set_priority", item=2, priority=5), ok(before=3)), (c("list"), ok(items=[li(2, pr=5), li(1)])),
            (c("search", text="X", first=1), ok(items=[li(2, pr=5)])), (c("list", first=0), no("bad_value"))]
@test("tracker2")
def blocked_can_start_not_done():
    return [new(1), new(2), A("block", item=1, blocker=2), A("start", item=1), (c("close", item=1), no("blocked")),
            (c("block", item=2, blocker=1), no("cycle")), A("close", item=2), A("close", item=1), A("reopen", item=2), shown(1, state="done", blocked_by=[2])]
@test("tracker2")
def done_parent_reopens_up():
    return [new(1), new(2), new(3), (c("set_parent", item=2, parent=1), ok(before=None)), A("close", item=2), A("close", item=1), A("close", item=3),
            (c("set_parent", item=3, parent=2), ok(before=None)), shown(1, state="done"), A("reopen", item=3), shown(2, parent=1), shown(1), new(4, parent=1),
            (c("close", item=1), no("open_parts")), (c("set_parent", item=1, parent=3), no("cycle"))]
@test("tracker2")
def archived_hidden_and_refuses():
    return [new(1), new(2), A("add_user", user="u"), A("assign", item=1, user="u"), (c("set_estimate", item=1, hours=5), ok(before=0)), (c("archive", item=1), no("wrong_state")),
            A("close", item=1), A("archive", item=1), (c("list"), ok(items=[li(2)])), (c("search"), ok(items=[li(2)])),
            (c("load", user="u"), ok(hours=0, count=0, share=100)), (c("reopen", item=1), no("archived")), (c("archive", item=1), no("archived")),
            (c("block", item=2, blocker=1), no("archived")), A("close", item=2), (c("unarchive", item=2), no("wrong_state"))]
@test("tracker2")
def protection():
    return [new(1), A("add_user", user="g"), A("add_user", user="m"), (c("set_role", user="g", role="guest"), ok(before="member")), A("protect", on=True),
            (c("close", item=1), no("not_allowed")), (c("close", item=9, by="g"), no("not_allowed")), (c("protect", on=False), no("not_allowed")),
            (c("create", title="y", by="g"), ok(item=2)), A("watch", item=1, user="g", by="g"), A("close", item=1, by="m"),
            (c("journal", item=1), ok(entries=[e("state", "open", "done", "m")])), (c("inbox", user="g"), ok(notices=[n_(1, "state")]))]
@test("tracker2")
def inbox_newest_command_first_items_in_order():
    return [new(1), new(2), A("add_user", user="u"), A("watch", item=1, user="u"), A("watch", item=2, user="u"), A("start", item=1),
            (c("bulk", items=[2, 1], change={"do": "set_priority", "priority": 1}), ok()),
            (c("inbox", user="u"), ok(notices=[n_(1, "priority"), n_(2, "priority"), n_(1, "state")])),
            A("start", item=2, by="u"), (c("inbox", user="u", first=1), ok(notices=[n_(1, "priority")]))]
@test("tracker2")
def bulk_refused_and_restrictions():
    return [new(1), new(2), A("close", item=2), (c("bulk", items=[1, 2], change={"do": "close"}), no("wrong_state", item=2)), shown(1),
            (c("journal", item=1), ok(entries=[])), (c("bulk", items=[1], change={"do": "show"}), no("bad_value")), (c("bulk", items=[1], change={"do": "create", "title": "q"}), no("bad_value"))]
@test("tracker2")
def work_limit():
    return [new(1), new(2), A("add_user", user="u"), A("assign", item=1, user="u"), A("assign", item=2, user="u"), (c("set_limit", user="u", limit=1), ok(before=None)),
            A("start", item=1), (c("start", item=2), no("too_much_work")), (c("set_limit", user="u", limit=0), ok(before=1)), (c("set_priority", item=1, priority=1), ok(before=3)),
            A("close", item=1), (c("start", item=2), no("too_much_work"))]
@test("tracker2")
def sprint_capacity_and_done_hours():
    return [new(1), new(2), A("add_sprint", sprint="s", capacity=5), (c("set_estimate", item=1, hours=4), ok(before=0)), (c("set_estimate", item=2, hours=4), ok(before=0)),
            A("plan", item=1, sprint="s"), (c("plan", item=2, sprint="s"), no("sprint_full")), A("close", item=2), A("plan", item=2, sprint="s"),
            (c("reopen", item=2), no("sprint_full")), (c("sprint", sprint="s"), ok(items=[li(1), li(2, "done")], hours=4, progress=50))]
@test("tracker2")
def close_sprint_rules():
    return [new(1), new(2), A("add_sprint", sprint="s", capacity=9), A("add_sprint", sprint="t", capacity=0), A("plan", item=1, sprint="s"), A("plan", item=2, sprint="s"), A("close", item=2),
            (c("close_sprint", sprint="s", into="s"), no("bad_value")), A("close_sprint", sprint="s", into="t"), shown(1, sprint="t"), shown(2, state="done", sprint="s"),
            (c("sprint", sprint="s"), ok(items=[li(2, "done")], hours=0, progress=100)), (c("plan", item=1, sprint="s"), no("unknown_sprint")),
            (c("close_sprint", sprint="s", into=None), no("unknown_sprint")), (c("add_sprint", sprint="s", capacity=1), no("exists"))]
@test("tracker2")
def merge_moves_everything():
    return [new(1), new(2), new(3), new(4), A("add_label", item=1, label="a"), (c("set_parent", item=3, parent=1), ok(before=None)), A("block", item=4, blocker=1),
            A("block", item=1, blocker=3), (c("merge", item=1, into=1), no("bad_value")), A("merge", item=1, into=2),
            shown(1, state="done", labels=["a"]), shown(2, labels=["a"]), shown(3, parent=2), shown(4, blocked_by=[2])]
@test("tracker2")
def merge_cycle_changes_nothing():
    return [new(1), new(2), A("block", item=2, blocker=3) if False else new(3), A("block", item=2, blocker=3), A("block", item=3, blocker=1), (c("merge", item=1, into=2), no("cycle")), shown(1), shown(3, blocked_by=[1])]
@test("tracker2")
def remove_user_clears():
    return [new(1), A("add_user", user="u"), A("assign", item=1, user="u"), A("watch", item=1, user="u"), A("start", item=1), A("remove_user", user="u"),
            shown(1, state="doing"), (c("inbox", user="u"), no("unknown_user")), A("add_user", user="u"), A("close", item=1), (c("inbox", user="u"), ok(notices=[]))]
@test("tracker2")
def rename_label_skips_archived():
    return [new(1), new(2), A("add_label", item=1, label="a"), A("add_label", item=2, label="a"), A("add_label", item=2, label="b"), A("close", item=1), A("archive", item=1),
            A("rename_label", label=" A ", name="B"), shown(1, state="done", labels=["a"], archived=True), shown(2, labels=["b"]),
            (c("journal", item=2, first=1), ok(entries=[e("labels", ["a", "b"], ["b"])]))]
