# Behaviour diff: what an independent judge found

The judge did not build the experiment. It read the code at `a99ce08e7`, counted the results again, ran 8 pull
requests again and read 15 pages next to their diffs, on 23 December 2026.

**Verdict: "do not land it" is right, for a stronger reason than the report gives. The page often says "same"
about the very change a pull request makes.**

| Claim | Judge |
| --- | --- |
| Goals fixed beforehand; later changes of the tool | Holds. None flatters the page. The report leaves out that the tests' count rose from 64 to 72 to 76 as they were given more tests to run. |
| The table | Holds, counted again with another script. |
| The tests catch as many planted changes as the page | Holds, more strongly: at least 78 against 73 of 83. A time limit had hidden two. The 3 changes that only the page shows alter the text of a message. |
| A difference is almost always real | **Wrong.** 5 of the 49 are false, not 1: #551, #534, #533 (twice) and #554. |
| The answer depends on how busy the machine is | Not seen again: 63 answers of 8 pull requests, none changed. #527 was not among them. |

## Why it says "same"

For #528, #538, #539 and #549 every changed function reads "same on every call", yet each of these pull requests
changes behaviour. At least 10 of the 32 answers "same on every call" are like this, and they count as
successes under goal 1. The tool looks for quick tests that call the function, not for the pull request's own
new tests, which are the ones that show the change.

**Given only their new tests**, #528, #538 and #539 showed the right difference for all 5 changed functions,
in 15 to 28 seconds each. For #539: before, a cancelled check raised an error; after, it is reported as late. In
#549 the new tests cannot be loaded with the old code. These three were chosen after the result was
known, so this is an idea and no proof.

## Does it help a reviewer? The judge's opinion, 15 pull requests

| | Pull requests |
| --- | --- |
| Says something true and useful that the diff does not show at once | 4 (#530, #532, #533, #542) |
| Nothing beyond the diff | 5 |
| Misleads | 6 |

## Ways to fool it

- Wrongly "same": `3` became `3.0`; `1` became `True`; a generator, a `map` or a function that is returned; deeply
  nested values; the state of a module; the order of a set; any change in a text that holds a time.
- Wrongly "different", now and then: a random choice, and a small set turned into a list.
- Shown rightly: arguments changed in place, exceptions, printed output, yielded values.

## Recommendation

Drop this version, and do not show it to reviewers. If somebody goes on, try the pull request's own new and
changed tests on both commits first, without the search for tests and without ways B and C. That
is still about 4,000 of today's 5,500 lines, not three small pull requests.

**Not checked:** #523, the 21 planted changes left out, all tests against the last 3 changes, a real reviewer.
