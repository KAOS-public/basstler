# Working on this project

- Python 3 and its standard library only; tests use pytest and stand in `tests/`.
- Keep the code clear and easy to change: small functions with telling names, no copied code. No function has a complexity above 10 (1 plus its branches), and no run of 5 or more equal lines stands in the code twice.
- Every change comes as one new requirement. What was required earlier stays in force unless the new requirement changes it. You see each requirement only once.
- Behaviour that a statement checks needs no further test. Add tests only for what the statements do not show, and run all tests before you finish.
- Do not use git; your work is saved for you.

## The statements

The Python files in `statements/` hold everything that must be true of this program, and the design decisions, as short named statements that a program checks. You write and maintain them.

- Read them before you change anything.
- Write down every rule of the new requirement as one or more statements: a name, the text, exact enough that someone who never saw the requirement could build the same behaviour, and cases that show it by running the program.
- When a rule holds for every command, also for those added later, make it a `standing` statement. It needs a case, or an exemption with a reason, for every command of the program.
- When a new requirement changes an old statement, change the statement and add a line `<name>: <reason>` to `statements/reasons.txt`.
- `python3 /checker/check.py` checks everything. It runs by itself when you finish, and refuses the change when a case fails, when a standing statement says nothing about a command, when an old statement or case was changed or removed without a reason, or when the code breaks the two code rules above. Then repair the program, or, when the requirement asks for it, the statement.

The form of a statement file:

```python
from kit import standing, statement

greeting = statement("greeting", "`greet` answers with `text`, the word hello and the name.")

@greeting.case()
def greets_by_name(run):
    # run starts the program afresh, gives it the commands and returns the list of its answers
    assert run([{"do": "greet", "name": "ann"}])[-1] == {"ok": True, "text": "hello ann"}

counted = standing("counted", "Every accepted command raises the counter that `count` answers by one.")

@counted.case("greet")
def greet_is_counted(run):
    assert run([{"do": "greet", "name": "ann"}, {"do": "count"}])[-1]["count"] == 1

counted.exempt_command("count", "it only reads")
```
