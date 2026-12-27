**Plan**
- Bring #490 back onto main and get it merged.

**Done**
- Merged main (dea4cf554) in 5e4a0dfd8, pushed: main's design kept, this branch's behaviour ported onto it. Every suite passes on neem-4.

**Next**
- CI of 5e4a0dfd8 to the end; fix what fails.
- Ask whether `TriageSummary` and `RenameCandidates.add_all`, which only tests use, can go.
- #491, #492, #494, #495 and #238 are stacked on this branch and need the next maintenance pass.
