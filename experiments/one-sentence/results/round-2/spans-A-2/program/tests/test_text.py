import pytest

import spans

DAY = "2024-05-02"
EXAMPLE = (
    "spans|3\n"
    "hours|1|09:00|17:00\n"
    "entry|2|2024-05-02 09:00|2024-05-02 10:00|firm|home,work|Tea\n"
)


def entry_line(id=1, start="09:00", end="10:00", firmness="firm", tags="",
               title=""):
    return f"entry|{id}|{DAY} {start}|{DAY} {end}|{firmness}|{tags}|{title}\n"


def add(calendar, start="09:00", end="10:00", **parts):
    return calendar.add(f"{DAY} {start}", f"{DAY} {end}", **parts)


def test_empty_calendar():
    assert spans.Calendar().to_text() == "spans|1\n"
    assert spans.from_text("spans|1\n").entries() == []


def test_example_is_written_and_read():
    calendar = spans.Calendar()
    calendar.remove(add(calendar))
    add(calendar, title="Tea", tags=["work", "home"])
    calendar.set_hours(1, "09:00", "17:00")
    assert calendar.to_text() == EXAMPLE
    assert spans.from_text(EXAMPLE).to_text() == EXAMPLE


def test_order_of_hours_and_entries():
    calendar = spans.Calendar()
    add(calendar, "11:00", "12:00", tentative=True)
    add(calendar)
    calendar.set_hours(7, "00:00", "24:00")
    calendar.set_hours(2, "08:00", "09:00")
    text = ("spans|3\nhours|2|08:00|09:00\nhours|7|00:00|24:00\n"
            + entry_line(2)
            + entry_line(1, "11:00", "12:00", "tentative"))
    assert calendar.to_text() == text
    assert spans.from_text(text).to_text() == text


@pytest.mark.parametrize("title, written", [
    ("a\\b", r"a\\b"),
    ("a\nb\rc", r"a\nb\rc"),
    ("\\n", r"\\n"),
    ("end\\", "end\\\\"),
    ("a|b|", "a|b|"),
    (" \t\0\u2028\x0c\x85\udc80é ", " \t\0\u2028\x0c\x85\udc80é "),
])
def test_titles(title, written):
    calendar = spans.Calendar()
    add(calendar, title=title)
    text = "spans|2\n" + entry_line(title=written)
    assert calendar.to_text() == text
    assert spans.from_text(text).get(1)["title"] == title


def test_new_calendar_is_unlocked_with_nothing_to_undo():
    original = spans.from_text(EXAMPLE)
    original.lock()
    calendar = spans.from_text(original.to_text())
    assert not calendar.locked()
    assert calendar.undo() is False
    assert add(calendar) == 3


def test_ids_after_split_and_repeat_are_kept():
    calendar = spans.Calendar()
    add(calendar, "09:00", "12:00")
    calendar.clear(f"{DAY} 10:00", f"{DAY} 11:00")
    calendar.repeat(1, 1, 2)
    calendar.undo()
    assert calendar.to_text().startswith("spans|5\n")
    assert add(spans.from_text(calendar.to_text())) == 5


@pytest.mark.parametrize("text", [
    "",
    "\n",
    "spans|1",
    "spans|0\n",
    "spans|-1\n",
    "spans|01\n",
    "spans| 1\n",
    "spans|x\n",
    "spans|" + "9" * 5000 + "\n",
    "spans|1|\n",
    "other|1\n",
    "spans|1\n\n",
    "spans|1\r\n",
    "spans|1\nspans|1\n",
    "spans|1\nnote|x\n",
    "spans|1\nhours|1|09:00\n",
    "spans|1\nhours|0|09:00|17:00\n",
    "spans|1\nhours|8|09:00|17:00\n",
    "spans|1\nhours|1|17:00|09:00\n",
    "spans|1\nhours|1|24:00|24:00\n",
    "spans|1\nhours|1|9:00|17:00\n",
    "spans|1\nhours|2|09:00|17:00\nhours|1|09:00|17:00\n",
    "spans|1\nhours|1|09:00|17:00\nhours|1|09:00|17:00\n",
    "spans|2\n" + entry_line() + "hours|1|09:00|17:00\n",
    "spans|1\n" + entry_line(1),
    "spans|2\n" + entry_line(0),
    "spans|3\n" + entry_line(1) + entry_line(1),
    "spans|3\n" + entry_line(2) + entry_line(1),
    "spans|2\n" + entry_line(start="10:00"),
    "spans|2\n" + entry_line(start="25:00"),
    "spans|2\n" + entry_line(firmness="maybe"),
    "spans|2\n" + entry_line(tags="b,a"),
    "spans|2\n" + entry_line(tags="a,a"),
    "spans|2\n" + entry_line(tags="a,"),
    "spans|2\n" + entry_line(tags="A"),
    "spans|2\n" + entry_line(tags=" a"),
    "spans|2\n" + entry_line(title="\\"),
    "spans|2\n" + entry_line(title="\\t"),
    "spans|2\n" + entry_line(title="a\rb"),
    "spans|2\nentry|1|2024-05-02 09:00|2024-05-02 10:00|firm|\n",
])
def test_bad_text(text):
    with pytest.raises(spans.BadText):
        spans.from_text(text)


@pytest.mark.parametrize("value", [None, 5, b"spans|1\n"])
def test_text_that_is_not_a_string(value):
    with pytest.raises(spans.BadValue):
        spans.from_text(value)
