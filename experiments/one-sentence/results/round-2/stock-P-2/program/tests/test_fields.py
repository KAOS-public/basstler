import commands
from fields import carry_out
from shop import Shop


def test_carry_out_runs_all_entries_in_order():
    seen = []
    assert carry_out([1, 2, 3], lambda entry: seen.append(entry) or {"ok": 0}) is None
    assert seen == [1, 2, 3]


def test_carry_out_stops_at_the_first_error_and_adds_its_line():
    seen = []

    def run_entry(entry):
        seen.append(entry)
        return {"error": "odd"} if entry % 2 else {"ok": 0}

    assert carry_out([2, 3, 5], run_entry) == {"error": "odd", "line": 2}
    assert seen == [2, 3]


def test_error_answer_of_any_command_changes_nothing(monkeypatch):
    def write_then_fail(shop, request):
        shop.stock.add("tea", "shelf", 1)
        return {"error": "failed"}

    command = commands.Command(write_then_fail, {}, changes=True)
    monkeypatch.setitem(commands.COMMANDS, "fail", command)
    shop = Shop()
    assert commands.answer(shop, {"do": "fail"}) == {"error": "failed"}
    assert shop.stock.count("tea", "shelf") == 0
    assert shop.history.undo() is None
