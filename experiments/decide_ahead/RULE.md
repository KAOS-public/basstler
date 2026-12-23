**Not recommended:** nothing measured shows that skipping the question is safe: 6 of 19 such
steps were overruled, against a limit of 5% (`REPORT.md`).

# Go ahead, or wait for the user?

For a session or an orchestrator, without the command. This is the plain rule: the longer
rules of the command did no better.

1. **Read the user's last comment again.** If it already asks for something, do that. Do
   not ask whether to, and do not recommend leaving it as it is.
2. **Wait** if the question is about merging or approving, a review, permissions or access,
   anything published or sent outside, deleting what cannot be restored, spending money, or
   somebody else's repository. No recommendation, however sure, changes this.
3. **Wait** if you recommend nothing, as when only the user can know the answer, or if the
   option cannot be taken back.
4. **Otherwise take the option you recommend, in a commit of its own, and go on.** Write
   one line where the user will read it:

   > Took: *option*. Instead of: *other option*. To overrule, answer "Instead: *other
   > option*"; undoing is one revert.

Expect to be overruled in about one of three such questions. That is why step 4 asks for a
commit of its own.

Steps 2 to 4 are what was measured, as "the plain rival", apart from waiting for what cannot
be taken back, which is added as a precaution. Step 1 has not been tested, and the overruled
answers do not support it.
