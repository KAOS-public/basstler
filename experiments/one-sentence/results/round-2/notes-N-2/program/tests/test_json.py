import json

import pytest

from test_main import run


def assert_prints(text, line):
    assert run("json", text.encode()) == (f"{line}\n".encode(), 0)


def test_json_example():
    text = "# Soup\nserves: 4\ntime: 1 h 30 min\n- water: 1 1/2 l\n- salt\n> Boil it.\n"
    line = (
        '[{"title":"Soup","serves":4,"time":90,"ingredients":'
        '[{"name":"water","amount":1.5,"unit":"l"},{"name":"salt"}],'
        '"steps":["Boil it."]}]'
    )
    assert_prints(text, line)


def test_json_keys_and_recipes_keep_their_order():
    text = "# B\ntime: 2 h\nserves: 1\n- egg: 3\n# A\n"
    line = (
        '[{"title":"B","serves":1,"time":120,"ingredients":'
        '[{"name":"egg","amount":3}],"steps":[]},'
        '{"title":"A","ingredients":[],"steps":[]}]'
    )
    assert_prints(text, line)


@pytest.mark.parametrize("text", ["", "\n \t\n"])
def test_json_without_recipes(text):
    assert_prints(text, "[]")


@pytest.mark.parametrize(
    "written, printed",
    [
        ("2.50", "2.5"),
        ("1/3", "0.33"),
        ("1/8", "0.13"),
        ("4/2", "2"),
        ("0.001", "0.01"),
        ("12345678901234567890.25", "12345678901234567890.25"),
        ("9" * 5000, "9" * 5000),
    ],
)
def test_json_amounts_have_the_digits_of_show(written, printed):
    line = (
        '[{"title":"A","ingredients":[{"name":"x","amount":'
        f'{printed}}}],"steps":[]}}]'
    )
    assert_prints(f"# A\n- x: {written}", line)


def test_json_escapes_strings():
    text = '# Say "hi"\n- a\\b\n> x\t"y" \\n é /'
    line = (
        r'[{"title":"Say \"hi\"","ingredients":[{"name":"a\\b"}],'
        r'"steps":["x\t\"y\" \\n é /"]}]'
    )
    assert_prints(text, line)
    assert json.loads(line)[0]["steps"] == ['x\t"y" \\n é /']


def test_json_leaves_all_other_characters():
    data = b"# A\n> \r\x01\x7f\xff\xe2\x80\xa8.\n"
    line = b'[{"title":"A","ingredients":[],"steps":["\r\x01\x7f\xff\xe2\x80\xa8."]}]\n'
    assert run("json", data) == (line, 0)


def test_json_names_have_single_spaces_and_their_own_spelling():
    text = "#  Apple \t PIE\n- Olive   Oil\n- olive\toil"
    line = (
        '[{"title":"Apple PIE","ingredients":'
        '[{"name":"Olive Oil"},{"name":"olive oil"}],"steps":[]}]'
    )
    assert_prints(text, line)
