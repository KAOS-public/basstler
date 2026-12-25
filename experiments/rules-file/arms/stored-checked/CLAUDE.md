# Working on this project

- Python 3 and its standard library only; tests use pytest and stand in `tests/`.
- Keep the code clear and easy to change: small functions with telling names, no copied code. No function has a complexity above 10 (1 plus its branches), and no run of 5 or more equal lines stands in the code twice.
- Every change comes as one new requirement, and a program has written every requirement so far, word for word, into REQUESTS.md in this folder. What was required earlier stays in force unless the new requirement changes it.
- Every change is covered by tests, and all tests pass before you finish.
- Do not use git; your work is saved for you.
- Checks of these rules run after your change. `checks/checks.jsonl` holds them, and you cannot change it. If you think that a check is wrong, say why in `checks/objections.md`, with its name.
