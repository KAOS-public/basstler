"""A bank together with the commands that made it what it is, for `undo`."""

from bank import Bank
from commands import find_command, read_by, run_command
from errors import Refused

# Not in `COMMANDS`: these work on the session, not only on the bank.
UNDO = "undo"
BATCH = "batch"


class Session:
    """Answers commands and can take back those that do not only read.

    `undo` starts over with a new bank and repeats all accepted commands but
    the last. So no command needs a way back of its own. A refused batch is
    taken back the same way, by repeating all commands accepted before it.
    """

    def __init__(self):
        self._start_over()

    def _start_over(self):
        self._bank = Bank()
        self._done = []

    def answer(self, request):
        """Carry out one command and return the answer to it."""
        try:
            result = self._carry_out(request)
        except Refused as refusal:
            return refusal.answer()
        return {"ok": True, **result}

    def _carry_out(self, request):
        if request.get("do") == UNDO:
            self._undo(request)
            return {}
        return self._perform(request)

    def _perform(self, request):
        """Run a command or batch and remember it if it does not only read."""
        do = request.get("do")
        if do == BATCH:
            # Listed and undoable whatever it holds, even only reading commands.
            result = {"results": self._run_batch(request)}
            reads_only = False
        else:
            result = self._run(request)
            reads_only = find_command(do).reads_only
        if not reads_only:
            self._bank.log_accepted(do)
            self._done.append(dict(request))
        return result

    def _run(self, request):
        """Run one command of `COMMANDS` on the bank, without remembering it."""
        command = find_command(request.get("do"))
        self._bank.record_as(request["do"])
        return run_command(self._bank, command, request)

    def _run_batch(self, batch):
        """Run all commands and return their answers, or change nothing."""
        requests = batch["commands"]
        if any(request.get("do") in (BATCH, UNDO) for request in requests):
            raise Refused("bad_command")
        # The batch's own `by` counts for none of its commands, but is a name.
        read_by(batch)
        results = []
        for position, request in enumerate(requests):
            try:
                results.append({"ok": True, **self._run(request)})
            except Refused as refusal:
                self._repeat(self._done)
                raise Refused(refusal.code, at=position) from refusal
        return results

    def _undo(self, request):
        if not self._done:
            raise Refused("nothing_to_undo")
        # Anyone may undo, but a `by` that is given must still be a name.
        read_by(request)
        self._repeat(self._done[:-1])

    def _repeat(self, requests):
        """Start over and carry out these commands, all accepted before."""
        self._start_over()
        for request in requests:
            self._perform(request)
