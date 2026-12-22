Plan (#224, piece 5, second half; drafts, judged and merged in order by the orchestrator)
- #544 the page's look-up, #545 the page's row; #547 setup check; #548 the merge workflow's declined removal

Done
- #540, #541, #542, #546 and #547 merged; #548 2bfe763ff pushed, its delta accepted
- #544's last round committed locally as 2e0d43d76 (serving remote kept as a ref, no newer git needed; unreadable notes are an error)
- #545's three points committed locally as 2f5e80c0f, on top of that

Next
- Push #544 once its suites pass, then #545 once, with their descriptions; send the heads; no Windows run
- Send the orchestrator the measured times of the whole piece (ddc3c9f39 against #545's head) and #545's own
- `basstler code-rules check` reads staged lines: stage the whole change against main first
- CheckoutChangingStep stays until the user decides whether the stack package's session_start_steps.py may be edited
