## Plan
- A checked rule: every class outside the tests is a dataclass, or names krrood's `Interface` or `Mixin` among its own bases.

## Done
- Left out, as the user decided: tests, classes with a base the project does not control, classes their base makes dataclasses, classes an enum mixes in. The check knows nothing about pydantic.
- `ValidatedJSONModel`, `JSONModel` and `JSONSerializable` comply. Pushed to #737 at 442162fc0; CI was green at d09612e66, before a rename.

## Next
- CI and review.
- The existing classes are converted on `rules/classes-of-declared-kind`, stacked on this branch.
- `ImportedModule` misnames modules of the namespace package; #301 solves the same for the triage.
