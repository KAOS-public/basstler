# Do five sentences from a language model help the reviewer of a real pull request?

Written before the reviewer sees a sentence. Follows `experiments/read-first-model`, whose judge recommended a trial.

## What is tried

- Three open pull requests: #477 (24 changed functions outside tests), #480 (21) and #543 (11).
- The question of `experiments/read-first-model` with unchanged wording, asked twice for each, on the state of the pull
  request at f8f50a29c, f47aa8af7 and 7f5fff223. The answers are in `answers/`.
- The reviewer gets the five functions with the best average place, each with the sentence of the first run.
- New here: a second reader runs the code to see whether what each sentence says really happens. The reviewer sees that
  result next to the sentence, so the trial tells about sentences *with* their check, not about bare sentences.

## Measure

The reviewer marks each of the 15 sentences: it helped, I would have seen it myself, or it did not help.

- **Continue** when at least 5 of the 15 helped, in at least 2 of the 3 pull requests.
- **Stop** otherwise.
- Reported beside it: how many of the 15 sentences the second reader found true.

A sentence without a mark counts as not helped. Three pull requests of one repository and one reviewer show whether it is
worth going on, not how large the gain is. No reading time is measured.

## What the reviewer is told

Read everything as usual. The five functions are where to start, not all there is to read.
