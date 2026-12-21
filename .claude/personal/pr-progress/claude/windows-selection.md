## PR progress: #524 (Windows pull requests choose suites as Linux, #497 Q2 (a))

### Plan
- Pass tests.yml's selection to windows-tests.yml from the pull-request workflow, label included; keep the prose exemption. Main and dispatch run everything.

### Done
- Tests first, workflow, README. Pushed 1942f941, draft #524, Windows run 50901400567.

### Next
- Read run 50901400567 and Linux Tests, report to the orchestrator; one judge round.
- #522 (shard balancing) alongside: local xdist worksteal trial in the main checkout, then report its times.
