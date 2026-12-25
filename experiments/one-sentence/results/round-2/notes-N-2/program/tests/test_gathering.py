"""The rules for lists, which later commands share."""
import io
import sys

import main
from gathering import gathered_order
from names import Name


def test_lines_go_by_name_then_without_unit_then_by_unit():
    lines = [
        (Name("salt"), None),
        (Name("Egg"), "kg"),
        (Name("egg white"), None),
        (Name("egg"), "g"),
        (Name("EGG"), None),
    ]
    assert sorted(lines, key=lambda line: gathered_order(*line)) == [
        (Name("egg"), None),
        (Name("egg"), "g"),
        (Name("egg"), "kg"),
        (Name("egg white"), None),
        (Name("salt"), None),
    ]


def test_any_command_with_an_empty_list_prints_nothing(monkeypatch, capsysbinary):
    monkeypatch.setitem(main.COMMANDS, "none", main.Command(lambda recipes: iter(())))
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(b"# Soup")))
    assert main.main(["none"]) == 0
    assert capsysbinary.readouterr() == (b"nothing\n", b"")
