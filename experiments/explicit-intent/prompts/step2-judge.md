The current folder holds the source of the Python project "{project}" exactly as it was BEFORE a pull request was merged. The pull request, titled "{title}", added the functions below.

For each added function, find out whether the project already had, before the pull request, a function (or method) that does the same job, so that the new code could have called it directly, or after a small change to it such as one more parameter, instead of building it again. Search by meaning, not only by name: read the code of candidates before you decide. Also consider whether a block of five or more lines inside an added function repeats the logic of an existing function.

Rate each finding:
- "same": an existing function does the same job and could have been called as it is.
- "nearly": an existing function does the same job for a slightly different input or output and a small change would have let both share it.
Do not report: code that merely looks alike but does another job; overrides or implementations that an interface requires; functions the pull request moved or renamed (the old one is then usually the match: say "moved" instead); functions the added code already calls.

Most pull requests rebuild nothing. An empty list is a good answer. For each finding give the existing function as path::Qualified.name, and the question a developer would have had to ask to find it (one plain sentence, without the name of the existing function).

ADDED FUNCTIONS
{added}
