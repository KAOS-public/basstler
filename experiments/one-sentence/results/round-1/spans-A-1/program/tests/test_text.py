import pytest

import spans

EXAMPLE = (
    "spans|3\n"
    "hours|1|09:00|17:00\n"
    "entry|2|2024-05-02 09:00|2024-05-02 10:00|firm|home,work|Tea\n"
)
ENTRY = "entry|1|2024-05-02 09:00|2024-05-02 10:00|firm||a\n"


def example():
    calendar = spans.Calendar()
    calendar.add("2024-05-01 09:00", "2024-05-01 10:00")
    calendar.add(
        "2024-05-02 09:00", "2024-05-02 10:00", "Tea", ["work", "home"]
    )
    calendar.remove(1)
    calendar.set_hours(1, "09:00", "17:00")
    return calendar


def test_to_text():
    assert example().to_text() == EXAMPLE


def test_empty_calendar():
    assert spans.Calendar().to_text() == "spans|1\n"
    assert spans.from_text("spans|1\n").entries() == []


def test_order_of_lines():
    calendar = spans.Calendar()
    calendar.set_hours(7, "00:00", "24:00")
    calendar.set_hours(2, "09:00", "10:00")
    calendar.add("2024-05-02 09:00", "2024-05-02 10:00", tentative=True)
    calendar.add("2024-05-01 09:00", "2024-05-01 10:00")
    assert calendar.to_text() == (
        "spans|3\n"
        "hours|2|09:00|10:00\n"
        "hours|7|00:00|24:00\n"
        "entry|2|2024-05-01 09:00|2024-05-01 10:00|firm||\n"
        "entry|1|2024-05-02 09:00|2024-05-02 10:00|tentative||\n"
    )
    assert spans.from_text(calendar.to_text()).to_text() == calendar.to_text()


@pytest.mark.parametrize(
    "title, written",
    [
        ("a\\b", "a\\\\b"),
        ("a\nb\rc", "a\\nb\\rc"),
        ("\\n", "\\\\n"),
        ("|a|", "|a|"),
        ("\t\u2028\x0c", "\t\u2028\x0c"),
    ],
)
def test_titles(title, written):
    calendar = spans.Calendar()
    calendar.add("2024-05-02 09:00", "2024-05-02 10:00", title)
    text = calendar.to_text()
    assert text.endswith(f"|firm||{written}\n")
    assert spans.from_text(text).get(1)["title"] == title


def test_from_text():
    calendar = spans.from_text(EXAMPLE)
    assert calendar.entries() == example().entries()
    assert calendar.hours() == example().hours()
    assert not calendar.locked()
    assert not calendar.undo()
    assert calendar.add("2024-05-03 09:00", "2024-05-03 10:00") == 3


def test_locked_calendar_can_be_saved():
    calendar = example()
    calendar.lock()
    assert calendar.to_text() == EXAMPLE
    assert not spans.from_text(EXAMPLE).locked()


@pytest.mark.parametrize(
    "text",
    [
        "",
        "\n",
        "spans|1",
        "spans|1\n\n",
        "spans|0\n",
        "spans|01\n",
        "spans| 1\n",
        "spans|x\n",
        "spans|" + "1" * 5000 + "\n",
        "other|1\n",
        "spans|1|\n",
        "spans|1\r\n",
        "spans|2\nnote|1\n",
        "spans|2\nnote\n",
        "spans|1\n" + ENTRY,
        "spans|2\n" + ENTRY + ENTRY,
        "spans|2\n" + ENTRY.rstrip("\n"),
        "spans|2\n" + ENTRY + "hours|1|09:00|17:00\n",
        "spans|2\nhours|2|09:00|17:00\nhours|1|09:00|17:00\n",
        "spans|2\nhours|1|09:00|17:00\nhours|1|09:00|17:00\n",
        "spans|2\nhours|8|09:00|17:00\n",
        "spans|2\nhours|1|17:00|09:00\n",
        "spans|2\nhours|1|24:00|24:00\n",
        "spans|2\nhours|1|9:00|17:00\n",
        "spans|2\n" + ENTRY.replace("|1|", "|0|"),
        "spans|2\n" + ENTRY.replace("10:00", "09:00"),
        "spans|2\n" + ENTRY.replace("05-02 10", "02-30 10"),
        "spans|2\n" + ENTRY.replace("firm", "maybe"),
        "spans|2\n" + ENTRY.replace("||", "|b,a|"),
        "spans|2\n" + ENTRY.replace("||", "|a,a|"),
        "spans|2\n" + ENTRY.replace("||", "|A|"),
        "spans|2\n" + ENTRY.replace("||", "|a,|"),
        "spans|2\n" + ENTRY.replace("||a", "|a"),
        "spans|2\n" + ENTRY.replace("|a\n", "|a\\\n"),
        "spans|2\n" + ENTRY.replace("|a\n", "|\\t\n"),
        "spans|2\n" + ENTRY.replace("|a\n", "|a\r\n"),
        "spans|3\n" + ENTRY.replace("|1|", "|2|") + ENTRY,
    ],
)
def test_bad_text(text):
    with pytest.raises(spans.BadText):
        spans.from_text(text)


@pytest.mark.parametrize("value", [None, 1, b"spans|1\n"])
def test_not_a_string(value):
    with pytest.raises(spans.BadValue):
        spans.from_text(value)
