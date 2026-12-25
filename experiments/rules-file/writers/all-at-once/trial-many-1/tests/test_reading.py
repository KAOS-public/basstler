import pytest

from helpers import errors, out

BASE = 'member anna "Anna"\ngroup choir "C"\n'


@pytest.mark.parametrize("line", [
    "Member bob \"B\"", "member bob", "member bob B", 'member bob ""',
    'member bob"B"', 'member "bob" "B"', 'member bob "B" x', 'member bob "B',
    'join anna choir 2020 2021 2022', 'note anna "Has a key"', "note",
    'fee choir "2020" 1', 'member bob "B # x',
])
def test_bad_statement(line):
    assert errors(BASE + line) == ["line 3: bad statement"]


@pytest.mark.parametrize("line, message", [
    ('member Anna "A"', "bad id Anna"),
    ('member a12345678901234567890 "A"', "bad id a12345678901234567890"),
    ('group anna "A"', "id anna already used in line 1"),
    ("join choir choir", "unknown member choir"),
    ("join anna anna", "unknown group anna"),
    ("join bob Choir", "unknown member bob"),
    ("join anna choir 24", "bad year 24"),
    ("join anna choir 2024 2022", "bad period 2024 2022"),
    ("fee choir 1899 1", "bad year 1899"),
    ("fee choir 2024 7.5", "bad amount 7.5"),
    ("fee choir 2024 1234567", "bad amount 1234567"),
    ("fee choir 2024 ١", "bad amount ١"),
    ("discount anna 0", "bad percentage 0"),
    ("discount anna 05", "bad percentage 05"),
    ("discount anna 101", "bad percentage 101"),
    ("leader anna choir", "anna is not in choir"),
    ("paid choir 2024 1", "unknown member choir"),
])
def test_line_errors(line, message):
    assert errors(BASE + line) == [f"line 3: {message}"]


@pytest.mark.parametrize("first, second, message", [
    ("join anna choir", "join anna choir 2020", "anna is already in choir"),
    ("join anna choir", "join anna choir 2021 2020", "bad period 2021 2020"),
    ("fee choir 2024 1", "fee choir 2024 2", "fee for choir 2024 already set"),
    ("discount anna 1", "discount anna 2", "discount for anna already set"),
])
def test_later_line_gets_the_error(first, second, message):
    text = f"{BASE}{first}\n{second}"
    assert errors(text) == [f"line 4: {message}"]


def test_second_leader():
    text = BASE + "leader anna choir\nleader anna choir\njoin anna choir"
    assert errors(text) == ["line 4: leader of choir already set"]


def test_faulty_lines_declare_nothing_and_errors_are_sorted():
    text = 'join bob choir\nmember anna Anna\n' + BASE
    assert errors(text) == ["line 1: unknown member bob",
                            "line 2: bad statement"]


def test_comments_blank_lines_and_note_as_id():
    text = '# "x\n\n  member   note "Bob #1"# since "1998\n'
    assert out("print", text) == ['member note "Bob #1"']
    assert out("check", text) == ["ok"]
