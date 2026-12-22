Plan (#224, piece 5, second half; drafts, judged and merged in order by the orchestrator)
- #544 the page's look-up, #545 the page's row; #547 setup check; #548 the merge workflow's declined removal

Done
- #540, #541, #542 and #546 merged; #545 4ff439a5f (being judged) and #547 605fc62e8 pushed
- #548's corrections committed locally as 7d616431c
- #544 round 2 (the serving remote kept as a ref by an atomic fetch) committed locally as 2e6481a40

Next
- Push #548, then #544, each once its suites pass; patch the descriptions, send the heads; no Windows run
- Merge #544 into #545 only once the orchestrator passes its verdict on
- `basstler code-rules check` reads staged lines: stage the whole change against main first
- CheckoutChangingStep stays until the user decides whether the stack package's session_start_steps.py may be edited
