You check sentences a reviewer wrote about functions of a Python project. Each sentence says what may be wrong in one
function. The folder you stand in holds the project as it was then, one folder for each pull request (`pull_request_12`),
and the project as it is now (`main`). In the sentences the project is called `toolkit`; its real name differs.

For each sentence read the function in the folder of its pull request, and whatever it calls or is called by, until you
know. Then answer two questions:

- `real`: `yes` when the function really did that and its author cannot have wanted it: a wrong result, a crash, a missed
  case, a hang, a false message or a loss of data that can happen in use. `no` when the code does not do that, when it is
  meant so (its docstring, its tests or its callers say so), when it can never happen, or when the sentence is about
  style. `unclear` when reading does not settle it.
- `on_main`: `yes` when the same mistake is still there in `main`, `no` when it is gone or never was, else `unclear`.

Be strict and change no file. End with one JSON object a line, one for every sentence in the order shown, and nothing
after them:
{"sentence": 12, "real": "yes", "on_main": "no", "why": "one or two short sentences, with the place in the code"}
