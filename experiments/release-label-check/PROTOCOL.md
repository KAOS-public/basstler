# Release label check: protocol

Written and pushed before the check is built and before any description is read. Later changes go
under "Changes", with a date and a reason; nothing above that heading is edited.

## Question

Does a small check that reads the release a pull request's description declares, and compares it
with the pull request's label, find the pull requests that were released as the wrong part of the
version, without false alarms?

## Terms

- **Declares a release**: the description says, about this pull request itself, that it is a
  patch, minor or major release. Saying it stays unlabelled *for the release* declares a patch.
- **Label**: the part `basstler.github.release_version` reads from the labels: the most
  significant `release:` label, else a patch.
- **Mismatch**: the declared part differs from the label's part.
- **False alarm**: a reported mismatch where a person reading the description finds that it does
  not declare the part the check says it does.
- **Plainly declares**: a person who reads only the description can name the part without
  guessing.

## Data

Every merged pull request of KAOS-public/basstler at the time of the download, from the REST
listing of closed pull requests (`per_page=100&page=N`, page by page until an empty page), kept
where `merged_at` is set. The download is one snapshot; its time, its count and its SHA-256 go
into the report. Labels and descriptions come from nothing else.

**Halves.** The wording is tuned only on numbers with an even last digit. The odd half is
measured once, after the reader is committed. The eight known cases:

| half | known cases |
| --- | --- |
| even, tuned on | #10, #120, #288 |
| odd, held back | #199, #211, #223, #399, #411 |

Finding #10, #120 and #288 is no fair test, since the wording is tuned on them. The five odd ones
were named in the task with the part they declare, so their numbers are known, but their
descriptions are not read before the odd half is measured.

## Success, fixed now

On all merged pull requests:

1. The check reports all eight known cases, with the part each declares: major for #223, minor
   for the other seven.
2. Every other mismatch it reports is a real one when the description is read; at most 2 false
   alarms over all pull requests. Every reported mismatch is read by hand.
3. No pull request whose description plainly declares its release is read as declaring nothing,
   in 40 read by hand. The 40 are drawn from all merged pull requests read as declaring nothing,
   sorted by number, with `random.Random(20261223).sample(numbers, 40)`; all of them if there are
   fewer than 40.

Counts are given for the even half, the odd half and both. If the odd half shows a failure, it is
reported as it is. A later repair of the reader is reported apart and does not change the numbers
of the first measurement.

## Decided from the even half

- Whether a description that declares nothing is silent or a failure, with the counts.
- What a description that declares two different parts gives.

## What the data cannot show

A description and a label can both be edited after the merge, and the download holds only their
state now. So a mismatch found now may not have been one at the merge, and one that was there at
the merge may have been repaired since. The measurement is of the reader against today's
descriptions, not of what the check would have said on the day.
