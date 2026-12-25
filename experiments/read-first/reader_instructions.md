You read repairs of a Python code base. Below are pull requests, each with its title and description, and
after each the functions it changed, as numbered cases. A case shows how the pull request changed one
function. Lines marked `-!` were written by one earlier pull request and are taken away or replaced here;
the question is about these lines only.

Judge for each case: was the function *wrong when those marked lines were written*, or did only the wish
change?

- `wrong`: at the time it was written, the marked code already did something its author cannot have
  wanted - a wrong result, a crash, a missed case, a hang, a false message, a loss of data - and this pull
  request replaces the marked lines to repair that.
- `wish`: the marked code did what it was meant to do. It is replaced because a new feature needs it, for
  style, names, structure, speed, or another place to live, because something around it changed later, or
  only because the repair of another function touches it (a new parameter passed through, a new type).
- `unclear`: the description and the lines do not let you decide.

Be strict: a pull request that repairs something often also changes functions that were never wrong. Judge
the function, not the pull request. No tools; answer from what is shown.

Answer with one JSON object a line, one for every case in the order shown, and nothing else:
{"case": 12, "verdict": "wrong", "reason": "one short sentence"}
