# Release label check: what an independent judge found

The judge did not build the check. It read the code at `5572cbc3d` and measured with its own
scripts on 23 December 2026.

**Verdict: fit for one small pull request after the changes below, not as it is.**

| Claim | Judge |
| --- | --- |
| Finds the eight known cases and nothing else | Holds. A different, simpler reader finds the same eight. The two readers differ on 16 pull requests, and the check is right on all 16. |
| Reads what descriptions declare correctly | Holds on a random 25, all right. |
| None of the 22 that declare nothing gives a reason to think the label is wrong | **Wrong.** #128 has a section "Breaking changes and migration" and #127 carries the label `new-feature`; neither has a release label. |
| The workflow starts when it should, only reads, and runs no code of the pull request | Holds by reading. It has never run. |
| The label of a pull request landed inside another is not read | Holds, for #597 and #614. The landing pull request has to carry the highest label of its parts. |

## Where it reads wrongly

The judge wrote 49 descriptions, hard ones on purpose; 27 were misread.

- **It fails a correct pull request** when a minor one also has a line starting "No label, ..." or
  "Unlabelled: ...", a declaration inside a code block, or a "Release:" line for each part it lands.
- **It misses a declaration** in "Release: minor for the new command", "so `release:minor`" and
  "Labelled `release:minor` as ...".
- **It reads the first of two** in "Release: patch. Edit: release: minor".

## Changes it asks for

1. Drop reading "no label" as a declaration. The eight are found without it.
2. Ignore code blocks.
3. Drop the conditions and expressions from the workflow, so that no job is ever skipped.
4. Correct the sentence about the 22.
5. Make it smaller: 520 lines, 198 of them docstrings; 200 to 250 should do.
