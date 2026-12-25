from enum import Enum

import pytest

import spans

DAY = "2024-05-02 "
EXAMPLE = (
    "spans|3\n"
    "hours|1|09:00|17:00\n"
    "entry|2|2024-05-02 09:00|2024-05-02 10:00|firm|home,work|Tea\n"
)
ENTRY = "entry|1|2024-05-02 09:00|2024-05-02 10:00|firm||x\n"


def example():
    calendar = spans.Calendar()
    calendar.remove(calendar.add(DAY + "08:00", DAY + "09:00"))
    calendar.add(DAY + "09:00", DAY + "10:00", "Tea", ["work", "home"])
    calendar.set_hours(1, "09:00", "17:00")
    return calendar


def test_to_text():
    assert example().to_text() == EXAMPLE


def test_empty_calendar():
    assert spans.Calendar().to_text() == "spans|1\n"
    assert spans.from_text("spans|1\n").entries() == []


def test_loaded_calendar_is_new():
    calendar = spans.from_text(EXAMPLE)
    assert calendar.to_text() == EXAMPLE
    assert calendar.entries() == example().entries()
    assert calendar.hours() == example().hours()
    assert not calendar.locked()
    assert not calendar.undo()
    assert calendar.add(DAY + "09:00", DAY + "10:00") == 3


def test_locked_calendar_can_be_saved():
    calendar = example()
    calendar.lock()
    assert calendar.to_text() == EXAMPLE
    assert not spans.from_text(calendar.to_text()).locked()


def test_order_of_lines():
    calendar = spans.Calendar()
    calendar.add(DAY + "11:00", DAY + "12:00", tentative=True)
    calendar.add(DAY + "09:00", DAY + "10:00")
    calendar.set_hours(7, "00:00", "24:00")
    calendar.set_hours(2, "09:00", "17:00")
    text = calendar.to_text()
    assert text.split("\n") == [
        "spans|3",
        "hours|2|09:00|17:00",
        "hours|7|00:00|24:00",
        "entry|2|2024-05-02 09:00|2024-05-02 10:00|firm||",
        "entry|1|2024-05-02 11:00|2024-05-02 12:00|tentative||",
        "",
    ]
    assert spans.from_text(text).to_text() == text


@pytest.mark.parametrize(
    "title, written",
    [
        ("a|b", "a|b"),
        ("a\\b", "a\\\\b"),
        ("a\nb\rc", "a\\nb\\rc"),
        ("\\n", "\\\\n"),
        ("\\\n", "\\\\\\n"),
        (" \t\x0b\x0c\x1c\x85\u2028\x00 ", " \t\x0b\x0c\x1c\x85\u2028\x00 "),
    ],
)
def test_titles(title, written):
    calendar = spans.Calendar()
    calendar.add(DAY + "09:00", DAY + "10:00", title)
    text = calendar.to_text()
    assert text == f"spans|2\nentry|1|{DAY}09:00|{DAY}10:00|firm||{written}\n"
    assert spans.from_text(text).get(1)["title"] == title


def test_weekday_of_an_int_subclass():
    class Day(int, Enum):
        MONDAY = 1

    calendar = spans.Calendar()
    calendar.set_hours(Day.MONDAY, "09:00", "17:00")
    assert calendar.to_text() == "spans|1\nhours|1|09:00|17:00\n"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "\n",
        "spans|1",
        "spans|0\n",
        "spans|-1\n",
        "spans|01\n",
        "spans|+1\n",
        "spans| 1\n",
        "spans|1|2\n",
        "spans|" + "9" * 5000 + "\n",
        "other|1\n",
        "spans|1\n\n",
        "spans|1\r\n",
        "spans|1\nx",
        "spans|1\nnote|1\n",
        "spans|1\nhours|1|09:00\n",
        "spans|1\nhours|1|09:00|17:00|x\n",
        "spans|1\nhours|8|09:00|17:00\n",
        "spans|1\nhours|1|17:00|09:00\n",
        "spans|1\nhours|1|24:00|24:00\n",
        "spans|1\nhours|2|09:00|17:00\nhours|1|09:00|17:00\n",
        "spans|1\nhours|1|09:00|17:00\nhours|1|09:00|17:00\n",
        "spans|2\nentry|1\n",
        "spans|1\n" + ENTRY,
        "spans|2\n" + ENTRY.replace("|1|", "|0|"),
        "spans|2\n" + ENTRY.replace("|1|", "|01|"),
        "spans|2\n" + ENTRY + ENTRY,
        "spans|2\n" + ENTRY + "hours|1|09:00|17:00\n",
        "spans|3\n" + ENTRY.replace("|1|", "|2|") + ENTRY,
        "spans|2\n" + ENTRY.replace("10:00", "09:00"),
        "spans|2\n" + ENTRY.replace("05-02", "02-30"),
        "spans|2\n" + ENTRY.replace("firm", "maybe"),
        "spans|2\n" + ENTRY.replace("||", "|b,a|"),
        "spans|2\n" + ENTRY.replace("||", "|a,a|"),
        "spans|2\n" + ENTRY.replace("||", "|A|"),
        "spans|2\n" + ENTRY.replace("||", "| a|"),
        "spans|2\n" + ENTRY.replace("||", "|a,|"),
        "spans|2\n" + ENTRY.replace("x", "\\"),
        "spans|2\n" + ENTRY.replace("x", "\\t"),
        "spans|2\n" + ENTRY.replace("x", "\r"),
        "spans|2\n" + ENTRY.replace("x", "a\nb"),
    ],
)
def test_bad_text(text):
    with pytest.raises(spans.BadText):
        spans.from_text(text)


@pytest.mark.parametrize("value", [None, 1, b"spans|1\n"])
def test_not_a_string(value):
    with pytest.raises(spans.BadValue):
        spans.from_text(value)


def test_bad_text_is_a_spans_error():
    assert spans.BadText.__bases__ == (spans.SpansError,)
