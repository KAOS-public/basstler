# Working on this project

- Python 3 and its standard library only; tests use pytest and stand in `tests/`.
- Keep the code clear and easy to change: small functions with telling names, no copied code. No function has a complexity above 10 (1 plus its branches), and no run of 5 or more equal lines stands in the code twice.
- Every change comes as one new requirement. What was required earlier stays in force unless the new requirement changes it. You see each requirement only once.
- Add or change tests for every change, and run all tests before you finish.
- Do not use git; your work is saved for you.

## The statements

`statements.md` holds everything that must be true of this program, and the design decisions, as short named statements. You write and maintain it.

- Read it before you change anything.
- Write down every rule of the new requirement as one or more statements: a name and the text, exact enough that someone who never saw the requirement could build the same behaviour.
- When a rule holds for every command, also for those added later, mark it `standing`, and list below it for each command of the program how the rule shows there, or why it does not concern that command. When you add a command, go through all standing statements and add it.
- When a new requirement changes an old statement, change the statement and add the reason to it.
- Before you finish, compare the program with the statements.
