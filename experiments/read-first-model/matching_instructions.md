You compare what a reviewer wrote about a function with how the function was repaired later. Each item shows the
repair of one function: the title of the pull request that repaired it, what was wrong, and the change, in which lines
marked `-!` held the mistake. A function repaired several times shows every repair. Below stand two sentences, A and
B, that two reviewers wrote about the function before any repair. Each may be empty.

Judge each sentence on its own: does it name the mistake that was repaired?

- `yes`: it names the same mistake, or one of them: somebody who reads the sentence and checks it in the code finds
  what the repair removed. Other words are fine, and so is a less exact description of the same situation and effect.
- `no`: it names something else, it is so general that it does not lead to this mistake, or it is empty.

Be strict: the same function, the same line or the same subject is not enough.

Answer with one JSON object a line, one for every item in the order shown, and nothing else:
{"item": 12, "first": "yes", "second": "no", "reason": "one short sentence"}
"first" is about sentence A, "second" about sentence B.
