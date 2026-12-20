# explicit-code - standing rules

- The goal is readability and reviewability together: a change that makes code read more smoothly while hiding a decision is a regression.
- Code is a queryable knowledge base: intentions, influence and effects are facts EQL can query, so a question can be answered, and the chain of functions that answers it planned, without reading the code.
- Analysis is static over the shared catalogue. What cannot be resolved is unknown, never guessed, and an unknown answer is a finding.
- Every criterion is measurable and checkable: a fact, a query with a golden output, a measurement with unit and direction, or a declared invariant. A criterion that cannot be is stated as a rule without a checker.
- No measure reaches reviewers before design-review's corpus experiment validates it; a measure gates only through a declared ratchet.
- A pull request is designed around a schema and the questions its code must answer, declared before the code as a failing test is.
- Every pull request reports what it changed in the measures and proposes a rule or recipe when the same hand fix recurs.
