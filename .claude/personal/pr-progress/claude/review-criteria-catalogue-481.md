## Plan

Owner's review of e730518 (catalogue.py:135): choose the refinement error with krrood's SpecificityRule instead of scattered conditions.

1. Duplicate names stay a check run first: the parent map the rules read needs unique names.
2. RefinementError family (SpecificityRule): UnknownParent, RetirementWithoutParent, RepeatedRetirement, RefinementCycle each declare `applies`; the catalogue raises `most_applicable`.
3. A cycle outranks a repeated retirement (both can hold for one entry): explicit `specificity`.
4. Test the overlap first.

## Done

- e730518: earlier review round, all 14 threads resolved; item recurring-concerns/unreadable-visibility-error split out.

## Next

- Implement, check, push, reply.
