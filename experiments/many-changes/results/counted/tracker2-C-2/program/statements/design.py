"""Design decisions."""

import ast
import sys
from pathlib import Path

from kit import statement

ROOT = Path(__file__).resolve().parent.parent

standard_library = statement(
    "standard-library",
    "The program is Python 3 and imports only the standard library and its own modules; it is started with "
    "`python3 main.py`.")


@standard_library.case()
def imports_nothing_from_outside(run):
    own = {path.stem for path in ROOT.glob("*.py")}
    for path in ROOT.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                modules = [node.module] if isinstance(node, ast.ImportFrom) else [alias.name for alias in node.names]
                assert {m.split(".")[0] for m in modules} <= own | sys.stdlib_module_names, path.name


layout = statement(
    "layout",
    'main.py only reads and writes lines. commands.py has one function per command, entered in `COMMANDS` under '
    'the name used in `do`; it returns the fields to add to `ok` true. items.py holds the items, their journals, '
    'the users with their roles, who watches which item and the notices of each user, the sprints with their capacities and whether protection is on (`in_use` there '
    'gives the items that are not archived, for lists and counts; `with_archived` all of them); `shown` there '
    'gives the fields of an item that `show` answers with. recording.py runs every command (of `bulk`, each '
    'command that it gives, see `carried_out`) through `recorded`, which compares `shown` of each item before and '
    'after and writes the journal with `record` in items.py, which also sends the notices to the watchers, so no '
    'command writes entries or notices itself; a value that `shown` gives must be a copy '
    'that later commands do not alter. A command is refused by raising `Refused(code)` (refusal.py) before '
    'anything is changed; only `sprint_full` is found afterwards: `recorded` compares `sprint_hours` before and '
    'after every command (also a later one, which so need not do anything for it), calls `check_room_in_sprints` '
    'and puts everything back with `all_or_nothing` when that refuses. each function checks its values first, then '
    'that the item exists, then the user (`check_user`, `get_user`), then the sprint (`check_sprint`, which refuses closed sprints; only `sprint` uses '
    '`check_added_sprint`), then that a '
    'name is not in use, then that no item is archived (`get_in_use`, `check_in_use`, `check_new_open_part`), then '
    'its state, which gives the error order. A command reads a title or other required text with `text_of`, a '
    'label with `label_of`, a user with `user_of` or `assignee_of`, the name of a sprint with `sprint_of` or '
    '`planned_sprint_of` (where null means none), and passes a name under which it adds something through '
    '`new_name`. A `set_` command changes its value with `set_value`, which answers `before`. A command changes '
    'the state of an item only with `change_state`, which refuses with `blocked` and `open_parts`, and calls '
    '`check_more_work` in items.py before it gives a user one more item that is `doing` (`change_state` and '
    '`assign` do), which refuses with `too_much_work`; it gives an item a new blocker only with `add_blocker`, '
    'which refuses with `wrong_state` and `cycle`; `leads_to` and `waits_for_open_item` in items.py follow the '
    'blockers. A command that changes several items makes every check before its first change (`merge` does so '
    'with `check_merge`, using `check_takes_blocker`, the state rule of `add_blocker`); `waiting_for` and '
    '`parts_of` in items.py give the items that wait for an item and its parts, also archived ones. `set_parent` '
    'refuses with `cycle` after following `chain_up` in items.py, and `recorded` calls `reopen_over_open_parts` '
    'there after each command, before it compares. Every list of items in an answer is built with `item_list`. '
    'Each optional condition of `search` besides `state` is a function in `SEARCH_CONDITIONS`, which checks its '
    'value and returns the test of an item; the one for the user stands last. A command that only reads and '
    'answers with a list is entered as `with_first(<name of the list field>, handler)`, which checks `first` and '
    'cuts the list. Every sum of estimates, and every limit on them, takes its hours from `counted_hours` in '
    'items.py, which leaves out done items. Every percentage is computed with `percentage`. `bulk` gives only the '
    'commands named in `ON_AN_ITEM` in commands.py (every command with a field `item` that does not only read is '
    'entered there) and undoes them with `all_or_nothing` in items.py when one is refused; the refusal carries the '
    'further field `item`. protection.py decides before a command runs whether it is allowed (`check_allowed`) and '
    'reads `by` (`giver_of`); a command that only reads is named in `READING_ONLY` there, every other one is '
    'protected without being named anywhere.')


@layout.case()
def commands_are_answered_from_the_table(run):
    source = (ROOT / "commands.py").read_text(encoding="utf-8")
    table = next(node.value for node in ast.parse(source).body
                 if isinstance(node, ast.Assign) and node.targets[0].id == "COMMANDS")
    names = [key.value for key in table.keys]
    answers = run([{"do": name, "title": "a", "item": 1} for name in names])
    assert all(answer.get("error") != "unknown_command" for answer in answers)
