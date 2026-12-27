**Plan**
- Bring #490 back onto main and get it merged.

**Done**
- Merged main in 5e4a0dfd8; review answered and test-only code removed up to f99747536. CI's Linux test matrix passes on neem-4.

**Next**
- CI of f99747536 to the end; fix what fails.
- The review thread on `ObjectStream.__getstate__` waits for the reviewer.
- #491, #492, #494 and #495 need the next maintenance pass. #492 and #495 have to add `TriageSummary` back, #494 and #495 `RenameCandidates.add_all`.
