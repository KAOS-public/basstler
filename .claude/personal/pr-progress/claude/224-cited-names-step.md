**Plan** (#224, pieces 8 and 9)
- each notes read and fetch once in a session start, in one process

**Done**
- merged: #718, and with it #673, #601, #603, #604, #605 (piece 8)
- #616 rebuilt on main as 23e39a9c: Linux suites green (7424 passed), one Python start fewer; Windows not run at this head
- follow-ups on branch claude/224-kept-answers at 3eb53dda: Linux green; Windows red on one new test, fixed locally in 58e17634
- #620 measured against #616: no gain; advice is to close #615, #618, #619, #620

**Next**
- push the Windows fix and run Windows once the judge has read the branch
- a decision on the 90 s limit of the tests' silent server, which one test nearly reaches on Windows
- a decision on closing #615, #618, #619, #620; nothing more is built on them
