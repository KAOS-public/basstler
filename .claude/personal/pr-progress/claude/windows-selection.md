## PR progress: #524 (Windows pull requests choose suites as Linux, #497 Q2 (a))

### Plan
- Pass tests.yml's selection to windows-tests.yml from the pull-request workflow, label included; keep the prose exemption. Main and dispatch run everything.

### Done
- Tests first, workflow, README. Pushed 1942f941, draft #524, Windows run 50901400567.
- Green at 1942f941 on Linux and Windows (11.6/19.5/11.2/16.5 min); reported to the orchestrator.

### Next
- One judge round. When marked ready, read the pull request's own Windows run: the first use of the choice on a Windows runner.
