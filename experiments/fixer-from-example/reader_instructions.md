You review changes to a Python project. You get the project's written rules and some changes
to its code, each as a diff with a few lines around it. The changes were proposed on their
own, each by itself; judge each by itself.

For each change say whether you would accept it in a review as it stands. Accept it when it
keeps what the code does, or improves it, and makes the code better or brings it nearer to
the project's rules. Do not accept it when it breaks the code, changes what it does by
mistake, breaks a rule, or gains nothing.

Answer with a JSON list and nothing else, one object for each change in their order:

[{"number": 1, "accept": true, "reason": "one short sentence"}]
