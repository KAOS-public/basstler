import io
import subprocess
import sys
from pathlib import Path

import pytest

import main

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(*arguments, text=b""):
    command = [sys.executable, str(MAIN), *arguments]
    return subprocess.run(command, input=text, capture_output=True)


@pytest.mark.parametrize(
    "command, text, output",
    [
        ("check", b"# Soup\n- water\n> Boil it.\n", b"ok\n"),
        ("check", b"", b"ok\n"),
        ("titles", b"# Soup\n- water\n# Tea\n", b"Soup\nTea\n"),
        ("titles", b"\n \n", b"nothing\n"),
        ("titles", "# Crème\n".encode(), "Crème\n".encode()),
        ("titles", b"# Cr\xe8me\n", b"Cr\xe8me\n"),
        ("show", b"", b"nothing\n"),
        ("show", b"# Tea\n", b"# Tea\n"),
        (
            "show",
            b"\n#Soup\n>Boil it.\n-water :2  l\n\n- salt\n> Serve.\n#  Egg\n-egg:3\n",
            b"# Soup\n- water: 2 l\n- salt\n> Boil it.\n> Serve.\n"
            b"\n# Egg\n- egg: 3\n",
        ),
        (
            "show",
            b"# Cake\n- milk: 0.5 l\n- butter: 1/2 cup\n- sugar: 1 1/2 cup\n",
            b"# Cake\n- milk: 0.5 l\n- butter: 0.5 cup\n- sugar: 1.5 cup\n",
        ),
        ("check", b"# Cake\n- milk: 0.5 l\n- sugar: 1 1/2\n", b"ok\n"),
        ("show", b"# Cr\xe8me\n- \xe9: 1\n", b"# Cr\xe8me\n- \xe9: 1\n"),
        ("check", b"# Soup\nserves: 4\n- water: 2 l\n", b"ok\n"),
        (
            "show",
            b"# Soup\n\n \tserves \t:\t 4 \t\n- water: 2 l\n# Tea\nserves:1\n",
            b"# Soup\nserves: 4\n- water: 2 l\n\n# Tea\nserves: 1\n",
        ),
        ("titles", b"# Soup\nserves: 4\n", b"Soup\n"),
        ("names", b"# Soup\nserves: 4\n- salt\n", b"salt\n"),
        ("buy", b"# Soup\nserves: 4\n- egg: 1\n", b"egg: 1\n"),
        ("names", b"", b"nothing\n"),
        ("names", b"# Tea\n> Steep.\n# Soup\n", b"nothing\n"),
        (
            "names",
            b"# Soup\n- water: 1 l\n- Salt\n# Tea\n- WATER: 2 cup\n- salt: 3\n",
            b"Salt\nwater\n",
        ),
        ("names", b"# A\n- Olive \t Oil\n- olive oil\n", b"Olive Oil\n"),
        (
            "names",
            "# A\n- zest\n- \u00c9clair\n- ab\n- _x\n- a b\n- B\n- a\n"
            "# B\n- \u00e4pple\n".encode(),
            "_x\na\na b\nab\nB\nzest\n\u00e4pple\n\u00c9clair\n".encode(),
        ),
        (
            "names",
            "# A\n- Stra\u00dfe\n- STRASSE\n".encode(),
            "STRASSE\nStra\u00dfe\n".encode(),
        ),
        ("names", b"# A\n- \xe9\n- z\n", b"z\n\xe9\n"),
        ("buy", b"", b"nothing\n"),
        ("buy", b"# Tea\n> Steep.\n", b"nothing\n"),
        (
            "buy",
            b"# Soup\n- water: 2 l\n- salt\n- egg: 1\n"
            b"# Cake\n- flour: 1/2 kg\n- egg: 3\n- water: 1 cup\n- salt: 2 g\n",
            b"egg: 4\nflour: 500 g\nsalt: 2 g\nwater: 1 cup\nwater: 2 l\n",
        ),
        ("buy", b"# A\n- \xe9: 1\n- \xe9: 2\n", b"\xe9: 3\n"),
        (
            "buy",
            b"# Bread\n- flour: 1 kg\n- flour: 250 g\n- milk: 1/4 l\n- oil: 2 spoon\n",
            b"flour: 1.25 kg\nmilk: 250 ml\noil: 2 spoon\n",
        ),
        ("buy", b"# A\n- x: 999.999 g\n", b"x: 1000 g\n"),
        (
            "show",
            b"# A\n- x: 1500 g\n- y: 0.5 l\n",
            b"# A\n- x: 1500 g\n- y: 0.5 l\n",
        ),
        ("show", b"# Soup\ntime: 90 min\n", b"# Soup\ntime: 1 h 30 min\n"),
        (
            "show",
            b"# Soup\ntime:2 h\nserves: 4\n- salt\n",
            b"# Soup\ntime: 2 h\nserves: 4\n- salt\n",
        ),
        (
            "time",
            b"# Soup\ntime: 90 min\n# Tea\n# Green  Cake\ntime: 45 min\n",
            b"Soup: 1 h 30 min\nGreen Cake: 45 min\ntotal: 2 h 15 min\n",
        ),
        ("time", b"# A\ntime: 30 h\n", b"A: 30 h\ntotal: 30 h\n"),
        (
            "time",
            b"# A\ntime: 30 min\n# B\ntime: 30 min\n",
            b"A: 30 min\nB: 30 min\ntotal: 1 h\n",
        ),
        ("time", b"# Soup\nserves: 4\n", b"nothing\n"),
        ("time", b"", b"nothing\n"),
        ("json", b"", b"[]\n"),
        ("json", b" \n\t\n", b"[]\n"),
        (
            "json",
            b"# Soup\ntime: 1 h 30 min\nserves: 4\n- water: 1 1/2 l\n- salt\n"
            b"> Boil it.\n",
            b'[{"title":"Soup","serves":4,"time":90,"ingredients":'
            b'[{"name":"water","amount":1.5,"unit":"l"},{"name":"salt"}],'
            b'"steps":["Boil it."]}]\n',
        ),
        (
            "json",
            b"# Tea\n# Egg\n- egg: 3\n",
            b'[{"title":"Tea","ingredients":[],"steps":[]},'
            b'{"title":"Egg","ingredients":[{"name":"egg","amount":3}],'
            b'"steps":[]}]\n',
        ),
    ],
)
def test_good_text(command, text, output):
    result = run(command, text=text)
    assert (result.stdout, result.returncode) == (output, 0)


@pytest.mark.parametrize(
    "command", ["check", "titles", "show", "names", "buy", "time", "json"]
)
@pytest.mark.parametrize(
    "text, output",
    [
        (b"# Soup\nwater\n", b"line 2: unknown line\n"),
        (b"# Soup\nserves: 0\n", b"line 2: bad value\n"),
        (b"# Olive  Oil\n# olive oil\n", b"line 2: duplicate title\n"),
    ],
)
def test_wrong_text_prints_only_the_error(command, text, output):
    result = run(command, text=text)
    assert result.stdout == output
    assert result.returncode == 1


@pytest.mark.parametrize(
    "arguments, message",
    [
        ((), b"missing command"),
        (("bake",), b"unknown command bake"),
        (("bake", "bread"), b"unknown command bake"),
        (("",), b"unknown command "),
        ((b"b\xe8ke",), b"unknown command b\xe8ke"),
        (("check", "titles"), b"too many arguments"),
        (("titles", "Soup"), b"too many arguments"),
        (("show", ""), b"too many arguments"),
        (("names", "salt"), b"too many arguments"),
        (("buy", "salt"), b"bad argument"),
        (("time", "Soup"), b"too many arguments"),
        (("json", "Soup"), b"too many arguments"),
    ],
)
@pytest.mark.parametrize("text", [b"# Soup\n", b"water\n"])
def test_wrong_call(arguments, message, text):
    result = run(*arguments, text=text)
    assert (result.stdout, result.returncode) == (b"", 2)
    assert result.stderr == b"usage: " + message + b"\n"


def _read_digit(word):
    if not word.isdigit():
        raise main.UsageError(f"bad digit {word}")
    return int(word)


def _pick(recipes, first, second):
    """A stand-in for a command that takes arguments and needs recipes."""
    if len(recipes) < first + second:
        raise main.CannotError("too few recipes")
    return ["picked"]


def call_pick(monkeypatch, capsysbinary, arguments, text):
    command = main.Command(_pick, (_read_digit, _read_digit))
    monkeypatch.setitem(main.COMMANDS, "pick", command)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(text)))
    code = main.main(["pick", *arguments])
    return code, *capsysbinary.readouterr()


@pytest.mark.parametrize(
    "arguments, message",
    [
        ([], b"missing argument"),
        (["x"], b"missing argument"),
        (["x", "y", "z"], b"too many arguments"),
        (["x", "y"], b"bad digit x"),
        (["1", "y"], b"bad digit y"),
    ],
)
@pytest.mark.parametrize("text", [b"", b"water\n"])
def test_wrong_arguments(monkeypatch, capsysbinary, arguments, message, text):
    result = call_pick(monkeypatch, capsysbinary, arguments, text)
    assert result == (2, b"", b"usage: " + message + b"\n")


@pytest.mark.parametrize(
    "text, code, output",
    [
        (b"water\n", 1, b"line 1: unknown line\n"),
        (b"# Soup\n", 3, b"cannot: too few recipes\n"),
        (b"# Soup\n# Tea\n", 0, b"picked\n"),
    ],
)
def test_text_and_need(monkeypatch, capsysbinary, text, code, output):
    result = call_pick(monkeypatch, capsysbinary, ["1", "1"], text)
    assert result == (code, output, b"")


@pytest.mark.parametrize(
    "command, output",
    [
        ("titles", b"Green Soup\n"),
        ("show", b"# Green Soup\n- Olive Oil\n- olive oil: 1\n> Boil  it.\n"),
    ],
)
def test_names_are_printed_with_single_spaces(command, output):
    text = b"# Green \t Soup\n- Olive  Oil\n- olive\toil: 1\n> Boil  it.\n"
    result = run(command, text=text)
    assert (result.stdout, result.returncode) == (output, 0)


@pytest.mark.parametrize(
    "servings, text, output",
    [
        (
            "6",
            b"# Soup\nserves: 4\n- water: 1 l\n- salt\n",
            b"# Soup\nserves: 6\n- water: 1.5 l\n- salt\n",
        ),
        (
            "3",
            b"# Soup\nserves: 2\n- water: 1 1/2 l\n> Boil 2 l.\n"
            b"# Egg\nserves: 9\n- egg: 1\n",
            b"# Soup\nserves: 3\n- water: 2.25 l\n> Boil 2 l.\n"
            b"\n# Egg\nserves: 3\n- egg: 0.33\n",
        ),
        # Only the result is rounded, and never to 0.
        ("300", b"# A\nserves: 3\n- x: 0.001\n", b"# A\nserves: 300\n- x: 0.1\n"),
        ("1", b"# A\nserves: 1000\n- x: 1\n", b"# A\nserves: 1\n- x: 0.01\n"),
        (
            "1" + "0" * 5000,
            b"# A\nserves: 1\n- x: 2\n",
            b"# A\nserves: 1" + b"0" * 5000 + b"\n- x: 2" + b"0" * 5000 + b"\n",
        ),
        ("2", b"", b"nothing\n"),
    ],
)
def test_scale(servings, text, output):
    result = run("scale", servings, text=text)
    assert (result.stdout, result.returncode) == (output, 0)


@pytest.mark.parametrize(
    "text, code, output",
    [
        (
            b"# A\nserves: 1\n# Green  Soup\n# Tea\n",
            3,
            b"cannot: no serves in Green Soup\n",
        ),
        (b"# Tea\nwater\n", 1, b"line 2: unknown line\n"),
    ],
)
def test_scale_bad_text(text, code, output):
    result = run("scale", "2", text=text)
    assert (result.stdout, result.returncode) == (output, code)


@pytest.mark.parametrize(
    "arguments, message",
    [
        *(
            ((word,), b"bad servings")
            for word in ["", "0", "06", " 6", "6 ", "6\n", "+6", "-1", "1.5"]
            + ["1/2", "1_0", "six", "\u0666", b"\xe8"]
        ),
        ((), b"missing argument"),
        (("2", "3"), b"too many arguments"),
    ],
)
def test_scale_wrong_call(arguments, message):
    result = run("scale", *arguments, text=b"water\n")
    assert (result.stdout, result.returncode) == (b"", 2)
    assert result.stderr == b"usage: " + message + b"\n"


def test_scale_keeps_the_time():
    result = run("scale", "4", text=b"# A\nserves: 2\ntime: 61 min\n- x: 1\n")
    assert result.stdout == b"# A\nserves: 4\ntime: 1 h 1 min\n- x: 2\n"
