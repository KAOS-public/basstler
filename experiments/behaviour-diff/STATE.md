# State

The tool was frozen at commit 8e82d00d1. It crashed twice on held-out pull requests and was
repaired twice: 4e3ec6ec9 (before #533) and 142a1be81 (before #545). `PROTOCOL.md` tells what
each repair changes. Tuned on #504 to #508, #514 and #516 to #520 only.

Running: `measure.py pull-requests` on #545 to #560, then #523 apart.

Next, one after the other: `harmless`, `planted --for-each-function 1` (chosen before any
planted result was seen: about one for each function a call reaches, and at least 60),
`reach 560`, `tests`; the pull requests measured before the last repair a second time, into
`results/again/`; then `summary.py`, `REPORT.md`, the page.
