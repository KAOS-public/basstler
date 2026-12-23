"""Writes tests.jsonl. In calls @09:30 is the quoted time on 2024-05-02 (a Thursday), @3/09:30 the one on 2024-05-03;
~ does the same without quotes. In answers "@09:30" and "~09:30" are the time, "!X" is the exception X."""
import json, re
TESTS = []
TIME = r"(?:(\d+)/)?(\d\d:\d\d)"
def when(m): return f"2024-05-{int(m[1] or 2):02d} {m[2]}"
def call(s): return re.sub("~" + TIME, when, re.sub("@" + TIME, lambda m: '"' + when(m) + '"', s))
def answer(v):
    if isinstance(v, str):
        return {"raises": v[1:]} if v.startswith("!") else re.sub("[@~]" + TIME, when, v)
    if isinstance(v, (list, tuple)): return [answer(x) for x in v]
    if isinstance(v, dict): return {k: answer(x) for k, x in v.items()}
    return v
def t(name, since, rule, *pairs, until=None):
    assert len(pairs) % 2 == 0, name
    calls, expect = [call(c) for c in pairs[::2]], [answer(e) for e in pairs[1::2]]
    assert 1 <= len(calls) <= 12, (name, len(calls))
    row = {"name": name, "since": since, "rule": rule, "calls": calls, "expect": expect}
    if until: row["until"] = until
    TESTS.append(row)
N = None
NEW = "import spans; c = spans.Calendar()"
GROUP = "import spans; g = spans.Group(); a = spans.Calendar(); b = spans.Calendar()"
SPANS = '[[e["id"], e["start"], e["end"]] for e in c.entries()]'
IDS = '[e["id"] for e in c.entries()]'
TAGS = '[[e["id"], e["tags"]] for e in c.entries()]'

# ---- 1
t("ids count from 1 and calendars are independent", 1, 1, NEW, N, "d = spans.Calendar()", N,
  "c.add(@09:00, @10:00)", 1, "c.add(@09:00, @10:00)", 2, "d.add(@09:00, @10:00)", 1, "len(c.entries())", 2, "len(d.entries())", 1)
t("entries are sorted by start then end then id", 1, 1, NEW, N, "c.entries()", [],
  "c.add(@11:00, @12:00)", 1, "c.add(@09:00, @11:00)", 2, "c.add(@09:00, @10:00)", 3, "c.add(@09:00, @11:00)", 4,
  SPANS, [[3, "@09:00", "@10:00"], [2, "@09:00", "@11:00"], [4, "@09:00", "@11:00"], [1, "@11:00", "@12:00"]])
t("entry dict has id start and end only", 1, 1, NEW, N, "c.add(@09:30, @10:00)", 1,
  "c.entries()", [{"id": 1, "start": "@09:30", "end": "@10:00"}], until=4)
t("times of another form raise BadTime", 1, 1, NEW, N,
  'c.add("2024-5-02 09:30", @10:00)', "!BadTime", 'c.add("2024-05-02T09:30", @10:00)', "!BadTime",
  'c.add("2024-05-02 9:30", @10:00)', "!BadTime", 'c.add("2024-05-02 09:30:00", @10:00)', "!BadTime",
  'c.add(" 2024-05-02 09:30", @10:00)', "!BadTime", 'c.add(@09:30, "2024-05-02 10:00\\n")', "!BadTime",
  'c.add("2024-05-02", @10:00)', "!BadTime", 'c.add("", @10:00)', "!BadTime",
  'c.add("\\u0662\\u0660\\u0662\\u0664-05-02 09:30", @10:00)', "!BadTime", "c.entries()", [])
t("dates that do not exist or are out of range raise BadTime", 1, 1, NEW, N,
  'c.add("2023-02-29 09:00", @10:00)', "!BadTime", 'c.add("2024-04-31 09:00", @10:00)', "!BadTime",
  'c.add("2024-00-10 09:00", @10:00)', "!BadTime", 'c.add("1999-12-31 23:59", @10:00)', "!BadTime",
  'c.add(@09:00, "2100-01-01 00:00")', "!BadTime", "c.add(@09:00, @24:00)", "!BadTime", "c.add(@09:00, @09:60)", "!BadTime",
  'c.add("2000-01-01 00:00", "2099-12-31 23:59")', 1, 'c.add("2024-02-29 00:00", "2024-02-29 00:01")', 2)
t("a time that is no string raises BadTime", 1, 1, NEW, N, "c.add(None, @10:00)", "!BadTime", "c.add(@09:00, 1000)", "!BadTime",
  "c.add([@09:00], @10:00)", "!BadTime", "c.add(b'2024-05-02 09:00', @10:00)", "!BadTime")
t("start not before end raises BadSpan", 1, 1, NEW, N, "c.add(@10:00, @10:00)", "!BadSpan", "c.add(@10:00, @09:59)", "!BadSpan",
  "c.add(@3/00:00, @23:59)", "!BadSpan", "c.add(@23:59, @3/00:00)", 1)
t("first error classes derive directly from SpansError", 1, 1, "import spans", N, "spans.SpansError.__bases__ == (Exception,)", True,
  "spans.BadTime.__bases__ == (spans.SpansError,)", True, "spans.BadSpan.__bases__ == (spans.SpansError,)", True)

# ---- 2
t("busy joins touching entries and cuts at both ends", 2, 2, NEW, N, "c.add(@09:00, @10:00)", 1, "c.add(@10:00, @11:00)", 2,
  "c.add(@13:00, @15:00)", 3, "c.busy(@09:30, @14:00)", [["@09:30", "@11:00"], ["@13:00", "@14:00"]])
t("busy joins nested and overlapping entries", 2, 2, NEW, N, "c.add(@09:00, @12:00)", 1, "c.add(@09:30, @10:00)", 2,
  "c.add(@11:30, @13:00)", 3, "c.add(@13:01, @14:00)", 4, "c.busy(@00:00, @3/00:00)", [["@09:00", "@13:00"], ["@13:01", "@14:00"]])
t("busy ignores entries that only touch the asked time", 2, 2, NEW, N, "c.busy(@09:00, @10:00)", [], "c.add(@08:00, @09:00)", 1,
  "c.add(@10:00, @11:00)", 2, "c.busy(@09:00, @10:00)", [], "c.add(@1/00:00, @4/00:00)", 3, "c.busy(@09:00, @10:00)", [["@09:00", "@10:00"]])
t("busy checks its times", 2, 1, NEW, N, 'c.busy("2024-05-02", @10:00)', "!BadTime", "c.busy(@10:00, None)", "!BadTime",
  "c.busy(@10:00, @10:00)", "!BadSpan", "c.busy(@11:00, @10:00)", "!BadSpan")

# ---- 3
t("a failed add uses up no id and stores nothing", 3, 3, NEW, N, "c.add(@09:00, @10:00)", 1, "c.add(@10:00, @09:00)", "!BadSpan",
  'c.add(@10:00, "x")', "!BadTime", "c.add(@11:00, @12:00)", 2, SPANS, [[1, "@09:00", "@10:00"], [2, "@11:00", "@12:00"]])
t("BadValue is a direct subclass of SpansError", 3, 1, "import spans", N, "spans.BadValue.__bases__ == (spans.SpansError,)", True)

# ---- 4
t("get and remove return the entry", 4, 4, NEW, N, "c.add(@09:00, @10:00)", 1, "c.add(@10:00, @11:00)", 2,
  "c.get(2)", {"id": 2, "start": "@10:00", "end": "@11:00"}, "c.remove(1)", {"id": 1, "start": "@09:00", "end": "@10:00"},
  "c.entries()", [{"id": 2, "start": "@10:00", "end": "@11:00"}], until=4)
t("removed ids are unknown and never given again", 4, 4, NEW, N, "c.add(@09:00, @10:00)", 1, "c.add(@10:00, @11:00)", 2,
  'c.remove(2)["id"]', 2, "c.get(2)", "!NotFound", "c.remove(2)", "!NotFound", "c.add(@09:00, @10:00)", 3, IDS, [1, 3])
t("ids never given raise NotFound", 4, 4, NEW, N, "c.get(1)", "!NotFound", "c.add(@09:00, @10:00)", 1, "c.get(0)", "!NotFound",
  "c.get(-1)", "!NotFound", "c.remove(0)", "!NotFound", "c.remove(-1)", "!NotFound", "c.get(2)", "!NotFound", IDS, [1])
t("an id that is no integer raises BadValue", 4, 3, NEW, N, "c.add(@09:00, @10:00)", 1, "c.get(True)", "!BadValue",
  "c.get(1.0)", "!BadValue", 'c.get("1")', "!BadValue", "c.get(None)", "!BadValue", "c.remove(True)", "!BadValue",
  "c.remove(1.0)", "!BadValue", "c.remove([1])", "!BadValue", IDS, [1])
t("NotFound is a direct subclass of SpansError", 4, 1, "import spans", N, "spans.NotFound.__bases__ == (spans.SpansError,)", True)

# ---- 5
t("entry dict has a title", 5, 5, NEW, N, 'c.add(@09:00, @10:00, "Tea")', 1, "c.add(@10:00, @11:00)", 2,
  "c.entries()", [{"id": 1, "start": "@09:00", "end": "@10:00", "title": "Tea"}, {"id": 2, "start": "@10:00", "end": "@11:00", "title": ""}],
  'c.change(2, title="x")', {"id": 2, "start": "@10:00", "end": "@11:00", "title": "x"}, until=7)
t("titles are kept exactly", 5, 5, NEW, N, 'c.add(@09:00, @10:00, "  Tea\\n\\t")', 1, 'c.get(1)["title"]', "  Tea\n\t",
  'c.change(1, title="")["title"]', "", 'c.change(1, title="\\u00c9 | \\\\")["title"]', "\u00c9 | \\", 'c.change(1)["title"]', "\u00c9 | \\")
t("change of one time must fit the stored other one", 5, 5, NEW, N, "c.add(@09:00, @10:00)", 1, "c.change(1, start=@10:00)", "!BadSpan",
  "c.change(1, end=@09:00)", "!BadSpan", 'c.change(1, end=@11:00)["end"]', "@11:00", 'c.change(1, start=@10:00)["start"]', "@10:00",
  'c.change(1, @3/08:00, @3/09:00)["start"]', "@3/08:00", SPANS, [[1, "@3/08:00", "@3/09:00"]])
t("change moves the entry in the sorted list", 5, 1, NEW, N, "c.add(@09:00, @10:00)", 1, "c.add(@10:00, @11:00)", 2,
  'c.change(1, @12:00, @13:00)["id"]', 1, IDS, [2, 1], "c.busy(@00:00, @23:00)", [["@10:00", "@11:00"], ["@12:00", "@13:00"]])
t("title of the wrong type raises BadValue", 5, 3, NEW, N, "c.add(@09:00, @10:00, None)", "!BadValue", "c.add(@09:00, @10:00, 5)", "!BadValue",
  "c.add(@09:00, @10:00)", 1, "c.change(1, title=5)", "!BadValue", 'c.change(1, title=["x"])', "!BadValue", 'c.get(1)["title"]', "")
t("add checks each argument before comparing times", 5, 3, NEW, N, "c.add(@10:00, @09:00, None)", "!BadValue", 'c.add(@10:00, "x", None)', "!BadTime")
t("change reports errors in the fixed order", 5, 3, NEW, N, "c.add(@09:00, @10:00)", 1, 'c.change(9, start="x")', "!BadTime",
  "c.change(9, @10:00, @09:00)", "!BadSpan", "c.change(9, @10:00, @09:00, 5)", "!BadValue", 'c.change("9", "x")', "!BadValue",
  'c.change(9, "x", @09:00, 5)', "!BadTime", "c.change(9, start=@10:00)", "!NotFound", "c.change(9)", "!NotFound", "c.change(True)", "!BadValue",
  "c.change(1, start=@10:00, title=5)", "!BadValue")
t("a failed change changes no part", 5, 3, NEW, N, 'c.add(@09:00, @10:00, "a")', 1, 'c.change(1, start=@11:00, title="b")', "!BadSpan",
  'c.change(1, start=@08:00, title=7)', "!BadValue", SPANS, [[1, "@09:00", "@10:00"]], 'c.get(1)["title"]', "a")
t("change checks its times", 5, 1, NEW, N, "c.add(@09:00, @10:00)", 1, "c.change(1, start=900)", "!BadTime", 'c.change(1, end="10:30")', "!BadTime",
  "c.change(1, end=False)", "!BadTime", "c.change(1, @10:00, @10:00)", "!BadSpan")

# ---- 6
t("free leaves out stretches shorter than minutes", 6, 6, NEW, N, "c.add(@09:00, @10:00)", 1,
  "c.free(@08:45, @12:00, 30)", [["@10:00", "@12:00"]], "c.free(@08:45, @12:00, 15)", [["@08:45", "@09:00"], ["@10:00", "@12:00"]],
  "c.free(@08:45, @12:00, 16)", [["@10:00", "@12:00"]], "c.free(@08:45, @12:00, 120)", [["@10:00", "@12:00"]], "c.free(@08:45, @12:00, 121)", [],
  "c.free(@08:59, @10:01)", [["@08:59", "@09:00"], ["@10:00", "@10:01"]], "c.free(@09:00, @10:00)", [])
t("an empty calendar is free unless the time is too short", 6, 6, NEW, N, "c.free(@09:00, @10:00)", [["@09:00", "@10:00"]],
  "c.free(@09:00, @10:00, 60)", [["@09:00", "@10:00"]], "c.free(@09:00, @10:00, 61)", [], "c.free(@09:00, @10:00, 10**15)", [],
  "c.free(@09:00, @4/10:00, 2940)", [["@09:00", "@4/10:00"]])
t("free between overlapping and touching entries", 6, 6, NEW, N, "c.add(@09:00, @12:00)", 1, "c.add(@10:00, @11:00)", 2,
  "c.add(@12:00, @13:00)", 3, "c.add(@14:00, @15:00)", 4, "c.free(@08:00, @14:30)", [["@08:00", "@09:00"], ["@13:00", "@14:00"]])
t("minutes must be an integer of at least 1", 6, 3, NEW, N, "c.free(@09:00, @10:00, 0)", "!BadValue", "c.free(@09:00, @10:00, -5)", "!BadValue",
  "c.free(@09:00, @10:00, True)", "!BadValue", "c.free(@09:00, @10:00, 2.0)", "!BadValue", 'c.free(@09:00, @10:00, "5")', "!BadValue",
  "c.free(@09:00, @10:00, None)", "!BadValue")
t("free reports a bad argument before a bad span", 6, 3, NEW, N, "c.free(@10:00, @09:00, 0)", "!BadValue", 'c.free("x", @09:00, 0)', "!BadTime",
  "c.free(@10:00, @09:00, 5)", "!BadSpan", 'c.free(@10:00, "x", 0)', "!BadTime", "c.free(@10:00, @10:00)", "!BadSpan")

# ---- 7
t("changing returned entries changes nothing in the calendar", 7, 7, NEW, N, 'c.add(@09:00, @10:00, "a")', 1, "x = c.entries()", N,
  'x[0]["title"] = "b"; x.append(5)', N, 'c.get(1)["title"]', "a", 'c.get(1).update(title="b", start="q")', N,
  'c.change(1).update(title="b")', N, 'c.get(1)["title"]', "a", SPANS, [[1, "@09:00", "@10:00"]])
t("changing returned pairs changes nothing in the calendar", 7, 7, NEW, N, "c.add(@09:00, @10:00)", 1,
  'x = c.busy(@08:00, @11:00); x[0][0] = "q"; x.clear()', N, "c.busy(@08:00, @11:00)", [["@09:00", "@10:00"]],
  'x = c.free(@08:00, @11:00); x[0][1] = "q"; x.pop()', N, "c.free(@08:00, @11:00)", [["@08:00", "@09:00"], ["@10:00", "@11:00"]])

# ---- 8
t("entry dict has tags", 8, 8, NEW, N, 'c.add(@09:00, @10:00, "T", [" Work", "work", "Home"])', 1, "c.add(@10:00, @11:00)", 2,
  "c.get(1)", {"id": 1, "start": "@09:00", "end": "@10:00", "title": "T", "tags": ["home", "work"]},
  "c.remove(2)", {"id": 2, "start": "@10:00", "end": "@11:00", "title": "", "tags": []}, until=8)
t("tags are cleaned and count once", 8, 8, NEW, N, 'c.add(@09:00, @10:00, tags=(" Work", "work", "Home  "))', 1, 'c.get(1)["tags"]', ["home", "work"],
  'c.add(@09:00, @10:00, tags=["A" * 20, "  " + "b" * 20 + "  ", "-"])', 2, 'c.get(2)["tags"]', ["-", "a" * 20, "b" * 20])
t("change keeps or replaces all tags", 8, 8, NEW, N, 'c.add(@09:00, @10:00, "", ["a", "b"])', 1, 'c.change(1, title="x")["tags"]', ["a", "b"],
  'c.change(1, tags=["C", "b"])["tags"]', ["b", "c"], 'c.change(1, None, None, None, None)["tags"]', ["b", "c"], 'c.change(1, tags=())["tags"]', [])
t("texts that are no names raise BadName", 8, 8, NEW, N, 'c.add(@09:00, @10:00, tags=[""])', "!BadName", 'c.add(@09:00, @10:00, tags=["   "])', "!BadName",
  'c.add(@09:00, @10:00, tags=["a" * 21])', "!BadName", 'c.add(@09:00, @10:00, tags=["a b"])', "!BadName", 'c.add(@09:00, @10:00, tags=["a_b"])', "!BadName",
  'c.add(@09:00, @10:00, tags=["work\\n"])', "!BadName", 'c.add(@09:00, @10:00, tags=["\\twork"])', "!BadName", 'c.add(@09:00, @10:00, tags=["caf\\u00e9"])', "!BadName",
  'c.add(@09:00, @10:00, tags=["ok", 5])', "!BadName", 'c.add(@09:00, @10:00, tags=[None])', "!BadName", "c.entries()", [])
t("letters and digits outside ASCII are not allowed in names", 8, 8, NEW, N, 'c.add(@09:00, @10:00, tags=["\\u212a"])', "!BadName",
  'c.add(@09:00, @10:00, tags=["\\u0663"])', "!BadName", 'c.add(@09:00, @10:00, tags=["\\u00a0work"])', "!BadName", 'c.entries("\\u212a")', "!BadName")
t("entries and busy look only at one tag", 8, 8, NEW, N, 'c.add(@11:00, @12:00, tags=["a"])', 1, 'c.add(@09:00, @10:00, tags=["a", "b"])', 2,
  "c.add(@10:00, @11:00)", 3, '[e["id"] for e in c.entries("A ")]', [2, 1], '[e["id"] for e in c.entries(tag="b")]', [2], '[e["id"] for e in c.entries(None)]', [2, 3, 1],
  'c.entries("zzz")', [], 'c.busy(@08:00, @13:00, " A")', [["@09:00", "@10:00"], ["@11:00", "@12:00"]], 'c.busy(@08:00, @13:00, tag="zzz")', [],
  "c.busy(@08:00, @13:00)", [["@09:00", "@12:00"]])
t("the tag argument of entries and busy is a name", 8, 8, NEW, N, 'c.entries("")', "!BadName", "c.entries(5)", "!BadName", 'c.entries("a b")', "!BadName",
  'c.busy(@09:00, @10:00, "")', "!BadName", "c.busy(@09:00, @10:00, 0)", "!BadName")
t("tags that are no list or tuple raise BadValue", 8, 3, NEW, N, 'c.add(@09:00, @10:00, tags="work")', "!BadValue", "c.add(@09:00, @10:00, tags=None)", "!BadValue",
  'c.add(@09:00, @10:00, tags={"work"})', "!BadValue", "c.add(@09:00, @10:00)", 1, 'c.change(1, tags="work")', "!BadValue", "c.change(1, tags=5)", "!BadValue", 'c.get(1)["tags"]', [])
t("bad tags are reported in argument order", 8, 3, NEW, N, 'c.add(@10:00, @09:00, tags=["!"])', "!BadName", 'c.add(@09:00, @10:00, None, ["!"])', "!BadValue",
  'c.add("x", @10:00, "", ["!"])', "!BadTime", 'c.change(9, tags=["!"])', "!BadName", 'c.change(9, @10:00, @09:00, None, ["!"])', "!BadName",
  'c.change(9, @10:00, @09:00, 5, ["!"])', "!BadValue", 'c.busy(@10:00, @09:00, "!")', "!BadName", 'c.busy(@10:00, "x", "!")', "!BadTime")
t("a change with a bad tag changes nothing", 8, 3, NEW, N, 'c.add(@09:00, @10:00, "a", ["x"])', 1, 'c.change(1, @11:00, @12:00, "b", ["y", "!"])', "!BadName",
  SPANS, [[1, "@09:00", "@10:00"]], 'c.get(1)["title"]', "a", 'c.get(1)["tags"]', ["x"])
t("tags are sorted by code points", 8, 7, NEW, N, 'c.add(@09:00, @10:00, tags=["b", "a1", "a-b", "Z", "10", "9", "-x", "a"])', 1,
  'c.get(1)["tags"]', ["-x", "10", "9", "a", "a-b", "a1", "b", "z"], 'c.change(1, tags=["c", "B", "a"])["tags"]', ["a", "b", "c"], 'c.entries("b")[0]["tags"]', ["a", "b", "c"])
t("tag lists given or returned are not shared", 8, 7, NEW, N, 'x = ["a"]', N, "c.add(@09:00, @10:00, tags=x)", 1, 'x.append("b")', N, 'c.get(1)["tags"]', ["a"],
  'c.get(1)["tags"].append("q"); c.entries()[0]["tags"].clear()', N, 'c.get(1)["tags"]', ["a"], 'c.change(1, tags=x)["tags"].append("q")', N, "x.clear()", N,
  'c.get(1)["tags"]', ["a", "b"], 'len(c.entries("q"))', 0)
t("BadName is a direct subclass of SpansError", 8, 1, "import spans", N, "spans.BadName.__bases__ == (spans.SpansError,)", True)

# ---- 9
t("entry dict has the key tentative", 9, 9, NEW, N, 'c.add(@09:00, @10:00, "T", ["a"], True)', 1, "c.add(@10:00, @11:00)", 2,
  "c.entries()", [{"id": 1, "start": "@09:00", "end": "@10:00", "title": "T", "tags": ["a"], "tentative": True},
                  {"id": 2, "start": "@10:00", "end": "@11:00", "title": "", "tags": [], "tentative": False}],
  "c.get(1)", {"id": 1, "start": "@09:00", "end": "@10:00", "title": "T", "tags": ["a"], "tentative": True},
  "c.remove(2)", {"id": 2, "start": "@10:00", "end": "@11:00", "title": "", "tags": [], "tentative": False})
t("change keeps or sets tentative", 9, 9, NEW, N, "c.add(@09:00, @10:00, tentative=True)", 1, 'c.change(1, title="x")["tentative"]', True,
  'c.change(1, tentative=False)["tentative"]', False, 'c.change(1, tentative=None)["tentative"]', False,
  'c.change(1, None, None, None, None, True)', {"id": 1, "start": "@09:00", "end": "@10:00", "title": "x", "tags": [], "tentative": True})
t("tentative entries do not count for busy and free", 9, 9, NEW, N, 'c.add(@09:00, @11:00, tags=["a"], tentative=True)', 1, "c.busy(@08:00, @12:00)", [],
  "c.free(@08:00, @12:00)", [["@08:00", "@12:00"]], "c.add(@10:00, @10:30)", 2, "c.busy(@08:00, @12:00)", [["@10:00", "@10:30"]],
  "c.free(@08:00, @12:00)", [["@08:00", "@10:00"], ["@10:30", "@12:00"]], 'c.busy(@08:00, @12:00, "a")', [],
  'c.change(1, tentative=False)["id"]', 1, "c.busy(@08:00, @12:00)", [["@09:00", "@11:00"]], until=14)
t("tentative must be True or False", 9, 3, NEW, N, "c.add(@09:00, @10:00, tentative=None)", "!BadValue", "c.add(@09:00, @10:00, tentative=1)", "!BadValue",
  'c.add(@09:00, @10:00, tentative="yes")', "!BadValue", "c.add(@09:00, @10:00)", 1, "c.change(1, tentative=0)", "!BadValue", 'c.change(1, title="b", tentative=1)', "!BadValue",
  'c.get(1)["title"]', "", 'c.get(1)["tentative"]', False)
t("a bad tentative value is reported in argument order", 9, 3, NEW, N, "c.add(@10:00, @09:00, tentative=1)", "!BadValue",
  'c.add(@10:00, @09:00, "", ["!"], 1)', "!BadName", "c.change(9, tentative=1)", "!BadValue", "c.change(9, tentative=True)", "!NotFound")

# ---- 10
t("lock and unlock work in every state", 10, 10, NEW, N, "c.locked()", False, "c.unlock()", N, "c.locked()", False, "c.lock()", N, "c.lock()", N, "c.locked()", True,
  "c.unlock()", N, "c.locked()", False, "c.add(@09:00, @10:00)", 1)
t("locked add change and remove raise Locked before any other check", 10, 10, NEW, N, "c.add(@09:00, @10:00)", 1, "c.lock()", N, 'c.remove("x")', "!Locked",
  "c.add(5, 6)", "!Locked", 'c.change(9, "x")', "!Locked", "c.change(1)", "!Locked", "c.remove(1)", "!Locked", "c.add(@09:00, @10:00)", "!Locked", "c.unlock()", N,
  "c.add(@11:00, @12:00)", 2, IDS, [1, 2])
t("a locked calendar can be read", 10, 10, NEW, N, "c.add(@09:00, @10:00)", 1, "c.lock()", N, IDS, [1], 'c.get(1)["id"]', 1, "c.get(5)", "!NotFound",
  "c.busy(@08:00, @11:00)", [["@09:00", "@10:00"]], "c.free(@08:00, @10:00)", [["@08:00", "@09:00"]], 'c.entries("!")', "!BadName")
t("a lock holds for one calendar only", 10, 1, NEW, N, "d = spans.Calendar()", N, "c.lock()", N, "d.locked()", False, "d.add(@09:00, @10:00)", 1)
t("Locked is a direct subclass of SpansError", 10, 1, "import spans", N, "spans.Locked.__bases__ == (spans.SpansError,)", True)

# ---- 11
t("undo takes back add change and remove in turn", 11, 11, NEW, N, 'c.add(@09:00, @10:00, "a", ["t"], True)', 1, 'c.change(1, @11:00, @12:00, "b", [], False)["id"]', 1,
  'c.remove(1)["id"]', 1, "c.undo()", True, 'c.get(1)["title"]', "b", "c.undo()", True,
  "c.get(1)", {"id": 1, "start": "@09:00", "end": "@10:00", "title": "a", "tags": ["t"], "tentative": True}, "c.undo()", True, "c.entries()", [], "c.undo()", False)
t("ids of undone adds are not given again", 11, 11, NEW, N, "c.undo()", False, "c.add(@09:00, @10:00)", 1, "c.undo()", True, "c.add(@09:00, @10:00)", 2, "c.undo()", True,
  "c.undo()", False, "c.add(@09:00, @10:00)", 3, IDS, [3])
t("failed calls and changes without effect are no undo steps", 11, 11, NEW, N, 'c.add(@09:00, @10:00, "a", ["x", "y"])', 1, "c.add(@10:00, @09:00)", "!BadSpan",
  "c.remove(7)", "!NotFound", 'c.change(1)["id"]', 1, 'c.change(1, @09:00, @10:00, "a", ["Y", "x", "x"], False)["id"]', 1, "c.undo()", True, "c.entries()", [], "c.undo()", False)
t("lock and unlock are no undo steps", 11, 11, NEW, N, "c.add(@09:00, @10:00)", 1, "c.lock()", N, "c.unlock()", N, "c.undo()", True, "c.locked()", False, "c.entries()", [], "c.undo()", False)
t("undo has no limit", 11, 11, NEW, N, "for i in range(300): c.add(@09:00, @10:00)", N, "sum(c.undo() for i in range(300))", 300, "c.undo()", False, "c.entries()", [], "c.add(@09:00, @10:00)", 301)
t("undo on a locked calendar raises Locked", 11, 10, NEW, N, "c.lock()", N, "c.undo()", "!Locked", "c.unlock()", N, "c.add(@09:00, @10:00)", 1, "c.lock()", N,
  "c.undo()", "!Locked", IDS, [1], "c.unlock()", N, "c.undo()", True, IDS, [])
t("changing returned values does not reach what undo restores", 11, 7, NEW, N, 'c.add(@09:00, @10:00, "a", ["x"])', 1, 'c.get(1)["tags"].append("q")', N,
  'x = c.remove(1); x["title"] = "z"; x["tags"].append("q")', N, "c.undo()", True, 'c.get(1)["title"]', "a", 'c.get(1)["tags"]', ["x"])
t("undo affects only its own calendar", 11, 1, NEW, N, "d = spans.Calendar()", N, "c.add(@09:00, @10:00)", 1, "d.undo()", False, IDS, [1])

# ---- 12
t("repeat makes copies in later weeks", 12, 12, NEW, N, "c.add(@09:00, @10:00)", 1, "c.repeat(1, 7, 3)", [2, 3, 4],
  SPANS, [[1, "@09:00", "@10:00"], [2, "@9/09:00", "@9/10:00"], [3, "@16/09:00", "@16/10:00"], [4, "@23/09:00", "@23/10:00"]])
t("copies have title tags and tentative value but no link", 12, 12, NEW, N, 'c.add(@23:00, @3/01:00, "T", ["b", "a"], True)', 1, "c.repeat(1, 1, 1)", [2],
  "c.get(2)", {"id": 2, "start": "@3/23:00", "end": "@4/01:00", "title": "T", "tags": ["a", "b"], "tentative": True}, 'c.change(1, title="U", tags=[])["id"]', 1,
  'c.get(2)["title"]', "T", 'c.remove(1)["id"]', 1, 'c.get(2)["tags"]', ["a", "b"])
t("repeat crosses a leap day and the end of a month", 12, 12, NEW, N, 'c.add("2024-02-28 09:00", "2024-02-28 10:00")', 1, "c.repeat(1, 1, 2)", [2, 3],
  '[e["start"] for e in c.entries()]', ["2024-02-28 09:00", "2024-02-29 09:00", "2024-03-01 09:00"])
t("a copy after 2099 raises BadTime and no copy is made", 12, 3, NEW, N, 'c.add("2099-12-29 23:00", "2099-12-30 01:00")', 1, "c.repeat(1, 1, 2)", "!BadTime",
  "c.repeat(1, 10**12, 1)", "!BadTime", IDS, [1], "c.repeat(1, 1, 1)", [2], 'c.get(2)["end"]', "2099-12-31 01:00")
t("repeat checks its integers", 12, 3, NEW, N, "c.add(@09:00, @10:00)", 1, "c.repeat(1, 0, 1)", "!BadValue", "c.repeat(1, 1, 0)", "!BadValue", "c.repeat(1, True, 1)", "!BadValue",
  "c.repeat(1, 1, 2.0)", "!BadValue", "c.repeat(True, 1, 1)", "!BadValue", "c.repeat(9, 1, -1)", "!BadValue", "c.repeat(9, 1, 1)", "!NotFound", "c.repeat(0, 1, 1)", "!NotFound", IDS, [1])
t("a repeat is one undo step", 12, 11, NEW, N, "c.add(@09:00, @10:00)", 1, "c.repeat(1, 1, 3)", [2, 3, 4], "c.repeat(1, 0, 3)", "!BadValue", "c.undo()", True, IDS, [1],
  "c.add(@09:00, @10:00)", 5, "c.undo()", True, "c.undo()", True, "c.undo()", False)
t("repeat on a locked calendar raises Locked", 12, 10, NEW, N, "c.add(@09:00, @10:00)", 1, "c.lock()", N, "c.repeat(1, 1, 1)", "!Locked", 'c.repeat("x", 0, 0)', "!Locked", IDS, [1])
t("ids of removed entries are not given to copies", 12, 4, NEW, N, "c.add(@09:00, @10:00)", 1, "c.add(@09:00, @10:00)", 2, 'c.remove(2)["id"]', 2, "c.repeat(1, 1, 2)", [3, 4], "c.repeat(2, 1, 1)", "!NotFound")

# ---- 13
t("conflicts lists overlapping but not touching entries", 13, 13, NEW, N, "c.conflicts()", [], "c.add(@09:00, @11:00)", 1, "c.conflicts()", [], "c.add(@10:00, @12:00)", 2,
  "c.add(@11:00, @13:00)", 3, "c.conflicts()", [[1, 2], [2, 3]])
t("conflicts finds equal nested and tentative entries", 13, 13, NEW, N, "c.add(@09:00, @17:00, tentative=True)", 1, "c.add(@10:00, @11:00)", 2, "c.add(@10:00, @11:00, tentative=True)", 3,
  "c.add(@16:59, @18:00)", 4, "c.conflicts()", [[1, 2], [1, 3], [1, 4], [2, 3]])
t("conflicts are sorted by ids and not by time", 13, 7, NEW, N, "c.add(@14:00, @16:00)", 1, "c.add(@09:00, @11:00)", 2, "c.add(@10:00, @12:00)", 3, "c.add(@15:00, @17:00)", 4,
  "c.conflicts()", [[1, 4], [2, 3]], 'x = c.conflicts(); x[0].append(9); x.pop()', N, "c.conflicts()", [[1, 4], [2, 3]])
t("conflicts between copies of a long entry on a locked calendar", 13, 10, NEW, N, "c.add(@09:00, @3/10:00)", 1, "c.repeat(1, 1, 2)", [2, 3], "c.lock()", N, "c.conflicts()", [[1, 2], [2, 3]])

# ---- 14
t("hours are set replaced and cleared", 14, 14, NEW, N, "c.hours()", [], 'c.set_hours(1, "09:00", "17:00")', N, "c.hours()", [[1, "09:00", "17:00"]], 'c.set_hours(1, "00:00", "24:00")', N,
  "c.hours()", [[1, "00:00", "24:00"]], "c.clear_hours(2)", N, "c.clear_hours(1)", N, "c.hours()", [], "c.clear_hours(1)", N)
t("free is limited to working hours", 14, 14, NEW, N, "c.add(@10:00, @11:00)", 1, 'c.set_hours(4, "09:00", "17:00")', N, "c.free(@08:00, @4/12:00)", [["@09:00", "@10:00"], ["@11:00", "@17:00"]],
  "c.free(@16:30, @20:00, 31)", [], "c.free(@16:30, @20:00, 30)", [["@16:30", "@17:00"]], "c.free(@3/08:00, @3/12:00)", [], "c.busy(@08:00, @3/12:00)", [["@10:00", "@11:00"]],
  "c.clear_hours(4)", N, "c.free(@08:00, @3/12:00)", [["@08:00", "@10:00"], ["@11:00", "@3/12:00"]])
t("free time continues across midnight", 14, 14, NEW, N, 'c.set_hours(4, "20:00", "24:00")', N, 'c.set_hours(5, "00:00", "03:00")', N, "c.free(@18:00, @3/12:00, 420)", [["@20:00", "@3/03:00"]],
  "c.free(@18:00, @3/12:00, 421)", [], 'c.set_hours(5, "00:01", "03:00")', N, "c.free(@18:00, @3/12:00)", [["@20:00", "@3/00:00"], ["@3/00:01", "@3/03:00"]])
t("the week runs from Monday 1 to Sunday 7", 14, 14, NEW, N, 'c.set_hours(7, "22:00", "24:00")', N, 'c.set_hours(1, "00:00", "01:00")', N,
  "c.free(@1/00:00, @8/00:00)", [["@5/22:00", "@6/01:00"]])
t("bad working hours raise BadTime or BadSpan", 14, 14, NEW, N, 'c.set_hours(1, "9:00", "17:00")', "!BadTime", 'c.set_hours(1, "24:00", "24:00")', "!BadTime", 'c.set_hours(1, "09:00", "24:01")', "!BadTime",
  'c.set_hours(1, "09:60", "17:00")', "!BadTime", 'c.set_hours(1, 9, 17)', "!BadTime", 'c.set_hours(1, "09:00", "17:00\\n")', "!BadTime", 'c.set_hours(1, "09:00", None)', "!BadTime",
  'c.set_hours(1, "09:00", "09:00")', "!BadSpan", 'c.set_hours(1, "10:00", "09:00")', "!BadSpan", "c.hours()", [])
t("weekday must be an integer from 1 to 7", 14, 3, NEW, N, 'c.set_hours(0, "09:00", "17:00")', "!BadValue", 'c.set_hours(8, "x", "17:00")', "!BadValue", 'c.set_hours(True, "09:00", "17:00")', "!BadValue",
  'c.set_hours(1.0, "09:00", "17:00")', "!BadValue", 'c.set_hours("1", "10:00", "09:00")', "!BadValue", "c.clear_hours(0)", "!BadValue", "c.clear_hours(8)", "!BadValue", "c.clear_hours(True)", "!BadValue",
  "c.clear_hours(None)", "!BadValue", "c.hours()", [])
t("a failed set_hours keeps the earlier hours", 14, 3, NEW, N, 'c.set_hours(1, "09:00", "17:00")', N, 'c.set_hours(1, "10:00", "09:00")', "!BadSpan", 'c.set_hours(1, "10:00", "x")', "!BadTime", "c.hours()", [[1, "09:00", "17:00"]])
t("hours are sorted by weekday and belong to the caller", 14, 7, NEW, N, 'c.set_hours(5, "08:00", "12:00")', N, 'c.set_hours(1, "10:00", "12:00")', N, 'c.set_hours(3, "09:00", "12:00")', N,
  "c.hours()", [[1, "10:00", "12:00"], [3, "09:00", "12:00"], [5, "08:00", "12:00"]], 'x = c.hours(); x[0][1] = "q"; x.pop()', N,
  "c.hours()", [[1, "10:00", "12:00"], [3, "09:00", "12:00"], [5, "08:00", "12:00"]])
t("working hours are locked with the calendar", 14, 10, NEW, N, 'c.set_hours(1, "09:00", "17:00")', N, "c.lock()", N, 'c.set_hours(1, "09:00", "17:00")', "!Locked", "c.clear_hours(1)", "!Locked", "c.clear_hours(2)", "!Locked",
  'c.set_hours(9, 9, 9)', "!Locked", "c.clear_hours(0)", "!Locked", "c.hours()", [[1, "09:00", "17:00"]])
t("undo takes back changes of working hours", 14, 11, NEW, N, 'c.set_hours(1, "09:00", "17:00")', N, 'c.set_hours(1, "10:00", "12:00")', N, "c.clear_hours(1)", N, "c.undo()", True, "c.hours()", [[1, "10:00", "12:00"]],
  "c.undo()", True, "c.hours()", [[1, "09:00", "17:00"]], "c.undo()", True, "c.hours()", [], "c.undo()", False)
t("setting equal hours or clearing none is no undo step", 14, 11, NEW, N, "c.clear_hours(1)", N, "c.undo()", False, 'c.set_hours(1, "09:00", "17:00")', N, 'c.set_hours(1, "09:00", "17:00")', N, "c.clear_hours(2)", N, "c.undo()", True, "c.hours()", [], "c.undo()", False)
t("tentative entries leave working hours free", 14, 9, NEW, N, 'c.set_hours(4, "09:00", "17:00")', N, "c.add(@10:00, @11:00, tentative=True)", 1, "c.free(@08:00, @20:00)", [["@09:00", "@17:00"]], until=14)

# ---- 15
t("tentative entries block time unless ignored", 15, 15, NEW, N, "c.add(@09:00, @10:00, tentative=True)", 1, "c.busy(@00:00, @3/00:00)", [["@09:00", "@10:00"]], "c.busy(@00:00, @3/00:00, tentative=False)", [],
  "c.free(@08:00, @11:00)", [["@08:00", "@09:00"], ["@10:00", "@11:00"]], "c.free(@08:00, @11:00, tentative=False)", [["@08:00", "@11:00"]], "c.free(@08:00, @11:00, 1, True)", [["@08:00", "@09:00"], ["@10:00", "@11:00"]],
  "c.free(@08:00, @11:00, 181, False)", [])
t("firm and tentative entries are joined in busy", 15, 15, NEW, N, 'c.add(@09:00, @10:00, tags=["a"], tentative=True)', 1, 'c.add(@10:00, @11:00, tags=["a"])', 2, "c.add(@11:00, @12:00, tentative=True)", 3,
  "c.busy(@08:00, @13:00)", [["@09:00", "@12:00"]], 'c.busy(@08:00, @13:00, "a")', [["@09:00", "@11:00"]], 'c.busy(@08:00, @13:00, "a", False)', [["@10:00", "@11:00"]], "c.busy(@08:00, @13:00, None, False)", [["@10:00", "@11:00"]])
t("tentative entries take away from working hours", 15, 15, NEW, N, 'c.set_hours(4, "09:00", "17:00")', N, "c.add(@10:00, @11:00, tentative=True)", 1, "c.free(@08:00, @20:00)", [["@09:00", "@10:00"], ["@11:00", "@17:00"]],
  "c.free(@08:00, @20:00, tentative=False)", [["@09:00", "@17:00"]])
t("tentative of busy and free must be True or False", 15, 3, NEW, N, "c.busy(@09:00, @10:00, tentative=None)", "!BadValue", "c.busy(@09:00, @10:00, tentative=1)", "!BadValue", "c.free(@09:00, @10:00, tentative=0)", "!BadValue",
  'c.free(@09:00, @10:00, tentative="no")', "!BadValue", "c.busy(@10:00, @09:00, tentative=0)", "!BadValue", 'c.busy(@10:00, @09:00, "!", 0)', "!BadName", "c.free(@10:00, @09:00, 1, None)", "!BadValue", 'c.free("x", @09:00, 1, None)', "!BadTime")

# ---- 16
t("clear splits an entry", 16, 16, NEW, N, 'c.add(@09:00, @12:00, "T", ["b", "a"], True)', 1, "c.clear(@10:00, @11:00)", [1],
  "c.entries()", [{"id": 1, "start": "@09:00", "end": "@10:00", "title": "T", "tags": ["a", "b"], "tentative": True}, {"id": 2, "start": "@11:00", "end": "@12:00", "title": "T", "tags": ["a", "b"], "tentative": True}],
  "c.add(@09:00, @10:00)", 3)
t("clear removes shortens and splits several entries", 16, 16, NEW, N, "c.add(@08:00, @12:00)", 1, "c.add(@09:00, @10:00)", 2, "c.add(@10:00, @10:30)", 3, "c.add(@10:45, @11:30)", 4, "c.add(@07:00, @13:00)", 5,
  "c.clear(@09:30, @11:00)", [1, 2, 3, 4, 5],
  SPANS, [[5, "@07:00", "@09:30"], [1, "@08:00", "@09:30"], [2, "@09:00", "@09:30"], [4, "@11:00", "@11:30"], [6, "@11:00", "@12:00"], [7, "@11:00", "@13:00"]])
t("clear at the borders of entries", 16, 16, NEW, N, "c.add(@08:00, @09:00)", 1, "c.add(@09:00, @10:00)", 2, "c.add(@10:00, @11:00)", 3, "c.add(@09:00, @11:00)", 4, "c.add(@08:00, @10:00)", 5,
  "c.clear(@09:00, @10:00)", [2, 4, 5], SPANS, [[1, "@08:00", "@09:00"], [5, "@08:00", "@09:00"], [3, "@10:00", "@11:00"], [4, "@10:00", "@11:00"]], "c.clear(@09:00, @10:00)", [], "c.add(@12:00, @13:00)", 6)
t("clear with a tag touches only entries with it", 16, 16, NEW, N, 'c.add(@09:00, @10:00, tags=["a"])', 1, 'c.add(@09:00, @10:00, tags=["b"])', 2, "c.add(@09:00, @10:00)", 3, 'c.clear(@08:00, @12:00, "zzz")', [],
  'c.clear(@08:00, @12:00, tag=" A ")', [1], IDS, [2, 3], "c.clear(@08:00, @12:00, None)", [2, 3])
t("the tag of clear is a name", 16, 8, NEW, N, "c.add(@09:00, @10:00)", 1, 'c.clear(@08:00, @12:00, "")', "!BadName", 'c.clear(@08:00, @12:00, "a_b")', "!BadName", "c.clear(@08:00, @12:00, 5)", "!BadName", IDS, [1])
t("clear reports errors in the fixed order", 16, 3, NEW, N, 'c.clear(@10:00, @09:00, "!")', "!BadName", 'c.clear(@10:00, "x", "!")', "!BadTime", "c.clear(@10:00, @09:00)", "!BadSpan", "c.clear(@10:00, @10:00)", "!BadSpan", "c.clear(None, @10:00)", "!BadTime")
t("clear returns ids in ascending order", 16, 7, NEW, N, "c.add(@12:00, @13:00)", 1, "c.add(@11:00, @12:00)", 2, "c.add(@10:00, @11:00)", 3, "c.clear(@09:00, @14:00)", [1, 2, 3], "c.entries()", [])
t("a clear is one undo step", 16, 11, NEW, N, "c.add(@09:00, @12:00)", 1, "c.add(@10:00, @11:00)", 2, "c.clear(@10:00, @11:00)", [1, 2], SPANS, [[1, "@09:00", "@10:00"], [3, "@11:00", "@12:00"]],
  "c.undo()", True, SPANS, [[1, "@09:00", "@12:00"], [2, "@10:00", "@11:00"]], "c.add(@13:00, @14:00)", 4)
t("a clear without effect is no undo step", 16, 11, NEW, N, "c.add(@09:00, @10:00)", 1, "c.clear(@10:00, @11:00)", [], "c.clear(@11:00, @10:00)", "!BadSpan", "c.undo()", True, "c.entries()", [], "c.undo()", False)
t("clear on a locked calendar raises Locked", 16, 10, NEW, N, "c.add(@09:00, @10:00)", 1, "c.lock()", N, "c.clear(@08:00, @11:00)", "!Locked", "c.clear(@11:00, @12:00)", "!Locked", 'c.clear("x", 5, 5)', "!Locked", IDS, [1])

# ---- 17
t("group free is where all calendars are free", 17, 17, GROUP, N, "g.free(@08:00, @13:00)", [["@08:00", "@13:00"]], "g.free(@08:00, @13:00, 301)", [], 'g.put("a", a); g.put("b", b)', N, "a.add(@09:00, @10:00)", 1, "b.add(@10:30, @12:00)", 1,
  "g.free(@08:00, @13:00)", [["@08:00", "@09:00"], ["@10:00", "@10:30"], ["@12:00", "@13:00"]], "g.free(@08:00, @13:00, 31)", [["@08:00", "@09:00"], ["@12:00", "@13:00"]])
t("available names the calendars free all the time", 17, 17, GROUP, N, "g.available(@09:00, @10:00)", [], 'g.put("b", b); g.put("a", a)', N, "a.add(@09:00, @10:00)", 1, "g.available(@09:59, @11:00)", ["b"], "g.available(@10:00, @11:00)", ["a", "b"],
  "g.available(@08:00, @09:00)", ["a", "b"], "g.available(@08:00, @12:00)", ["b"])
t("put replaces and drop takes out", 17, 17, GROUP, N, "a.add(@09:00, @10:00)", 1, 'g.put("x", a)', N, "g.available(@09:00, @10:00)", [], 'g.put("x", b)', N, "g.names()", ["x"], "g.available(@09:00, @10:00)", ["x"], 'g.put("y", b)', N, "g.names()", ["x", "y"],
  'g.drop("x")', N, "g.names()", ["y"], 'g.drop("x")', "!NotFound")
t("a group holds the calendar itself", 17, 17, GROUP, N, 'g.put("a", a); g.put("again", a)', N, "a.add(@09:00, @10:00)", 1, "g.free(@08:00, @11:00)", [["@08:00", "@09:00"], ["@10:00", "@11:00"]], "g.available(@09:00, @10:00)", [], "a.undo()", True,
  "g.available(@09:00, @10:00)", ["a", "again"], 'g.drop("a")', N, "g.names()", ["again"], "len(spans.Group().names())", 0)
t("group names are cleaned names", 17, 8, GROUP, N, 'g.put(" Ann ", a)', N, 'g.put("ANN", b)', N, "g.names()", ["ann"], "g.available(@09:00, @10:00)", ["ann"], 'g.put("", a)', "!BadName", 'g.put("a b", a)', "!BadName", "g.put(5, a)", "!BadName",
  'g.drop("a" * 21)', "!BadName", "g.drop(None)", "!BadName", 'g.drop("  aNN")', N, "g.names()", [])
t("put checks name then calendar and changes nothing on error", 17, 3, GROUP, N, 'g.put("a", a)', N, 'g.put("a", None)', "!BadValue", 'g.put("a", g)', "!BadValue", 'g.put("b", "a")', "!BadValue", 'g.put("!", 5)', "!BadName", 'g.put("b", spans.Calendar)', "!BadValue", "g.names()", ["a"],
  "g.available(@09:00, @10:00)", ["a"])
t("group free and available check their arguments", 17, 3, GROUP, N, "g.free(@10:00, @09:00, 0)", "!BadValue", "g.free(@09:00, @10:00, True)", "!BadValue", "g.free(@09:00, @10:00, 1.0)", "!BadValue", 'g.free(@09:00, "x", 0)', "!BadTime", "g.free(@10:00, @10:00)", "!BadSpan",
  "g.available(5, @10:00)", "!BadTime", "g.available(@10:00, @09:00)", "!BadSpan", 'g.available(@10:00, "09:00")', "!BadTime")
t("group names are sorted by code points and belong to the caller", 17, 7, GROUP, N, 'for n in ["b", "a1", "a-b", "10", "9", "Z", "a"]: g.put(n, a)', N, "g.names()", ["10", "9", "a", "a-b", "a1", "b", "z"],
  "g.available(@09:00, @10:00)", ["10", "9", "a", "a-b", "a1", "b", "z"], "g.names().clear()", N, "len(g.names())", 7)
t("working hours count in groups", 17, 14, GROUP, N, 'g.put("a", a); g.put("b", b)', N, 'a.set_hours(4, "09:00", "24:00"); a.set_hours(5, "00:00", "12:00")', N, "b.add(@10:00, @11:00)", 1, "g.free(@08:00, @3/20:00)", [["@09:00", "@10:00"], ["@11:00", "@3/12:00"]],
  "g.available(@08:00, @09:30)", ["b"], "g.available(@23:00, @3/01:00)", ["a", "b"], "g.available(@4/09:00, @4/10:00)", ["b"])
t("tentative entries block time in groups", 17, 15, GROUP, N, 'g.put("a", a)', N, "a.add(@09:00, @10:00, tentative=True)", 1, "g.free(@08:00, @11:00)", [["@08:00", "@09:00"], ["@10:00", "@11:00"]], "g.available(@09:00, @10:00)", [])
t("a locked calendar can be put into and read by a group", 17, 10, GROUP, N, "a.add(@09:00, @10:00)", 1, "a.lock()", N, 'g.put("a", a)', N, "g.free(@08:00, @10:00)", [["@08:00", "@09:00"]], "g.available(@10:00, @11:00)", ["a"], 'g.drop("a")', N, "a.locked()", True)

# ---- 18
t("totals count each minute once per tag", 18, 18, NEW, N, 'c.add(@09:00, @10:00, tags=["a", "b"])', 1, 'c.add(@09:30, @11:00, tags=["a"])', 2, "c.totals(@00:00, @3/00:00)", {"a": 120, "b": 60}, "c.totals(@09:45, @10:15)", {"a": 30, "b": 15},
  "c.totals(@10:00, @11:00)", {"a": 60}, "c.totals(@12:00, @13:00)", {})
t("totals include tentative entries and skip untagged ones", 18, 18, NEW, N, 'c.add(@09:00, @3/09:00, tags=["Trip"], tentative=True)', 1, "c.add(@09:00, @10:00)", 2, 'c.add(@4/09:00, @4/09:01, tags=["trip"])', 3, "c.totals(@1/00:00, @6/00:00)", {"trip": 1441},
  "c.totals(@23:59, @3/00:00)", {"trip": 1})
t("totals check their times", 18, 1, NEW, N, 'c.totals("x", @10:00)', "!BadTime", "c.totals(@10:00, 5)", "!BadTime", 'c.totals(@10:00, "2024-05-02 9:00")', "!BadTime", "c.totals(@10:00, @10:00)", "!BadSpan", "c.totals(@10:00, @09:00)", "!BadSpan")
t("totals work on a locked calendar and belong to the caller", 18, 7, NEW, N, 'c.add(@09:00, @10:00, tags=["a"])', 1, "c.lock()", N, "c.totals(@08:00, @12:00).clear()", N, "c.totals(@08:00, @12:00)", {"a": 60})

# ---- 19
SAMPLE = "spans|3\nhours|1|09:00|17:00\nentry|2|~09:00|~10:00|firm|home,work|Tea\n"
t("to_text writes next id hours and entries", 19, 19, NEW, N, "c.to_text()", "spans|1\n", "c.add(@09:00, @10:00)", 1, 'c.add(@09:00, @10:00, "Tea", ["work", "home"])', 2, 'c.remove(1)["id"]', 1, 'c.set_hours(1, "09:00", "17:00")', N, "c.to_text()", SAMPLE)
t("to_text orders hours and entries", 19, 7, NEW, N, "c.add(@11:00, @12:00, tentative=True)", 1, "c.add(@09:00, @11:00)", 2, "c.add(@09:00, @10:00)", 3, 'c.set_hours(6, "08:00", "24:00")', N, 'c.set_hours(2, "09:00", "10:00")', N,
  "c.to_text()", "spans|4\nhours|2|09:00|10:00\nhours|6|08:00|24:00\nentry|3|~09:00|~10:00|firm||\nentry|2|~09:00|~11:00|firm||\nentry|1|~11:00|~12:00|tentative||\n")
ODD = "a\\b\nc\rd|e\\n \u2028\x0b\x85\u00e9"
ODD_TEXT = "spans|2\nentry|1|~09:00|~10:00|firm||a\\\\b\\nc\\rd|e\\\\n \u2028\x0b\x85\u00e9\n"
t("titles are escaped and read back exactly", 19, 19, NEW, N, f"c.add(@09:00, @10:00, {ascii(ODD)})", 1, "c.to_text()", ODD_TEXT, "d = spans.from_text(c.to_text())", N, 'd.get(1)["title"]', ODD, "d.to_text() == c.to_text()", True)
t("from_text gives contents and next id", 19, 19, "import spans", N, f"c = spans.from_text({SAMPLE!r})", N, "c.entries()", [{"id": 2, "start": "@09:00", "end": "@10:00", "title": "Tea", "tags": ["home", "work"], "tentative": False}],
  "c.hours()", [[1, "09:00", "17:00"]], "c.locked()", False, "c.undo()", False, "c.to_text()", SAMPLE, "c.add(@11:00, @12:00)", 3, "c.undo()", True, "c.to_text()", SAMPLE.replace("spans|3", "spans|4"))
t("from_text of a locked and changed calendar is unlocked without undo", 19, 19, NEW, N, "c.add(@09:00, @10:00)", 1, "c.lock()", N, "d = spans.from_text(c.to_text())", N, "d.locked()", False, "d.undo()", False, 'd.remove(1)["id"]', 1, IDS, [1])
def bad(name, *texts): t(name, 19, 19, "import spans", N, *[x for text in texts for x in (f"spans.from_text({text!a})", "!BadText")])
ONE, TWO = "entry|1|~09:00|~10:00|firm||\n", "entry|2|~10:00|~11:00|firm||\n"
bad("from_text refuses a bad first line or line end", "", "spans|1", "spans|0\n", "spans|01\n", "spans|x\n", "spans|1\r\n", "spans|1\n\n", ONE, "\nspans|1\n", "spans|1\nspans|1\n", "spans|-1\n")
bad("from_text refuses unknown lines and wrong order", "spans|3\nnote|x\n", "spans|3\n" + TWO + ONE, "spans|3\nhours|2|09:00|10:00\nhours|1|09:00|10:00\n", "spans|3\n" + ONE + "hours|1|09:00|10:00\n",
    "spans|3\nhours|1|09:00|10:00\nhours|1|09:00|10:00\n", "spans|3\n" + ONE + TWO.rstrip("\n"))
bad("from_text refuses ids that cannot be", "spans|1\n" + ONE, "spans|2\n" + TWO, "spans|3\n" + ONE + TWO.replace("entry|2", "entry|1"), "spans|3\n" + ONE.replace("entry|1", "entry|0"), "spans|3\n" + ONE.replace("entry|1", "entry|01"), "spans|3\n" + ONE.replace("entry|1", "entry|+1"))
bad("from_text refuses bad times and hours", "spans|2\n" + ONE.replace("10:00", "09:00"), "spans|2\n" + ONE.replace("~10:00", "2024-02-30 10:00"), "spans|2\n" + ONE.replace("~10:00", "10:00"), "spans|1\nhours|8|09:00|10:00\n", "spans|1\nhours|1|10:00|09:00\n",
    "spans|1\nhours|1|9:00|10:00\n", "spans|1\nhours|1|09:00|10:00|\n", "spans|1\nhours|1|24:00|24:00\n")
bad("from_text refuses bad kinds tags and titles", "spans|2\n" + ONE.replace("firm", "Firm"), "spans|2\n" + ONE.replace("firm||", "firm|b,a|"), "spans|2\n" + ONE.replace("firm||", "firm|a,a|"), "spans|2\n" + ONE.replace("firm||", "firm|A|"), "spans|2\n" + ONE.replace("firm||", "firm|a,|"),
    "spans|2\n" + ONE.replace("firm||", "firm|"), "spans|2\n" + ONE.replace("firm||", "firm||a\\q"), "spans|2\n" + ONE.replace("firm||", "firm||a\\"), "spans|2\n" + ONE.replace("firm||", "firm||a\rb"), "spans|2\n" + ONE.replace("firm||", "firm|a b|"))
t("from_text of something that is no string raises BadValue", 19, 3, "import spans", N, "spans.from_text(None)", "!BadValue", "spans.from_text(5)", "!BadValue", 'spans.from_text(b"spans|1\\n")', "!BadValue", 'spans.from_text(["spans|1\\n"])', "!BadValue")
t("to_text keeps the next id after undo and works when locked", 19, 11, NEW, N, "c.add(@09:00, @10:00)", 1, "c.repeat(1, 1, 2)", [2, 3], "c.undo()", True, "c.undo()", True, "c.lock()", N, "c.to_text()", "spans|4\n", "spans.from_text(c.to_text()).add(@09:00, @10:00)", 4)
t("BadText is a direct subclass of SpansError", 19, 1, "import spans", N, "spans.BadText.__bases__ == (spans.SpansError,)", True)

# ---- 20
t("rename_tag replaces and joins tags", 20, 20, NEW, N, 'c.add(@09:00, @10:00, tags=["job", "work"])', 1, 'c.add(@10:00, @11:00, tags=["job"])', 2, 'c.add(@11:00, @12:00, tags=["x"])', 3, "c.tags()", ["job", "work", "x"], 'c.rename_tag("job", "work")', [1, 2],
  "c.tags()", ["work", "x"], TAGS, [[1, ["work"]], [2, ["work"]], [3, ["x"]]], 'c.rename_tag("job", "work")', "!NotFound", 'c.remove(3)["id"]', 3, "c.tags()", ["work"])
t("rename_tag cleans both names", 20, 8, NEW, N, 'c.add(@09:00, @10:00, tags=["job"])', 1, 'c.rename_tag(" JOB", "New-1 ")', [1], "c.tags()", ["new-1"], 'c.rename_tag("new-1", "")', "!BadName", 'c.rename_tag("new_1", "a")', "!BadName", 'c.rename_tag(None, "a")', "!BadName",
  'c.rename_tag("new-1", 5)', "!BadName", 'c.rename_tag("new-1", "a" * 21)', "!BadName", "c.tags()", ["new-1"])
t("rename_tag reports a malformed name before an unused one", 20, 3, NEW, N, 'c.rename_tag("unused", "!")', "!BadName", 'c.rename_tag("unused", "a")', "!NotFound")
t("tags and renamed ids are in fixed order", 20, 7, NEW, N, "c.tags()", [], 'c.add(@12:00, @13:00, tags=["m", "z"])', 1, 'c.add(@09:00, @10:00, tags=["b", "m", "10", "9"])', 2, "c.tags()", ["10", "9", "b", "m", "z"], 'c.rename_tag("m", "a")', [1, 2],
  TAGS, [[2, ["10", "9", "a", "b"]], [1, ["a", "z"]]], 'c.rename_tag("a", "zz")', [1, 2], TAGS, [[2, ["10", "9", "b", "zz"]], [1, ["z", "zz"]]], "c.tags().clear()", N, "c.tags()", ["10", "9", "b", "z", "zz"])
t("a rename is one undo step", 20, 11, NEW, N, 'c.add(@09:00, @10:00, tags=["job", "work"])', 1, 'c.add(@10:00, @11:00, tags=["job"])', 2, 'c.rename_tag("job", "work")', [1, 2], "c.undo()", True, TAGS, [[1, ["job", "work"]], [2, ["job"]]], "c.undo()", True, IDS, [1])
t("renaming a tag to itself is no undo step", 20, 11, NEW, N, 'c.add(@09:00, @10:00, tags=["job"])', 1, 'c.rename_tag("job", " Job")', [1], "c.tags()", ["job"], 'c.rename_tag("no", "job")', "!NotFound", "c.undo()", True, "c.entries()", [], "c.undo()", False)
t("rename_tag on a locked calendar raises Locked and tags works", 20, 10, NEW, N, 'c.add(@09:00, @10:00, tags=["job"])', 1, "c.lock()", N, 'c.rename_tag("job", "work")', "!Locked", 'c.rename_tag("job", "job")', "!Locked", "c.rename_tag(5, 5)", "!Locked", "c.tags()", ["job"])
t("tags include those of tentative entries copies and split parts", 20, 20, NEW, N, 'c.add(@09:00, @12:00, tags=["a"], tentative=True)', 1, "c.repeat(1, 1, 1)", [2], "c.clear(@10:00, @11:00)", [1], 'c.rename_tag("a", "b")', [1, 2, 3], TAGS, [[1, ["b"]], [3, ["b"]], [2, ["b"]]], "c.tags()", ["b"])

with open("tests.jsonl", "w", encoding="utf-8") as f:
    for row in TESTS: f.write(json.dumps(row) + "\n")
