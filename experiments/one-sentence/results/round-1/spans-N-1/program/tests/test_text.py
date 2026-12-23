import pytest

import spans

EXAMPLE = (
    "spans|3\n"
    "hours|1|09:00|17:00\n"
    "entry|2|2024-05-02 09:00|2024-05-02 10:00|firm|home,work|Tea\n"
)
ENTRY = "entry|1|2024-05-02 09:00|2024-05-02 10:00|firm||\n"
LATER = "entry|2|2024-05-03 09:00|2024-05-03 10:00|tentative|a|x\n"
MONDAY = "hours|1|09:00|17:00\n"
FRIDAY = "hours|5|00:00|24:00\n"


def day(start, end):
    return [f"2024-05-02 {start}", f"2024-05-02 {end}"]


def test_example():
    calendar = spans.Calendar()
    calendar.add(*day("08:00", "09:00"))
    calendar.add(*day("09:00", "10:00"), "Tea", ["work", "home"])
    calendar.remove(1)
    calendar.set_hours(1, "09:00", "17:00")
    assert calendar.to_text() == EXAMPLE


def test_empty_calendar():
    assert spans.Calendar().to_text() == "spans|1\n"
    assert spans.from_text("spans|1\n").entries() == []


def test_lines_are_ordered():
    calendar = spans.Calendar()
    calendar.add("2024-05-03 09:00", "2024-05-03 10:00", "x", ["a"], True)
    calendar.add(*day("09:00", "10:00"))
    calendar.set_hours(5, "00:00", "24:00")
    calendar.set_hours(1, "09:00", "17:00")
    first = ENTRY.replace("|1|", "|2|")
    second = LATER.replace("|2|", "|1|")
    assert calendar.to_text() == "spans|3\n" + MONDAY + FRIDAY + first + second


@pytest.mark.parametrize(
    "title, written",
    [
        ("a\\b", "a\\\\b"),
        ("a\nb", "a\\nb"),
        ("a\rb", "a\\rb"),
        ("\\n", "\\\\n"),
        ("\\\n", "\\\\\\n"),
        ("|a|", "|a|"),
        ("\t\u2028\x0c ☕ ", "\t\u2028\x0c ☕ "),
    ],
)
def test_titles(title, written):
    calendar = spans.Calendar()
    calendar.add(*day("09:00", "10:00"), title)
    text = calendar.to_text()
    assert text == "spans|2\n" + ENTRY[:-1] + written + "\n"
    assert spans.from_text(text).get(1)["title"] == title


def test_from_text_gives_a_usable_new_calendar():
    calendar = spans.from_text(EXAMPLE)
    assert calendar.to_text() == EXAMPLE
    assert calendar.locked() is False
    assert calendar.undo() is False
    assert calendar.hours() == [[1, "09:00", "17:00"]]
    assert calendar.add(*day("11:00", "12:00")) == 3
    assert calendar.undo() is True
    assert calendar.to_text() == EXAMPLE.replace("spans|3", "spans|4")


def test_next_id_is_kept_without_entries():
    assert spans.from_text("spans|8\n").add(*day("09:00", "10:00")) == 8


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
        "spans|x\n",
        "spans|1|\n",
        "other|1\n",
        "spans|" + "9" * 5000 + "\n",
        "spans|1\n\n",
        "spans|1\r\n",
        "spans|1\nspans|1\n",
        "spans|2\nnote|x\n",
        "spans|2\nentry\n",
        "spans|2\n" + ENTRY[:-1],
        "spans|1\n" + ENTRY,
        "spans|2\n" + ENTRY.replace("|1|", "|0|"),
        "spans|2\n" + ENTRY.replace("|1|", "|01|"),
        "spans|2\n" + ENTRY + ENTRY,
        "spans|3\n" + LATER + ENTRY,
        "spans|2\n" + ENTRY + MONDAY,
        "spans|1\n" + FRIDAY + MONDAY,
        "spans|1\n" + MONDAY + MONDAY,
        "spans|1\nhours|8|09:00|17:00\n",
        "spans|1\nhours|1|17:00|09:00\n",
        "spans|1\nhours|1|9:00|17:00\n",
        "spans|1\nhours|1|09:00\n",
        "spans|2\n" + ENTRY.replace("10:00", "09:00"),
        "spans|2\n" + ENTRY.replace("05-02 09", "02-30 09"),
        "spans|2\n" + ENTRY.replace("firm", "Firm"),
        "spans|2\n" + ENTRY.replace("||", "|b,a|"),
        "spans|2\n" + ENTRY.replace("||", "|a,a|"),
        "spans|2\n" + ENTRY.replace("||", "|A|"),
        "spans|2\n" + ENTRY.replace("||", "|a,|"),
        "spans|2\n" + ENTRY.replace("||", "| a|"),
        "spans|2\n" + ENTRY.replace("||", "|"),
        "spans|2\n" + ENTRY[:-1] + "\\\n",
        "spans|2\n" + ENTRY[:-1] + "\\t\n",
        "spans|2\n" + ENTRY[:-1] + "\r\n",
    ],
)
def test_bad_text(text):
    with pytest.raises(spans.BadText):
        spans.from_text(text)


@pytest.mark.parametrize("value", [None, 1, b"spans|1\n"])
def test_text_of_wrong_type(value):
    with pytest.raises(spans.BadValue):
        spans.from_text(value)


def test_bad_text_error_class():
    assert spans.BadText.__bases__ == (spans.SpansError,)
