Plan
- Resolve #492's conflicts with main, keeping main's design and porting the plan replay onto it.

Done
- Merged main at 460f60927; merge probe CLEAN at d7dea9bf4. Every suite run on neem-4 at that commit; the only failure is test_suite_shard's other-process test, which fails there on main too.

Next
- Read CI at d7dea9bf4.
- #495 is stacked on this branch and needs it merged in.
- exceptions.py holds three split-mechanical errors only #495 uses; decide whether they move there.
