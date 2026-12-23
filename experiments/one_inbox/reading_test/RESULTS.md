# Reading test of the mock-ups, 2026-12-23

One fresh reader (a model) per page. Each saw only QUESTIONS.md and that page's text. One reader each is a hint, not a
proof.

| Page | 1. Needs me | 2. The three most urgent | 3. What stands still | Hardest to find |
|---|---|---|---|---|
| Seven boards | 13 listed, one mistake: #454 and #315 counted as two | wrong: #235, #454, #315; #409 was read as holding nothing up | 5 of 6, #299 left out | what a matter holds up is on another tab than its question and date |
| Next question | all 12 | right | rightly "the page does not say" | - |
| Standstill | all 12 | right | 5 of 6, #299 left out | #486 shows 12 blocks; 31 only after adding the 19 of #299 in another section |
| Morning letter | all 12, reviews without numbers, because the page shows none | wrong: #464 instead of #409; the page shows no days waited | 5 of 6, #299 left out | - |

**The key was at fault for #299.** Question 3 says to leave out what waits for a review of the reader's own. #299 waits
for #486, which is such a review, yet the key lists it. All three readers who could see it followed the question. Both
counts: against the committed key 5 of 6 on each of the three pages; against the corrected key 5 of 5.

**What this changes.** Next question meets task 1 with the reading test included. The morning letter counted as meeting
task 2 by its words alone; its reader chose a wrong third, so it meets **no** task. Standstill's texts are understood,
and its missed numbers are words only.

## The union, first version, 2026-12-23

Two fresh readers (models) of `pages/inbox.txt` as it was at commit 7d734f542. Question 3 is counted against the
corrected key: the five rows without #299.

| Reader | 1. Needs me | 2. The three most urgent | 3. What stands still |
|---|---|---|---|
| 1 | all 12 | right | 5 of 5 |
| 2 | all 12 | 2 of 3: the review #464 instead of #409 | 4 of 5; #481 left out on purpose, because it goes on by itself |

**Both stumbled on the same words.** "Nothing else waits for this" reads as nothing held up, while the rule counts the
matter itself as one. Reader 1 guessed right, reader 2 the other way. Both missed the numbers of pull requests and
issues, which no row showed. Reader 2 found "2 hours" at odds with 2,209 lines at 25 a minute, which is 88 minutes.

**What changed.** The page now says "1 thing waits for this: the question itself", shows the numbers, and rounds times
over an hour up to five minutes. No fresh reader has read this version yet.

## The union against the simple page, 2026-12-23

Two fresh readers (models) for each page, one stronger and one weaker, at commit d48c7dfa3; the same questions, graded
against ANSWERS.md with its two notes.

| | `inbox.txt` | `simple-notes.txt` |
|---|---|---|
| 1. Needs me | 12 of 12 and 12 of 12, none twice | all, but one counted 13 (#454 and #315 as two); the other joined the two unaided |
| 2. The three most urgent | right, right | 1 of 3 (#486, #235, #543) and 2 of 3 (#486, #235, #454) |
| 3. What stands still | 5 of 5 and 5 of 5, #342 as waiting behind #347 | 5 of 5 and 5 of 5 |
| Hardest to find | what "4 otherwise stuck" counts; that it is folded at the foot | days waited and size of a review are not on the page |

**The simple page is not the one to recommend**, by the rule written in HYPOTHESIS.md before the test: both its readers
put #486, a review of several hours, first.

**Limits.** Four readers and sample data. Question 2 states the very rule the page ranks by, so it tests whether the
facts are there, not whether the rule is the right one.

**What changed after it.** The stuck list says what it counts; a time to read is called that; a time or a wait that is
not known is never shown as known. `pages/inbox.txt` is the text after these changes, which no fresh reader has read. The
text they read is in the history, at commit d48c7dfa3. `pages/simple.txt`, without the notes, was read by nobody.
