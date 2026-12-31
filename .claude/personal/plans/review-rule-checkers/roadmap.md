# review-rule-checkers - standing rules

- The user, 2026-12-31: "For all code rules asded to basstler, see what we can build code checkers and auto fixers for, Make a plan for this in basstler and don't implement it now." No item starts before the user says so.
- The rules are those of #757. An item starts once #757 has merged.
- The counts are from a rough script over `packages/*/src` on 2026-12-31. Each item counts again with its real checker.
- A checker reports only changed lines, so the places of today need no clean-up first.
- Each item splits its rule as SPLIT_OFF_THE_CHECKABLE_PART says: the checked part becomes a rule with the checker, the rest stays for a reader.
- A fix is automatic only where every violation has one right rewrite. It declares its behaviour and is given as `before.py` and `after.py`; every other place is left unfixed with its reason.
- Already planned elsewhere, not repeated here: ASK_THE_NEAREST_OBJECT (explicit-code-rules, attribute-chain), BASES_FOR_CONCEPTS_ONLY (design-review, hierarchy-shape-detectors), COMPUTE_ONCE (function-standard-ruleset, choice-bound-shapes).
- For a reader only: ROLES_OVER_SUBCLASSES, SHOW_THE_STATE_BEFORE, HOLD_BEHAVIOUR_BEFORE_RESHAPING, ONE_SUBJECT, FIX_EVERY_SIMILAR_PLACE, SCRIPTS_FOR_WHAT_NEEDS_NO_JUDGEMENT, READ_THE_FACTS.
