import pytest

from test_all_errors import assert_reports, run

PIZZA = (
    "# Pizza\nserves: 2\n- @ dough: 2\n- Flour: 10 g\n- @Sauce: 1 ?\n"
    "# Dough\nserves: 4\n- flour: 1 kg\n- salt\n- @Sauce: 4\n"
    "# Sauce\nserves: 2\n- tomato: 3\n- basil ?\n"
)


def answer(monkeypatch, capsys, arguments, text=PIZZA):
    exit_code, lines = run(monkeypatch, capsys, arguments, text)
    assert exit_code == 0
    return lines


@pytest.mark.parametrize(
    "arguments, lines",
    [
        (
            ["show", "--only", "Pizza"],
            ["# Pizza", "serves: 2", "- @dough: 2", "- Flour: 10 g", "- @Sauce: 1 ?"],
        ),
        (
            ["scale", "3", "--only", "Pizza"],
            ["# Pizza", "serves: 3", "- @dough: 3", "- Flour: 15 g", "- @Sauce: 1.5 ?"],
        ),
        (
            ["json", "--only", "Pizza"],
            [
                '[{"title":"Pizza","serves":2,"ingredients":['
                '{"recipe":"dough","amount":2},'
                '{"name":"Flour","amount":10,"unit":"g"},'
                '{"recipe":"Sauce","amount":1,"optional":true}],"steps":[]}]'
            ],
        ),
        (["names", "--only", "Pizza"], ["basil", "Flour", "salt", "tomato"]),
        # Dough: half of it; Sauce: 2 servings through Dough, so once.
        (["buy", "--only", "Pizza"], ["Flour: 510 g", "salt", "tomato: 3"]),
        (
            ["buy", "--only", "Pizza", "--all"],
            ["basil", "Flour: 510 g", "salt", "tomato: 4.5"],
        ),
        # Every recipe counts on its own too: Pizza, Dough and Sauce.
        (["buy"], ["Flour: 1.51 kg", "salt", "tomato: 12"]),
    ],
)
def test_commands(monkeypatch, capsys, arguments, lines):
    assert answer(monkeypatch, capsys, arguments) == lines


def test_all_an_optional_line_brings_is_optional(monkeypatch, capsys):
    text = "# A\n- @B: 1 ?\n# B\nserves: 1\n- @C: 1\n# C\nserves: 1\n- x"
    assert answer(monkeypatch, capsys, ["buy", "--only", "A"], text) == ["nothing"]


def test_any_depth_and_many_ways(monkeypatch, capsys):
    count = 1500
    text = "".join(
        f"# r{i}\nserves: 2\n- @r{i + 1}: 1\n- @r{i + 1}: 1\n" for i in range(count)
    ) + f"# r{count}\nserves: 1\n- egg: 1"
    lines = answer(monkeypatch, capsys, ["buy", "--only", "r0"], text)
    assert lines == ["egg: 2"]


# Each line is tried in A, which has no serves, like B.
@pytest.mark.parametrize(
    "line, message",
    [
        ("- @", "missing name"),
        ("- @ : 2", "missing name"),
        ("- @ ?", "missing name"),
        ("- @B", "bad amount"),
        ("- @B: 2 g", "bad amount"),
        ("- @B: 0", "bad amount"),
        ("- @Z", "bad amount"),
        ("- @Z: 1", "unknown recipe"),
        ("- @B: 1", "no serves"),
        ("- @A: 1", "no serves"),
    ],
)
def test_wrong_lines(monkeypatch, capsys, line, message):
    text = f"# A\n{line}\n# B"
    result = run(monkeypatch, capsys, ["check"], text)
    assert result == (1, [f"line 2: {message}"])


# Circles, and how they go with the other messages.
@pytest.mark.parametrize(
    "text, messages",
    [
        ("# A\nserves: 1\n- @a: 1", ["3: circular recipe"]),
        # Lines that lead into a circle are not on it.
        (
            "# X\n- @A: 1\n# A\nserves: 1\n- @B: 1 ?\n# B\nserves: 1\n- @A: 1\nbad",
            ["5: circular recipe", "8: circular recipe", "9: unknown line"],
        ),
        # A wrong line closes no circle.
        ("# A\n- @B: 1\n# B\nserves: 1\n- @A: 1", ["5: no serves"]),
        ("# A\nserves: 1\n- @B: 1\n# B\nserves: 1\n- @A: 1 g", ["6: bad amount"]),
        # What a wrong line says is not used.
        ("# A\n- @B: 1\n# B\nserves: x", ["2: no serves", "4: bad value"]),
        ("# A\n#\nserves: 1\n- @A: 1", ["2: missing text", "4: no serves"]),
    ],
)
def test_errors_in_text_order(monkeypatch, capsys, text, messages):
    assert_reports(monkeypatch, capsys, text, messages)
