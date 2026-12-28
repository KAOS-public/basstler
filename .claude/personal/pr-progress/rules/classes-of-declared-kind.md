## Plan
- Convert the classes breaking the rule of #737 (`rules/declared-class-kinds`), on which this is stacked.

## Done
- 188 classes: 35 interfaces, 5 mixins, 148 dataclasses. Draft #741 at e8eb55f75; CI was green at f28d0d3a2, before a rename in #737.

## Next
- CI, then mark ready (the user's call).
- Once #737 merges: retarget to main, resolve the import conflict in `client.py`, convert `NullAsEmptyList`.
