## Plan
- Port the rule fix comparison onto main and answer the review of 2026-12-29.

## Done
- Main merged again at 183cf3780, pushed as e69751910.
- The review thread on RuleFixChange answered and resolved in bf183be66: ChangeKind is a dataclass enumerations mix in.

## Next
- CI on bf183be66, then a new review.
- Triage takes 51 s against main's 9 s on #220: decide whether to speed up the rules' checkers.
- #494 and #495 still use `fix_module(module, path)` and need the same port.
