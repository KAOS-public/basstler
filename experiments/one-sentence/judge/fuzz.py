"""Random inputs: every final program against the reference. usage: fuzz.py <copy of experiment> <project> <cases>

Prints for each run how many inputs differ from the reference, and keeps the shortest differing input of each kind of difference.
"""
import collections, json, os, random, subprocess, sys, shutil, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
os.environ["MESSAGE_ON_EITHER_OUTPUT"] = "1"
B = Path(sys.argv[1]); sys.path.insert(0, str(B / "harness"))
import hidden_tests as h
R = random.Random(7)
pick = R.choice


# %% stock
NAMES = ["tea", "Tea ", "jam", "box", "a", "b", "c", "9x", ""]
ITEM = ["tea", "tea", " TEA", "jam", "box", "box", "?"]
PLACE = ["a", "a", "b", "B ", "c"]
NUM = [1, 1, 2, 2, 3, 5, 7, 0, 1.5, True, None, 101]


def num():
    return pick(NUM[:7]) if R.random() < .9 else pick(NUM)


def name(pool):
    return pick(pool[:-1]) if R.random() < .95 else pick(["9x", "", 5, None])


def entries():
    if R.random() < .07:
        return pick([[], None, "x", [1]])
    return [{"item": name(ITEM), "count": num()} for _ in range(R.randint(1, 3))]


def order_no():
    return pick([1, 1, 2, 3]) if R.random() < .9 else pick([0, 9, "1", 1.0, True, None])


def stock_call():
    do = pick("receive receive receive take move stock place items undo undo redo delivery order order show-order ship ship cancel "
              "minimum price limit return recipe build close-place discount needed".split())
    f = {"receive": lambda: {"item": name(ITEM), "place": name(PLACE), "count": num()},
         "take": lambda: {"item": name(ITEM), "place": name(PLACE), "count": num()},
         "move": lambda: {"item": name(ITEM), "from": name(PLACE), "to": name(PLACE), "count": num()},
         "stock": lambda: {"item": name(ITEM)}, "place": lambda: {"place": name(PLACE)}, "items": dict, "undo": dict, "redo": dict, "needed": dict,
         "delivery": lambda: {"place": name(PLACE), "lines": entries()}, "order": lambda: {"customer": name(["ann", "Bo", "x"]), "lines": entries()},
         "show-order": lambda: {"order": order_no()}, "ship": lambda: {"order": order_no()}, "cancel": lambda: {"order": order_no()},
         "minimum": lambda: {"item": name(ITEM), "count": num()}, "price": lambda: {"item": name(ITEM), "price": pick([1, 33, 250, num()])},
         "limit": lambda: {"place": name(PLACE), "count": num()},
         "return": lambda: {"order": order_no(), "item": name(ITEM), "count": num(), "place": name(PLACE)},
         "recipe": lambda: {"kit": name(["box", "kit", "x"]), "parts": entries()},
         "build": lambda: {"kit": name(["box", "box", "kit", "x"]), "place": name(PLACE), "count": num()},
         "close-place": lambda: {"place": name(PLACE), "to": name(PLACE)},
         "discount": lambda: {"item": name(ITEM), "from": num(), "percent": pick([0, 15, 33, 100, 101])}}[do]()
    return {"do": do, **f}


def stock_case():
    return [stock_call() for _ in range(14)]


# %% spans
def t(valid=.95):
    if R.random() > valid:
        return pick(["x", 5, None, "2100-01-01 00:00"])
    return f"2024-05-0{pick([6, 6, 6, 7])} {pick(['00:00', '09:00', '09:30', '10:00', '11:00', '17:00', '23:59'])}"


def span():
    a, b = sorted([t(1), t(1)])
    if R.random() < .1:
        a, b = b, a
    if R.random() < .08:
        a = t(0)
    return f"{a!r}, {b!r}"


def ident():
    return pick([1, 1, 2, 3, 4, 9, 0, True, "1"])


def tag():
    return pick(["'a'", "'A '", "'b'", "'c'", "'?'", "5", "None"])


def tags():
    return pick(["['a']", "['b','A']", "[]", "('c',)", "['?']", "'a'", "None"])


def flag():
    return pick(["True", "False", "False", "None", "1"])


def spans_call():
    return pick([
        lambda: f"c.add({span()})", lambda: f"c.add({span()}, 't', {tags()}, {flag()})", lambda: f"c.add({span()}, tags={tags()})",
        lambda: "c.entries()", lambda: f"c.entries(tag={tag()})", lambda: f"c.busy({span()}, {tag()}, {flag()})", lambda: f"c.busy({span()})",
        lambda: f"c.free({span()}, {pick([1, 30, 60, 0, True])}, {flag()})", lambda: f"c.free({span()})",
        lambda: f"c.get({ident()})", lambda: f"c.remove({ident()})", lambda: f"c.change({ident()}, start={pick([repr(t()), 'None'])}, end={pick([repr(t()), 'None'])}, tags={tags()}, tentative={flag()})",
        lambda: "c.lock()" if R.random() < .3 else "c.unlock()", lambda: "c.locked()", lambda: "c.undo()", lambda: "c.undo()",
        lambda: f"c.repeat({ident()}, {pick([1, 7, 0, 40000])}, {pick([1, 2, 0])})", lambda: "c.conflicts()",
        lambda: f"c.set_hours({pick([1, 2, 7, 8, True])}, {pick(['00:00', '09:00', '17:00', 'x'])!r}, {pick(['10:00', '17:00', '24:00', '25:00'])!r})",
        lambda: f"c.clear_hours({pick([1, 2, 7, 0])})", lambda: "c.hours()", lambda: f"c.clear({span()}, {tag()})",
        lambda: f"c.totals({span()})", lambda: "c.to_text()", lambda: "spans.from_text(c.to_text()).to_text()", lambda: "c.tags()",
        lambda: f"c.rename_tag({tag()}, {tag()})", lambda: f"g.put({tag()}, {pick(['c', 'c', '5'])})", lambda: f"g.drop({tag()})", lambda: "g.names()",
        lambda: f"g.free({span()}, {pick([1, 60])})", lambda: f"g.available({span()})",
    ])()


def spans_case():
    return ["import spans", "c = spans.Calendar()", "g = spans.Group()"] + [spans_call() for _ in range(16)]


# %% layout
def lay_line(depth):
    w = lambda: " ".join(pick(["aa","b","cccc","abcdefghijklmnopqrstuvwxyz","{p}","{q}","[^n]","[^m]","{{p}","x|y","12"] ) if R.random()<.25 else pick(["aa","bb","c","ddddd","ee"]) for _ in range(R.randint(1,6)))
    return pick([w(), w(), w(), "", "# "+w(), "## "+w(), "### "+w(), "- "+w(), "+ "+w(), "  + "+w(), "  - "+w(), "    + "+w(), ".rule",
                 ".align "+pick(["left","right","center","justify"]), ".set p "+w(), ".set q .end", ".note "+pick(["n","m","N"])+" "+w(), ".toc", ".toc 2", ".numbering on", ".numbering off", "{p} "+w(), ".bogus"] if R.random()<.97 else [".rule x", ".set 2 x", ".next", ".end"])


def lay_block(depth):
    out = []
    for _ in range(R.randint(1, 5)):
        x = R.random()
        if x < .14 and depth < 2:
            kind = pick([".box", ".box A title here", ".quote", ".quote Ada", ".columns 2", ".columns 3", ".verbatim", ".table"])
            if kind == ".verbatim":
                body = [pick([lay_line(depth), "  x = {p}   " + "y" * R.randint(0, 40), "\t.end x", ""]) for _ in range(R.randint(0, 3))]
            elif kind == ".table":
                body = [pick(["a | b", "Tea | 2.50", "x", "{p} | 1", "long cell content here | -3 | z", "|"]) for _ in range(R.randint(0, 3))]
            else:
                body = lay_block(depth + 1)
                if kind.startswith(".columns") and R.random() < .6:
                    body += [".next"] + lay_block(depth + 1)
            out += [kind, *body] + ([".end"] if R.random() < .96 else [])
        else:
            out.append(lay_line(depth))
    return out


def layout_case():
    args = [pick(["render"] * 9 + ["outline"])]
    if R.random() < .7:
        args += ["--width", str(pick([20, 24, 30, 40, 60]))]
    if R.random() < .2:
        args += ["--page", str(pick([10, 12]))]
    head = [".set p " + pick(["v", "Super Tool"]), ".note n some text", ".note m other"] if R.random() < .7 else []
    return [{"args": args, "stdin": "\n".join(head + lay_block(0) + lay_block(0)) + "\n"}]


# %% notes
def note_line():
    name = pick(["salt", "Salt", "olive  oil", "Olive Oil", "egg", "flour", "milk"])
    amt = pick(["", "", ": 1", ": 3", ": 1/3", ": 200 g", ": 1 kg", ": 1 1/2 l", ": 0.001 ml", ": 900 ml", ": 2 cup"])
    return pick([f"- {name}{amt}", f"- {name}{amt}", f"- {name}{amt} ?", f"- @{pick(['A','b','C'])}: {pick([1,2,3])}", f"> mix {{{name}}} and {{{pick(['A','salt'])}}}",
                 "> plain", f"serves: {pick([1,2,4])}", f"time: {pick(['5 min','1 h 90 min','2 h'])}", f"tags: {pick(['q','Q, for  x','x'])}"]
                + ([f"+ {name}{amt}", "- x:", "junk", "serves: 0", "- @Z: 1", "- @A: 1 g", "# A"] if R.random() < .15 else []))


def notes_case():
    text = [f"+ {pick(['salt','Egg','flour: 100 g','flour: 0.5 kg','milk: 2 l','olive oil: 1'])}" for _ in range(R.choice([0, 0, 1, 2]))]
    for title in R.sample(["A", "b", "C", "Apple  cake"], R.randint(1, 3)):
        text.append("# " + title)
        if R.random() < .8:
            text.append(f"serves: {pick([1,2,3,4])}")
        text += [note_line() for _ in range(R.randint(0, 4))]
    args = pick([["check"], ["titles"], ["show"], ["names"], ["buy"], ["buy", "--all"], ["scale", str(pick([1, 3, 6]))], ["time"], ["json"], ["tags"],
                 ["tagged", pick(["q", "FOR x", ""])], ["stock"], ["plan", pick(["A=2", "apple cake=3", "a=1"]), pick(["b=1", "C=2", "A=1", "Zed=1", "x"])], ["plan", "A=2"]])
    if R.random() < .2:
        i = R.randint(0, len(args))
        args = args[:i] + ["--only", pick(["a", "B", "apple cake", "no"])] + args[i:]
    return [{"args": args, "stdin": "\n".join(text) + "\n"}]


# %% query
def table_text(name, cols):
    rows = [", ".join(pick(["1", "2", "2.005", "007", "a", "A", "", '"x,y"', '"12"', "0"]) for _ in cols) for _ in range(R.randint(0, 4))]
    return "\n".join([f"table {name}", ", ".join(cols), *[r if r.strip(", ") else "1" + r for r in rows], "end"])


def col():
    return pick(["a", "b", "B", "c", "a", "b", "z"])


def val():
    return pick([col(), col(), "1", "0", "2.005", '"a"', '""', "$v", "$W"])


def calc():
    return pick([val(), f"{val()} {pick('+-*/&')} {val()}", f"({val()} + {val()}) * {val()}", f"upper({val()})", f"length({calc() if R.random()<.2 else val()})", f"lower({val()} & {val()})"])


def cond():
    return pick([f"{val()} {pick(['=','!=','<','>='])} {val()}", f"{val()} is missing", f"{val()} is not missing", f"not {val()} = {val()}", f"{val()} = {val()} or {calc()} > {val()} and {val()} < 2"])


def agg():
    return pick(["count()", f"sum({col()})", f"average({col()})", f"min({col()})", f"max({col()})"])


def stage():
    return pick([f"select {col()}, {col()}", f"where {cond()}", f"sort {col()}{pick(['', ' desc'])}, {col()}", f"rename {col()} as {pick(['a','d','C'])}",
                 f"let {pick(['d','e','A'])} = {calc()}", f"group {col()}: {agg()} as n, {agg()} as {pick(['m','N', 'a'])}", f"join u on {col()} = {pick(['a','d','q'])}",
                 f"{pick(['first','last'])} {pick([0,1,2])}{pick(['', ' by a', ' by b'])}", f"pivot {col()}: {agg()}", f"append {pick(['u','t','s','Q'])}"])


def query_case():
    text = [table_text("t", ["a", "b", "c"]), table_text("u", pick([["a", "d"], ["D", "e"], ["B", "f"]]))]
    for _ in range(3):
        q = "from " + pick(["t", "t", "u", "s", "T"]) + "".join(" | " + stage() for _ in range(R.randint(1, 3)))
        if R.random() < .2:
            q += " | save " + pick(["s", "t", "u"])
        text.append(q)
    args = ["--set", "v=" + pick(["", "1", "a", "2.005", "x,y"])] if R.random() < .7 else []
    return [{"args": args, "stdin": "\n".join(text) + "\n"}]


# %% shifts
def shifts_case():
    jobs = ["a", "B", "c", "d"]
    lines = []
    workers = R.random() < .4
    for j in jobs[:R.randint(0, 4)]:
        words = [j, pick(["5", "30", "1h", "90m", "1h30m", "7"])]
        words += R.sample(["a", "b", "C", "prio=8", "after=1h", "due=20", "needs=weld", "on=bob", "on=1", "on=2", "prio=0"], pick([0, 0, 1, 2]))
        lines.append(" ".join(words) + pick(["", "", " # x"]))
    if workers:
        lines += ["@worker Anna", "@worker Bob weld"][:R.randint(1, 2)]
    for _ in range(pick([0, 0, 1, 2])):
        lines.append(f"@pause {pick([0, 10, 40, 100])} {pick([5, 30])}")
    if R.random() < .08:
        lines.append(pick(["x", "a 5", "@rest 1", "e 5 nope", "f 0", "@pause", "g 5 prio=x prio=2"]))
    R.shuffle(lines)
    cmd = pick(["plan", "plan", "summary", "critical", "why", "chart"])
    args = [cmd] + ([pick(["a", "b", "D", "zz"])] if cmd == "why" else [])
    for opt, values in (("--workers", ["1", "2", "3", "0"]), ("--clock", ["23:30", "00:00"]), ("--step", ["10", "1h", "7", "0"])):
        if R.random() < .3:
            args += [opt, pick(values)]
    return [{"args": args, "stdin": "\n".join(lines) + "\n"}]


# %% running
CASE = {"stock": stock_case, "spans": spans_case, "layout": layout_case, "notes": notes_case, "query": query_case, "shifts": shifts_case}


def first_difference(kind, program, case, want):
    try:
        found = kind(program, case, 20)
    except subprocess.TimeoutExpired:
        found = ["timeout"]
    for i, w in enumerate(want):
        if i >= len(found) or not h.same(w, found[i]):
            return i, w, found[i] if i < len(found) else found[-1:]
    return None


def signature(project, case, difference):
    i, want, found = difference
    if project == "stock":
        head = case[i]["do"]
    elif project == "spans":
        head = case[i].split("(")[0]
    elif project == "query":
        head = "query"
        want_lines, found_lines = str(want.get("out")).split("\n"), str(found.get("out") if isinstance(found, dict) else found).split("\n")
        first = next((k for k, (a, b) in enumerate(zip(want_lines, found_lines)) if a != b), None)
        if first is not None:
            clean = lambda x: __import__("re").sub(r"line \d+", "line", x).split(":")[0:2]
            return f"query: {clean(want_lines[first])[-1][:30]} / {clean(found_lines[first])[-1][:30]}"
    else:
        args = [a for a in case[i]["args"]]
        head = next((a for a in args if not a.startswith("--")), "") + (" --only" if "--only" in args else "") + (" --page" if "--page" in args else "")
    def shape(x):
        if isinstance(x, dict):
            return str(x.get("error") or x.get("raises") or sorted(x))
        return type(x).__name__
    return f"{head}: {shape(want)} / {shape(found)}"


def main():
    project, count = sys.argv[2], int(sys.argv[3])
    kind = h.KINDS[json.loads((B / "projects" / project / "project.json").read_text())["kind"]]
    reference = tempfile.mkdtemp(); shutil.copytree(B / "reference" / project, reference, dirs_exist_ok=True)
    cases = [CASE[project]() for _ in range(count)]
    wants = list(ThreadPoolExecutor(8).map(lambda c: kind(Path(reference), c, 20), cases))
    kept = {}
    for program in sorted(B.glob(f"results/round-*/{project}-*/program")):
        run = program.parent.name
        copy = tempfile.mkdtemp(); shutil.copytree(program, copy, dirs_exist_ok=True)
        found = list(ThreadPoolExecutor(8).map(lambda a: first_difference(kind, Path(copy), *a), zip(cases, wants)))
        kinds = collections.Counter()
        for case, d in zip(cases, found):
            if d:
                s = signature(project, case, d); kinds[s] += 1
                entry = kept.setdefault(s + ("  [in N]" if "-N-" in run else ""), {"runs": set(), "example": None})
                entry["runs"].add(run)
                if entry["example"] is None or d[0] < entry["example"][0]:
                    entry["example"] = (d[0], case[:d[0] + 1], d[1], d[2], run)
        print(run, "differing inputs:", sum(d is not None for d in found), "of", count, flush=True)
    out = {s: {"runs": sorted(e["runs"]), "calls": e["example"][1], "reference": e["example"][2], "found": e["example"][3], "from": e["example"][4]} for s, e in sorted(kept.items())}
    Path(__file__).with_name(f"fuzz-{project}.json").write_text(json.dumps(out, indent=1))
    for s, e in out.items():
        print(f"  [{' '.join(e['runs'])}] {s}")


main()
