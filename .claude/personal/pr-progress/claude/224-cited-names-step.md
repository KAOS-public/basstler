**Plan** (#224, pieces 8 and 9)
- each notes read and fetch once in a session start, in one process

**Done**
- merged: #718, and with it #673, #601, #603, #604, #605 (piece 8); #616 (cited names step), main 74d5a692
- #620 measured against #616: no gain
- branch claude/setting-with-any-bytes at 4c067a8f, no pull request: git_value reads settings of any bytes; Linux suites green (7425 passed), merges cleanly into main 74d5a692
- branch claude/unused-commands-removed at 8280f592, no pull request: command lines and shell variables only tests used; affected Linux suites green (6450 passed), merges cleanly with claude/landing-batch-10 a83730de

**Next**
- the orchestrator's decision on both branches (Windows not run on either); NOTES_REMOTE_SOURCE is in use and stays
- the owner's answer on closing #615, #618, #619, #620; nothing more is built on them
