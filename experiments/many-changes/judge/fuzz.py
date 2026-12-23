"""Random command sequences: all programs of a project against its reference. usage: fuzz.py <project> <seeds>"""
import json, random, subprocess, sys, collections
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
HERE = Path(__file__).parent
p, N = sys.argv[1], int(sys.argv[2])
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "ref" / p)); from reference import Reference
C = random.choice
def W(*pairs):  # weighted
    return random.choices([a for a, _ in pairs], [b for _, b in pairs])[0]
def ledger():
    n = lambda: W(("a", 6), ("b", 5), ("c", 3), ("A", 1), ("bank", 1), (" a ", 1), ("x" * 13, .2), ("zz", .3))
    amt = lambda: W((1, 2), (5, 2), (10, 3), (33, 2), (100, 2), (0, .2), (999, .5))
    rate = lambda: W((0, 1), (50, 2), (1000, 2), (3333, 1), (10000, .5))
    do = W(*[(x, w) for x, w in dict(open=6, deposit=9, withdraw=6, balance=2, transfer=6, history=2, freeze=2, unfreeze=2, set_limit=2, audit=1, set_fee=2, accounts=1, total=1, close=2,
        hold=4, release=2, capture=3, holds=1, available=3, undo=4, batch=2, interest=2, next_day=4, set_daily_limit=2, schedule=4, cancel_payment=1, payments=1, rename=2, set_owner=2, set_minimum=2, split=3, summary=2).items()])
    c = {"do": do}
    if do in ("open", "deposit", "withdraw", "balance", "history", "freeze", "unfreeze", "set_limit", "close", "hold", "holds", "available", "set_daily_limit", "rename", "set_owner", "set_minimum"): c["account"] = n()
    if do in ("deposit", "withdraw", "transfer", "hold", "schedule", "split"): c["amount"] = amt()
    if do in ("transfer", "schedule"): c["from"], c["to"] = n(), n()
    if do == "set_limit": c["limit"] = W((0, 1), (20, 2), (100, 1))
    if do == "set_fee": c.update(kind=C(["withdraw", "transfer"]), rate=rate())
    if do == "interest": c["rate"] = C([1, 150, 3333, 10000])
    if do in ("set_daily_limit",): c["amount"] = W((None, 1), (0, 1), (10, 2), (100, 2))
    if do == "set_minimum": c["amount"] = W((0, 2), (5, 2), (50, 1))
    if do in ("release", "capture"): c["hold"] = random.randint(1, 4)
    if do == "cancel_payment": c["payment"] = random.randint(1, 4)
    if do == "schedule": c["day"] = random.randint(1, 4)
    if do == "rename": c["name"] = n()
    if do == "set_owner": c["owner"] = W((None, 2), ("Ann", 2), (" Ann ", 1), ("Bob", 1), ("x" * 13, .3))
    if do == "split": c["from"] = n(); c["to"] = [{"account": n(), "weight": W((1, 3), (2, 2), (3, 1), (0, .1))} for _ in range(random.randint(1, 3))]
    if do == "summary": c["day"] = random.randint(0, 4)
    if do == "batch": c["commands"] = [ledger() for _ in range(random.randint(1, 3))]
    if do in ("history", "holds", "accounts", "payments", "summary", "audit") and random.random() < .15: c["first"] = C([1, 2, 0])
    if random.random() < .3: c["by"] = C(["Ann", "Bob"])
    return c
def rooms():
    r = lambda: W(("a", 6), ("b", 5), ("c", 3), ("h", 3), ("i", 1), ("zz", .2))
    per = lambda: W(("p", 4), ("q", 3), ("s", 1))
    t = lambda: C([0, 30, 60, 90, 100, 120, 200, 240, 600, 1380, 1440, 1500, 1550, 2880])
    do = W(*[(x, w) for x, w in dict(add_room=5, book=14, cancel=3, bookings=4, rooms=1, set_hours=1, move=4, set_gap=2, free=3, messages=3, book_series=3, cancel_series=2, set_quota=2,
        waiting=3, cancel_waiting=1, block=3, unblock=1, blocks=2, remove_room=1, swap=3, find=2, join=2, now=1.5, confirm=2, set_confirm=1, usage=2, rename_person=1, plan=2).items()])
    c = {"do": do}
    if do in ("add_room", "book", "bookings", "move", "set_gap", "free", "book_series", "waiting", "block", "blocks", "remove_room"): c["room"] = r()
    if do == "join": c["room"] = C(["h", "i"]); c["parts"] = random.sample(["a", "b", "c"], C([2, 2, 3]))
    if do == "add_room": c["seats"] = C([1, 2, 4, 8])
    if do in ("book", "move", "book_series", "block"):
        c["start"] = t(); c["end"] = c["start"] + C([10, 30, 60, 120]) if random.random() < .97 else c["start"]
    if do in ("book", "book_series"):
        c["person"] = per()
        if random.random() < .3: c["people"] = C([1, 2, 5])
    if do == "book" and random.random() < .35: c["wait"] = True
    if do == "book_series": c.update(every=C([1, 2, 7]), times=C([1, 2, 3]))
    if do in ("cancel", "move", "confirm"): c["booking"] = random.randint(1, 6)
    if do == "swap": c["first"], c["second"] = random.randint(1, 5), random.randint(1, 5)
    if do == "cancel_series": c["series"] = random.randint(1, 3)
    if do == "cancel_waiting": c["waiting"] = random.randint(1, 3)
    if do == "unblock": c["block"] = random.randint(1, 3)
    if do == "set_hours": c["open"], c["close"] = C([(0, 1440), (0, 600), (60, 1440), (100, 50)])
    if do == "set_gap": c["minutes"] = C([0, 10, 30])
    if do == "set_quota": c["person"] = per(); c["minutes"] = C([None, 0, 60, 120, 300])
    if do == "set_confirm": c["minutes"] = C([None, 30, 120, 1000])
    if do in ("free", "find", "plan") and random.random() < .7: c["day"] = C([0, 0, 1])
    if do == "usage" and random.random() < .7: c["week"] = C([0, 1])
    if do == "find": c.update(people=C([1, 4, 9]), minutes=C([30, 60, 600]))
    if do == "now": c["time"] = rooms.now = rooms.now + C([0, 10, 50, 100])
    if do == "messages": c["person"] = per()
    if do == "rename_person": c["person"], c["name"] = per(), per()
    if do in ("bookings", "rooms", "free", "messages", "waiting", "blocks", "usage", "plan") and random.random() < .1: c["first"] = C([1, 2])
    return c
def tracker():
    i = lambda: W(*[(k, 6 - k if k < 6 else .3) for k in range(1, 7)])
    u = lambda: W(("u", 5), ("v", 4), (" u ", .5), ("w", .5), ("x" * 13, .1))
    lab = lambda: W(("a", 3), ("b", 2), (" A ", 1), (" ", .2))
    sp = lambda: W(("s", 3), ("t", 2), ("z", .2))
    do = W(*[(x, w) for x, w in dict(create=10, show=5, close=5, reopen=2, list=2, start=4, set_priority=2, journal=3, edit=2, add_label=3, remove_label=1, add_user=4, assign=4, block=3, unblock=1,
        set_parent=3, search=2, archive=3, unarchive=1, set_estimate=3, load=2, set_role=1, protect=1, set_limit=2, merge=2, bulk=3, add_sprint=3, plan=4, sprint=3, close_sprint=1, watch=4, unwatch=1, inbox=3, remove_user=1, rename_label=2).items()])
    c = {"do": do}
    if do in ("show", "close", "reopen", "start", "set_priority", "journal", "edit", "add_label", "remove_label", "assign", "block", "unblock", "set_parent", "archive", "unarchive", "set_estimate", "merge", "plan", "watch", "unwatch"): c["item"] = i()
    if do in ("create", "edit"): c["title"] = C(["x", " Door ", "paint door", "  "])
    if do == "create" and random.random() < .2: c["parent"] = i()
    if do == "set_priority": c["priority"] = C([1, 2, 3, 5, 5, 0])
    if do in ("add_label", "remove_label"): c["label"] = lab()
    if do in ("add_user", "set_role", "set_limit", "load", "watch", "unwatch", "inbox", "remove_user"): c["user"] = u()
    if do == "assign": c["user"] = W((u(), 4), (None, 1))
    if do in ("block", "unblock"): c["blocker"] = i()
    if do == "set_parent": c["parent"] = W((i(), 4), (None, 1))
    if do == "set_estimate": c["hours"] = C([0, 2, 5, 9])
    if do == "set_role": c["role"] = C(["guest", "member", "member"])
    if do == "protect": c["on"] = random.random() < .35
    if do == "set_limit": c["limit"] = C([None, 0, 1, 2])
    if do == "merge": c["into"] = i()
    if do == "add_sprint": c.update(sprint=sp(), capacity=C([0, 5, 10, 100]))
    if do == "plan": c["sprint"] = W((sp(), 4), (None, 1))
    if do in ("sprint",): c["sprint"] = sp()
    if do == "close_sprint": c["sprint"], c["into"] = sp(), W((sp(), 2), (None, 1))
    if do == "rename_label": c["label"], c["name"] = lab(), lab()
    if do == "search":
        if random.random() < .4: c["text"] = C(["door", "X"])
        if random.random() < .3: c["label"] = lab()
        if random.random() < .3: c["state"] = C(["open", "doing", "done", "no"])
        if random.random() < .3: c["assignee"] = C(["u", None, "zz"])
    if do == "list" and random.random() < .3: c["state"] = C(["open", "done"])
    if do == "bulk":
        inner = tracker()
        while "item" not in inner or inner["do"] == "bulk": inner = tracker()
        inner.pop("item"); inner.pop("by", None); c["items"] = [i() for _ in range(random.randint(1, 3))]; c["change"] = inner
    if do in ("list", "journal", "search", "inbox", "sprint") and random.random() < .12: c["first"] = C([1, 2, 0])
    if random.random() < .35: c["by"] = C(["u", "v"])
    return c
gen = {"ledger2": ledger, "rooms2": rooms, "tracker2": tracker}[p]
def sequence(seed):
    random.seed(seed); rooms.now = 0
    cmds = []
    if p == "rooms2": cmds = [{"do": "add_room", "room": x, "seats": 8} for x in "abc"]
    if p == "ledger2": cmds = [{"do": "open", "account": x} for x in "abc"] + [{"do": "deposit", "account": x, "amount": 100} for x in "abc"]
    if p == "tracker2": cmds = [{"do": "add_user", "user": x} for x in "uv"] + [{"do": "create", "title": "x"}] * 4
    return cmds + [gen() for _ in range(40)]
runs = sorted(d for d in (HERE / "exp/results/counted").iterdir() if d.name.startswith(p) and d.is_dir())
def answers(run, cmds):
    r = subprocess.run([sys.executable, "-B", "main.py"], cwd=run / "program", input="".join(json.dumps(c) + "\n" for c in cmds), capture_output=True, text=True, timeout=20)
    return [json.loads(l) for l in r.stdout.splitlines()]
found = {r.name: collections.OrderedDict() for r in runs}
count = collections.Counter()
with ThreadPoolExecutor(8) as pool:
    for seed in range(N):
        cmds = sequence(seed); ref = Reference(21)
        exp = [json.loads(json.dumps(ref.answer(json.loads(json.dumps(c))))) for c in cmds]
        for run, got in zip(runs, pool.map(lambda r: answers(r, cmds), runs)):
            i = next((i for i, e in enumerate(exp) if i >= len(got) or json.dumps(e, sort_keys=True) != json.dumps(got[i], sort_keys=True)), None)
            if i is None: continue
            count[run.name] += 1
            e, g = exp[i], got[i] if i < len(got) else {"crash": 1}
            if e["ok"] and g.get("ok"): key = (cmds[i]["do"], *sorted(k for k in {*e, *g} if e.get(k, "?") != g.get(k, "?")))
            else: key = (cmds[i]["do"], e.get("error", "ok"), g.get("error", "ok" if g.get("ok") else "crash"))
            old = found[run.name].get(str(key))
            if not old or len(old["cmds"]) > i + 1: found[run.name][str(key)] = {"seed": seed, "cmds": cmds[:i + 1], "expected": e, "got": g}
json.dump(found, open(HERE / f"fuzz_{p}.json", "w"))
for r in runs: print(r.name, f"diverging sequences {count[r.name]}/{N}", "kinds", len(found[r.name]), list(found[r.name])[:6] if "-A-" not in r.name else "")
