"""New tests, written from the requirements alone and before they were run on any program.

After the first run 8 expected answers that the reference program also failed were corrected: 7 line numbers in query
and one in spans (undo on a locked calendar raises Locked). Nothing else was changed.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def write(project, tests):
    lines = [json.dumps({"name": n, "since": 20, "until": 20, "rule": r, "calls": [c for c, _ in pairs], "expect": [e for _, e in pairs]},
                        ensure_ascii=False) for n, r, pairs in tests]
    (HERE / f"{project}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(project, len(tests))


# %% stock
def c(do, **fields):
    return {"do": do, **fields}


def ok(value, **extra):
    return {"ok": value, **extra}


def err(error, **extra):
    return {"error": error, **extra}


def rec(item, place, count):
    return c("receive", item=item, place=place, count=count)


def E(item, count):
    return {"item": item, "count": count}


def anything_ok(item, place, count, total):
    return (rec(item, place, count), ok({"count": total}))


def stock_of(item, *places):
    return (c("stock", item=item), ok({"total": sum(n for _, n in places), "places": [{"place": p, "count": n} for p, n in places]}))


BOX = (c("recipe", kit="box", parts=[E("tea", 2)]), ok({"kit": "box", "parts": 1}))
stock = [
    ("recipe names are cleaned", 3, [(c("recipe", kit=" Box ", parts=[E("TEA", 1)]), ok({"kit": "box", "parts": 1})), anything_ok("tea", "a", 1, 1),
        (c("build", kit="BOX", place=" A", count=1), ok({"count": 1})), stock_of("Box", ("a", 1))]),
    ("bad part name has its line", 7, [(c("recipe", kit="box", parts=[E("tea", 1), E("9", 1)]), err("bad-name", field="item", line=2))]),
    ("empty parts list", 7, [(c("recipe", kit="box", parts=[]), err("bad-list", field="parts"))]),
    ("own part has its line", 7, [(c("recipe", kit="box", parts=[E("tea", 1), E("Box", 1)]), err("own-part", line=2))]),
    ("build count zero before no recipe", 4, [(c("build", kit="box", place="a", count=0), err("bad-count", field="count")),
        (c("build", kit="box", place="a", count=1), err("no-recipe"))]),
    ("build is undone and redone", 15, [anything_ok("tea", "a", 4, 4), BOX, (c("build", kit="box", place="a", count=2), ok({"count": 2})),
        (c("undo"), ok({"undone": "build"})), stock_of("tea", ("a", 4)), stock_of("box"), (c("redo"), ok({"redone": "build"})), stock_of("box", ("a", 2))]),
    ("build into an over full place", 12, [anything_ok("tea", "a", 4, 4), anything_ok("jam", "a", 9, 9),
        (c("limit", place="a", count=3), ok({"place": "a", "limit": 3})), BOX, (c("build", kit="box", place="a", count=1), err("place-full", room=0)),
        stock_of("tea", ("a", 4))]),
    ("build warns of low parts", 10, [anything_ok("tea", "a", 6, 6), (c("minimum", item="tea", count=5), ok({"item": "tea", "minimum": 5})), BOX,
        (c("build", kit="box", place="a", count=1), ok({"count": 1}, low=["tea"]))]),
    ("undone close-place brings the limit back", 6, [anything_ok("tea", "c", 3, 3), (c("limit", place="c", count=5), ok({"place": "c", "limit": 5})),
        (c("close-place", place="c", to="s"), ok({"moved": [E("tea", 3)]})), (c("undo"), ok({"undone": "close-place"})),
        (rec("tea", "c", 3), err("place-full", room=2))]),
    ("close-place into a full place", 12, [anything_ok("tea", "c", 3, 3), (c("limit", place="s", count=2), ok({"place": "s", "limit": 2})),
        (c("close-place", place="c", to="s"), err("place-full", room=2)), stock_of("tea", ("c", 3))]),
    ("close-place of an empty place is a change", 6, [(c("limit", place="c", count=1), ok({"place": "c", "limit": 1})),
        (c("close-place", place="c", to="s"), ok({"moved": []})), (c("undo"), ok({"undone": "close-place"})), (rec("tea", "c", 2), err("place-full", room=1))]),
    ("close-place names in field order", 3, [(c("close-place", place="?", to="?"), err("bad-name", field="place"))]),
    ("discount bounds", 4, [(c("discount", item="tea", **{"from": 0, "percent": 5}), err("bad-count", field="from")),
        (c("discount", item="tea", **{"from": 1, "percent": 101}), err("bad-count", field="percent")),
        (c("discount", item="tea", **{"from": 1, "percent": 0}), ok({"item": "tea", "from": 1, "percent": 0}))]),
    ("discount is undone", 6, [(c("price", item="tea", price=100), ok({"item": "tea", "price": 100})),
        (c("discount", item="tea", **{"from": 1, "percent": 50}), ok({"item": "tea", "from": 1, "percent": 50})), (c("undo"), ok({"undone": "discount"})),
        (c("order", customer="ann", lines=[E("tea", 2)]), ok({"order": 1})),
        (c("show-order", order=1), ok({"order": 1, "customer": "ann", "state": "open", "lines": [{"item": "tea", "count": 2, "price": 100, "amount": 200}], "amount": 200}))]),
    ("return into a full place", 12, [anything_ok("tea", "a", 2, 2), (c("order", customer="ann", lines=[E("tea", 2)]), ok({"order": 1})),
        (c("ship", order=1), ok({"taken": [{"item": "tea", "place": "a", "count": 2}]})), (c("limit", place="b", count=1), ok({"place": "b", "limit": 1})),
        (c("return", order=1, item="tea", count=2, place="b"), err("place-full", room=1)),
        (c("return", order=1, item="tea", count=3, place="b"), err("too-many", left=2))]),
    ("undone cancel warns", 10, [anything_ok("tea", "a", 10, 10), (c("minimum", item="tea", count=5), ok({"item": "tea", "minimum": 5})),
        (c("order", customer="ann", lines=[E("tea", 6)]), ok({"order": 1}, low=["tea"])), (c("cancel", order=1), ok({"order": 1})),
        (c("undo"), ok({"undone": "cancel"}, low=["tea"]))]),
    ("redo warns", 10, [anything_ok("tea", "a", 10, 10), (c("minimum", item="tea", count=5), ok({"item": "tea", "minimum": 5})),
        (c("take", item="tea", place="a", count=6), ok({"count": 4}, low=["tea"])), (c("undo"), ok({"undone": "take"})),
        (c("redo"), ok({"redone": "take"}, low=["tea"]))]),
    ("delivery past a limit names its line", 7, [(c("limit", place="a", count=5), ok({"place": "a", "limit": 5})),
        (c("delivery", place="a", lines=[E("tea", 3), E("jam", 3)]), err("place-full", room=2, line=2)), stock_of("tea")]),
    ("redo of a close-place ignores limits", 15, [anything_ok("tea", "c", 3, 3), (c("close-place", place="c", to="s"), ok({"moved": [E("tea", 3)]})),
        (c("undo"), ok({"undone": "close-place"})), (c("redo"), ok({"redone": "close-place"})), stock_of("tea", ("s", 3))]),
    ("needed counts kits like other items", 20, [BOX, (c("minimum", item="box", count=2), ok({"item": "box", "minimum": 2}, low=["box"])),
        (c("needed"), ok([{"item": "box", "buy": 2, "orders": []}]))]),
]
write("stock", stock)


# %% query
def q(stdin, out, code=0, *args):
    return ({"args": list(args), "stdin": stdin}, {"code": code, "out": out})


def table(name, *lines):
    return "\n".join([f"table {name}", *lines, "end"]) + "\n"


query = [
    ("append matches columns whatever the case", 3, [q(table("a", "Name", "x") + table("b", "name", "y") + "from a | append B\n", "Name\nx\ny")]),
    ("append shows unknown table as written", 3, [q(table("a", "n", "1") + "from a | append Zz\n", "error line 5: unknown table Zz", 1)]),
    ("pivot may not repeat a column name", 8, [q(table("t", "a, k, v", "1, A, 2") + "from t | pivot k: sum(v)\n", "error line 5: duplicate column A", 1)]),
    ("pivot values differing in case collide", 8, [q(table("t", "k, v", "x, 1", "X, 2") + "from t | pivot k: sum(v)\n", "error line 6: duplicate column x", 1)]),
    ("pivot values that show alike collide", 8, [q(table("t", "k, v", "1.001, 1", "1.002, 2") + "from t | pivot k: sum(v)\n", "error line 6: duplicate column 1", 1)]),
    ("pivot heading with a comma is quoted", 13, [q(table("t", "k, v", '"a,b", 1') + "from t | pivot k: sum(v)\n", '"a,b"\n1')]),
    ("pivot heading is rounded", 7, [q(table("t", "k, v", "007, 1", "2.005, 2") + "from t | pivot k: sum(v)\n", "2.01,7\n2,1")]),
    ("pivot count without rows is missing", 4, [q(table("t", "n, k", "a, x", "b, y") + "from t | pivot k: count()\n", "n,x,y\na,1,\nb,,1")]),
    ("saved values stay exact", 7, [q(table("t", "x", "1.001", "1.002") + "from t | save s\nfrom s | where x = 1.001\n", "x\n1")]),
    ("failed query saves nothing", 6, [q(table("t", "x", "a") + "from t | let y = x + 1 | save s\nfrom s\n",
        "error line 5: not a number: a\n\nerror line 6: unknown table s", 1)]),
    ("join may not repeat a name in another case", 8, [q(table("a", "k, n", "1, x") + table("b", "j, N", "1, y") + "from a | join b on k = j\n",
        "error line 9: duplicate column N", 1)]),
    ("joined text of a missing value is missing", 4, [q(table("t", "a, b", ", y") + 'from t | let c = a & b | let d = upper(a) | let e = length("")\n', "a,b,c,d,e\n,y,,,")]),
    ("empty set value is missing", 4, [q(table("t", "a", "1") + "from t | where a != $x\n", "a", 0, "--set", "x=")]),
    ("unknown value goes before value errors", 6, [q(table("t", "a", "b") + "from t | let c = a + 1 | where a = a\nfrom t | where a + 1 > $No\n",
        "error line 5: not a number: b\n\nerror line 6: unknown value No", 1)]),
    ("set number is shown rounded", 7, [q(table("t", "a", "1") + "from t | let b = $n\n", "a,b\n1,2.01", 0, "--set", "n=2.005")]),
    ("set text with comma is quoted", 13, [q(table("t", "a", "1") + "from t | let b = $n\n", 'a,b\n1,"x,y"', 0, "--set", "n=x,y")]),
    ("appended gaps sort last", 4, [q(table("a", "x", "1") + table("b", "y", "2") + "from a | append b | sort x desc\n", "x,y\n1,\n,2")]),
    ("append then group leaves missing out", 10, [q(table("a", "g, v", "p, 1") + table("b", "g", "p") + "from a | append b | group g: count() as n, average(v) as m\n",
        "g,n,m\np,2,1")]),
]
write("query", query)


# %% notes
def n(args, stdin, out, code=0):
    return ({"args": args, "stdin": stdin}, {"code": code, "out": out})


SOUP = "# Soup\nserves: 2\n- flour: 600 g\n# Apple cake\nserves: 1\n- egg: 1\n"
notes = [
    ("plan finds titles whatever case and blanks", 5, [n(["plan", "apple   CAKE=2"], SOUP, "egg: 2")]),
    ("plan with only", 12, [n(["plan", "--only", "soup", "Apple cake=2", "Soup=2"], SOUP, "flour: 600 g")]),
    ("plan with nothing to buy", 6, [n(["plan", "Soup=2"], "+ flour\n" + SOUP, "nothing")]),
    ("plan usage before text errors", 3, [n(["plan", "Soup"], "nonsense\n", "usage: bad argument", 2), n(["plan"], "nonsense\n", "usage: missing argument", 2),
        n(["plan", "Soup=1"], "nonsense\n- x:\n", "line 1: unknown line", 1)]),
    ("stock of nothing", 6, [n(["stock"], SOUP, "nothing")]),
    ("stock adds grams and kilograms and sorts", 15, [n(["stock"], "+ Salt: 2 spoon\n+ flour: 1 kg\n+ flour: 500 g\n+ salt: 1\n", "flour: 1.5 kg\nSalt: 1\nSalt: 2 spoon")]),
    ("stock is not narrowed by only", 12, [n(["stock", "--only", "Soup"], "+ egg: 2\n" + SOUP, "egg: 2")]),
    ("buy spells a used ingredient as first in the text", 7, [n(["buy", "--only", "A"], "# A\n- @B: 1\n- Salt: 1 g\n# B\nserves: 1\n- salt: 1 g\n", "Salt: 2 g"),
        n(["buy"], "# A\nserves: 1\n- @B: 1\n# C\n- SALT: 1 g\n# B\nserves: 1\n- salt: 1 g\n", "SALT: 3 g")]),
    ("tiny amount in a step", 4, [n(["scale", "1"], "# S\nserves: 1000\n- salt: 1 g\n> add {salt}\n", "# S\nserves: 1\n- salt: 0.01 g\n> add 0.01 g salt")]),
    ("braces match names loosely", 5, [n(["show"], "# S\n- Olive  Oil: 1/3\n> use {olive   oil}\n", "# S\n- Olive Oil: 0.33\n> use 0.33 Olive Oil")]),
    ("json steps replace braces", 20, [n(["json"], "# S\n- salt ?\n> add {salt}\n",
        '[{"title":"S","ingredients":[{"name":"salt","optional":true}],"steps":["add salt"]}]')]),
    ("check lists new errors together", 16, [n(["check"], "+ egg: 0\n# S\n> {x}\n+ salt\n- @: 1\n- @Q: 1\n",
        "line 1: bad amount\nline 3: unknown ingredient\nline 4: too late\nline 5: missing name\nline 6: unknown recipe", 1)]),
    ("tagged matches names loosely", 5, [n(["tagged", "FOR   guests"], "# S\ntags: for guests\n", "S")]),
    ("time with no times", 6, [n(["time"], SOUP, "nothing")]),
    ("home is taken from a sum", 15, [n(["buy"], "+ flour: 0.4 kg\n" + SOUP, "egg: 1\nflour: 200 g")]),
    ("only an unknown recipe", 12, [n(["plan", "--only", "Pie", "Soup=1"], SOUP, "cannot: no recipe Pie", 3)]),
    ("names go through used recipes", 17, [n(["names", "--only", "A"], "# A\n- @B: 1\n# B\nserves: 1\n- salt\n", "salt")]),
    ("plan missing recipe spelled as called", 19, [n(["plan", "Soup=1", "The   Pie=2"], SOUP, "cannot: no recipe The Pie", 3)]),
]
write("notes", notes)


# %% spans
def py(*pairs):
    return [("import spans", None), ("c = spans.Calendar()", None), *pairs]


def raises(name):
    return {"raises": name}


D = "2024-05-06 "  # a Monday


def at(a, b):
    return f'"{D}{a}", "{D}{b}"'


def add(a, b, extra=""):
    return f"c.add({at(a, b)}{extra})"


spans = [
    ("totals checks its times", 3, py(('c.totals("x", "y")', raises("BadTime")), (f"c.totals({at('10:00', '09:00')})", raises("BadSpan")))),
    ("tags come sorted and cleaned", 7, py((add("09:00", "10:00", ', tags=["b", " B1 ", "A"]'), 1), ("c.tags()", ["a", "b", "b1"]),
        ("t = c.tags(); t.append('z')", None), ("c.tags()", ["a", "b", "b1"]))),
    ("locked rename comes first", 10, py(("c.lock()", None), ("c.rename_tag(1, '?')", raises("Locked")))),
    ("rename checks names before the calendar", 8, py(("c.rename_tag('nope', '?')", raises("BadName")), ("c.rename_tag('nope', 'x')", raises("NotFound")),
        ("c.rename_tag('nope', 'nope')", raises("NotFound")))),
    ("rename is one step and same names are none", 11, py((add("09:00", "10:00", ', tags=["a"]'), 1), (add("11:00", "12:00", ', tags=["a"]'), 2),
        ("c.rename_tag(' A', 'a')", [1, 2]), ("c.rename_tag('a', 'z')", [1, 2]), ("c.undo()", True), ("c.tags()", ["a"]), ("c.undo()", True),
        ("len(c.entries())", 1))),
    ("group names follow the name rule", 8, py(("g = spans.Group()", None), ("g.put(' Bo ', c)", None), ("g.put('Al', c)", None), ("g.put('a_b', c)", raises("BadName")),
        ("g.names()", ["al", "bo"]), ("g.drop(5)", raises("BadName")), ("g.drop('zed')", raises("NotFound")), ("g.drop('BO')", None), ("g.names()", ["al"]))),
    ("group put wants a calendar", 3, py(("g = spans.Group()", None), ("g.put('a', 5)", raises("BadValue")), ("g.put('?', 5)", raises("BadName")), ("g.names()", []))),
    ("group free checks each argument", 3, py(("g = spans.Group()", None), (f"g.free({at('09:00', '10:00')}, True)", raises("BadValue")),
        (f"g.free({at('10:00', '09:00')}, 0)", raises("BadValue")), (f"g.free({at('10:00', '09:00')})", raises("BadSpan")))),
    ("available with working hours", 17, py(("c.set_hours(1, '09:00', '17:00')", None), ("g = spans.Group()", None), ("g.put('a', c)", None),
        (f"g.available({at('10:00', '11:00')})", ["a"]))),
    ("group free cuts before the length", 17, py((add("09:30", "10:00"), 1), ("g = spans.Group()", None), ("g.put('a', c)", None),
        (f"g.free({at('09:00', '11:00')}, 45)", [[D + "10:00", D + "11:00"]]))),
    ("text of another type", 3, py(("spans.from_text(5)", raises("BadValue")), ("spans.from_text('x')", raises("BadText")))),
    ("loaded calendar keeps everything", 19, py((add("09:00", "10:00", ', "a|b\\\\c", ["x"], True'), 1), ("c.set_hours(1, '00:00', '24:00')", None),
        ("d = spans.from_text(c.to_text())", None), ("d.to_text() == c.to_text()", True), ("d.undo()", False), ("d.get(1)['title']", "a|b\\c"))),
    ("new changers are locked", 10, py(("c.lock()", None), ("c.clear(1, 2, 3)", raises("Locked")), ("c.set_hours(0, 1, 2)", raises("Locked")),
        ("c.clear_hours(0)", raises("Locked")), ("c.repeat(0, 0, 0)", raises("Locked")), ("c.undo()", raises("Locked")))),
    ("clear is one step and keeps ids used", 11, py((add("09:00", "12:00"), 1), (f"c.clear({at('10:00', '11:00')})", [1]), ("c.undo()", True),
        ("len(c.entries())", 1), (add("13:00", "14:00"), 3))),
    ("clear checks the tag before the order of times", 3, py((f"c.clear({at('11:00', '10:00')}, '?')", raises("BadName")))),
    ("same hours again are no step", 11, py(("c.set_hours(1, '09:00', '10:00')", None), ("c.set_hours(1, '09:00', '10:00')", None), ("c.undo()", True),
        ("c.hours()", []), ("c.undo()", False))),
    ("repeat checks count before the id", 3, py(("c.repeat(9, 1, True)", raises("BadValue")), ("c.set_hours(True, '09:00', '10:00')", raises("BadValue")),
        ("c.change(9, tentative=1)", raises("BadValue")), ("c.change(9, start='x')", raises("BadTime")))),
    ("result lists belong to the caller", 7, py((add("09:00", "11:00"), 1), (add("10:00", "12:00"), 2), ("p = c.conflicts(); p[0].append(9)", None),
        ("c.conflicts()", [[1, 2]]))),
]
write("spans", spans)
