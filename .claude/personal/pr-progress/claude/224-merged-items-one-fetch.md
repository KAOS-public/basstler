**Plan** (#224, piece 8: #600, #639, #673 on #559; then #601, #603, #604, #605 rebuilt on what landed)
- each notes read and fetch once in a session start, in one process

**Done**
- #600 (7b3b480f), #639 (845b7f64): #559 and main d8c9334c merged up; suites green at #639 (6566 passed)
- #673 replaces #602: git's own low-speed limit; hook tests green (101)
- #602, #640, #641 closed

**Next**
- judge reads #673; #601's test change waits for the owner's answer
- after the reset: rebuild #603, #604, #605 without #602, #640 and #641, then piece 9
