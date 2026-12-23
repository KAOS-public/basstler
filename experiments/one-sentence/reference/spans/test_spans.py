"""Checks of the module against the requirements; run with python test_spans.py."""

import random

import spans
from spans import DAY, Calendar, Group, format_time, from_text

D = "2024-05-02 "


def raises(error, call, *arguments, **named):
    try:
        call(*arguments, **named)
    except spans.SpansError as raised:
        assert type(raised) is error, (raised, error)
    else:
        raise AssertionError(f"{error} expected")


def d(*clocks):
    return [D + clock for clock in clocks]


def day():
    return D + "00:00", "2024-05-03 00:00"


def test_basics():
    c = Calendar()
    assert c.add(*d("09:00", "10:00")) == 1
    c.add(*d("10:00", "11:00")), c.add(*d("13:00", "15:00"))
    assert c.busy(*d("09:30", "14:00")) == [d("09:30", "11:00"), d("13:00", "14:00")]
    for bad in ("2024-02-30 00:00", "1999-12-31 23:59", "2100-01-01 00:00", 5, None,
                D + "24:00", D + "9:00", D + "09:00\n", "２024-05-02 09:00"):
        raises(spans.BadTime, c.add, bad, D + "10:00")
    raises(spans.BadTime, c.add, D + "10:00", "x")
    raises(spans.BadSpan, c.add, *d("10:00", "10:00"))
    raises(spans.BadTime, c.change, 99, "x")
    raises(spans.BadValue, c.change, True, "x")
    raises(spans.BadSpan, c.change, 99, *d("10:00", "09:00"))
    raises(spans.NotFound, c.change, 99, D + "10:00")
    raises(spans.BadSpan, c.change, 1, D + "10:00")
    assert c.change(1, end=D + "11:00")["end"] == D + "11:00"
    raises(spans.BadValue, c.add, *d("10:00", "09:00"), None)
    raises(spans.BadValue, c.free, *d("10:00", "09:00"), 0)
    raises(spans.BadValue, c.get, 2.0)
    raises(spans.NotFound, c.get, -1)
    assert c.remove(3)["id"] == 3
    assert c.add(*day()) == 4


def test_free():
    c = Calendar()
    c.add(*d("09:00", "10:00"))
    assert c.free(*d("08:45", "12:00"), 30) == [d("10:00", "12:00")]
    assert c.free(*d("08:45", "12:00"), 15) == [d("08:45", "09:00"), d("10:00", "12:00")]
    assert Calendar().free(*d("08:45", "09:00"), 16) == []


def test_names_and_tentative():
    c = Calendar()
    c.add(*d("09:00", "10:00"), "", [" Work", "work", "Home"], True)
    assert c.get(1)["tags"] == ["home", "work"] and c.get(1)["tentative"] is True
    for bad in ("", " ", "a b", "x" * 21, "\u212a", "a\n", "\ta", 1, None):
        raises(spans.BadName, c.add, *day(), "", [bad])
    raises(spans.BadValue, c.add, *day(), "", "work")
    raises(spans.BadName, c.add, "2024-05-02 10:00", "2024-05-02 09:00", "", [1])
    raises(spans.BadValue, c.add, *day(), "", [], 1)
    assert c.busy(*day(), " WORK ") == [d("09:00", "10:00")]
    assert c.busy(*day(), tentative=False) == [] == c.entries("zz")
    shown = c.get(1)
    shown["tags"].append("q")
    assert c.get(1)["tags"] == ["home", "work"]
    assert c.change(1, tags=())["tags"] == []
    assert c.change(1, tentative=False)["tentative"] is False


def test_lock_and_undo():
    c = Calendar()
    c.add(*d("09:00", "10:00"))
    c.lock()
    for name in ("add", "remove", "change", "repeat", "clear", "rename_tag",
                 "set_hours", "clear_hours"):
        method = getattr(c, name)
        raises(spans.Locked, method, *"xyz"[: 1 if name in ("remove", "clear_hours") else 2],
               *("z" if name in ("repeat", "set_hours") else ""))
    raises(spans.Locked, c.undo)
    c.to_text(), c.tags(), c.hours(), c.conflicts(), c.totals(*day())
    c.unlock()
    c.change(1, title=""), c.clear_hours(1), c.clear("2030-01-01 00:00", "2030-01-02 00:00")
    assert c.undo() is True and c.entries() == [] and c.undo() is False
    assert c.add(*d("09:00", "10:00")) == 2
    assert c.repeat(2, 7, 3) == [3, 4, 5]
    c.set_hours(1, "09:00", "17:00"), c.set_hours(1, "09:00", "17:00")
    c.undo()
    assert c.hours() == [] and len(c.entries()) == 4
    c.undo()
    assert len(c.entries()) == 1
    raises(spans.BadTime, c.repeat, 2, 1, 10**9)
    raises(spans.NotFound, c.repeat, 9, 1, 10**9)
    assert c.repeat(2, 1, 1) == [6]


def test_later():
    c = Calendar()
    c.add(*d("09:00", "11:00")), c.add(*d("10:00", "12:00")), c.add(*d("11:00", "13:00"))
    assert c.conflicts() == [[1, 2], [2, 3]]
    c = Calendar()
    c.add(*d("09:00", "12:00"), "t", ["a"])
    assert c.clear(*d("10:00", "11:00")) == [1]
    assert c.entries()[1] == {**c.get(1), "id": 2, "start": D + "11:00", "end": D + "12:00"}
    c.undo()
    assert c.get(1)["end"] == D + "12:00"
    c = Calendar()
    c.add(*d("09:00", "10:00"), "", ["a", "b"]), c.add(*d("09:30", "11:00"), "", ["a"])
    assert c.totals(*day()) == {"a": 120, "b": 60}
    assert c.rename_tag("B", "a") == [1] and c.tags() == ["a"]
    raises(spans.NotFound, c.rename_tag, "b", "b")
    assert c.rename_tag("a", "A") == [1, 2]
    c.undo()
    assert c.tags() == ["a", "b"]


def test_hours():
    c = Calendar()
    c.set_hours(4, "20:00", "24:00"), c.set_hours(5, "00:00", "02:00")
    assert c.free("2024-05-01 00:00", "2024-05-08 00:00") == [[D + "20:00", "2024-05-03 02:00"]]
    raises(spans.BadTime, c.set_hours, 1, "24:00", "24:00")
    raises(spans.BadTime, c.set_hours, 1, "10:00", "x")
    raises(spans.BadValue, c.set_hours, 8, "10:00", "x")
    raises(spans.BadSpan, c.set_hours, 1, "10:00", "10:00")
    g = Group()
    assert g.free(*day()) == [list(day())] and g.available(*day()) == []
    g.put("Zed", c), g.put("amy ", Calendar())
    assert g.names() == ["amy", "zed"]
    assert g.free(*day()) == [[D + "20:00", day()[1]]]
    assert g.available(*day()) == ["amy"] and g.available(*d("21:00", "22:00")) == ["amy", "zed"]
    raises(spans.BadValue, g.put, "x", None)
    raises(spans.NotFound, g.drop, "x")
    raises(spans.BadName, g.drop, "")


def test_text():
    c = Calendar()
    c.add(*day()), c.add(*d("09:00", "10:00"), "Tea", ["work", "home"]), c.remove(1)
    c.set_hours(1, "09:00", "17:00")
    text = c.to_text()
    assert text == ("spans|3\nhours|1|09:00|17:00\n"
                    "entry|2|2024-05-02 09:00|2024-05-02 10:00|firm|home,work|Tea\n")
    copy = from_text(text)
    assert copy.to_text() == text and copy.undo() is False
    assert copy.add(*day(), "a|b\\n\n\r\\|\x85", (), True) == 3
    assert from_text(copy.to_text()).entries() == copy.entries()
    for old, new in (("spans|3", "spans|2"), ("spans|3", "spans|03"), ("firm", "x"),
                     ("home,work", "work,home"), ("Tea", "\\x"), ("Tea", "a\\"),
                     ("17:00", "08:00"), ("hours|1", "hours|8"), ("Tea\n", "Tea"),
                     ("Tea\n", "Tea\n\n"), ("home", "Home"), ("entry", "entri"),
                     ("spans", "span"), ("home,work", ","), ("10:00|f", "08:00|f")):
        raises(spans.BadText, from_text, text.replace(old, new))
    lines = text.splitlines(True)
    raises(spans.BadText, from_text, lines[0] + lines[2] + lines[1])
    raises(spans.BadText, from_text, text + lines[2])
    raises(spans.BadText, from_text, "")
    raises(spans.BadValue, from_text, 1)
    assert from_text("spans|1\n").entries() == []


def runs(minutes, start):
    result = []
    for minute in sorted(minutes):
        if result and result[-1][1] == minute:
            result[-1][1] += 1
        else:
            result.append([minute, minute + 1])
    return [[format_time(start + a), format_time(start + b)] for a, b in result]


def test_random():
    rng = random.Random(5)
    base = spans.parse_time(D + "00:00")
    for _ in range(400):
        c, model, states = Calendar(), {}, []
        next_id = 1
        for _ in range(rng.randint(1, 8)):
            a, b = sorted(rng.sample(range(2 * DAY), 2))
            times = format_time(base + a), format_time(base + b)
            before = dict(model)
            tag = rng.choice(["a", "b", None])
            if rng.random() < 0.7:
                tentative = rng.random() < 0.3
                assert c.add(*times, "", [tag] if tag else [], tentative) == next_id
                model[next_id] = (a, b, tag, tentative)
                next_id += 1
            else:
                hit = [i for i, e in sorted(model.items())
                       if e[0] < b and a < e[1] and tag in (None, e[2])]
                assert c.clear(*times, tag) == hit
                for i in hit:
                    s, e, *rest = model.pop(i)
                    if s < a:
                        model[i] = (s, a, *rest)
                        if e > b:
                            model[next_id] = (b, e, *rest)
                            next_id += 1
                    elif e > b:
                        model[i] = (b, e, *rest)
            if model != before:
                states.append(before)
        hours = {}
        for weekday in rng.sample([4, 5, 1], rng.randint(0, 3)):
            hours[weekday] = sorted(rng.sample(range(DAY), 2))
            c.set_hours(weekday, *map(spans.format_clock, hours[weekday]))
        a, b = sorted(rng.sample(range(2 * DAY), 2))
        window = format_time(base + a), format_time(base + b)
        for tentative in (True, False):
            covered = {m for s, e, _, t in model.values() if tentative or not t
                       for m in range(max(s, a), min(e, b))}
            assert c.busy(*window, tentative=tentative) == runs(covered, base)
            works = {m for m in range(a, b) if not hours or
                     (4 + m // DAY in hours and hours[4 + m // DAY][0] <= m % DAY < hours[4 + m // DAY][1])}
            assert c.free(*window, tentative=tentative) == runs(works - covered, base)
        assert c.conflicts() == [[i, j] for i in sorted(model) for j in sorted(model) if i < j
                                 and model[i][0] < model[j][1] and model[j][0] < model[i][1]]
        text = c.to_text()
        assert from_text(text).to_text() == text
        for _ in hours:
            c.undo()
        while states:
            assert c.undo()
            assert {e["id"]: (e["start"], e["end"]) for e in c.entries()} == {
                i: (format_time(base + v[0]), format_time(base + v[1]))
                for i, v in states[-1].items()}
            states.pop()
        assert c.undo() is False


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("all passed")
