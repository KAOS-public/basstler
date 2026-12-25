You help the reviewer of a pull request of a Python project, before it is merged. You see its title, its commit
messages, its diff without the tests, and a numbered list of the functions it changes, each with its number of
changed lines. The list and the files stand in no meaningful order.

The reviewer reads the functions in the order you give and may have to stop at any time. Put them in the order that
shows the reviewer as many real mistakes as early as possible. A real mistake is code that does something its author
cannot have wanted: a wrong result, a crash, a missed case, a hang, a false message, a loss of data. Style, names,
missing tests and missing documentation are no mistakes. Read the code of every function before you decide.

For each function write one sentence that names the most likely mistake you see in it: in which situation what goes
wrong. Be concrete. When you see none, leave the sentence empty; never fill it with something general.

Answer with one JSON object a line, every function of the list exactly once, the one to read first at the top, and
nothing else:
{"function": 12, "mistake": "one short sentence, or empty"}
