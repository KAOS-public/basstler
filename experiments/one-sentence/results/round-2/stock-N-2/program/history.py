"""The changes made so far, to take them back one by one and bring them back."""

_ABSENT = object()  # stands for "the key was not there"


class History:
    """A journal of writes, grouped into one change for each command.

    Everything the program keeps is held in dicts and changed only through
    write(), which is what lets undo() and redo() restore it. Kept values are replaced,
    never altered in place, except for dicts that are changed through write().
    """

    def __init__(self):
        self._changes = []  # (command, writes), the latest change last
        self._undone = []  # like _changes, but with the writes of undo()
        self._writes = []  # (mapping, key, value before) of the running command

    def write(self, mapping, key, value):
        """Set mapping[key] and remember what was there."""
        self._writes.append((mapping, key, mapping.get(key, _ABSENT)))
        mapping[key] = value

    def commit(self, command):
        """Make the writes since the last commit one change of the command.

        After a new change, nothing taken back before can be brought back.
        """
        self._undone.clear()
        self._changes.append((command, self._writes))
        self._writes = []

    def undo(self):
        """Take back the latest change and return its command, or None."""
        return _take_back_latest(self._changes, self._undone)

    def redo(self):
        """Bring back what was last taken back; return its command, or None."""
        return _take_back_latest(self._undone, self._changes)

    def rollback(self):
        """Take back the writes since the last commit."""
        _take_back(self._writes)
        self._writes = []


def _take_back_latest(source, target):
    """Take back the last entry of source and note on target how to revert it.

    Return the command of the entry, or None if source is empty.
    """
    if not source:
        return None
    command, writes = source.pop()
    target.append((command, _take_back(writes)))
    return command


def _take_back(writes):
    """Take back the writes and return the writes that doing so made.

    Taking back the returned writes therefore makes the given ones once more.
    """
    made = []
    for mapping, key, before in reversed(writes):
        made.append((mapping, key, mapping.get(key, _ABSENT)))
        _restore(mapping, key, before)
    return made


def _restore(mapping, key, before):
    if before is _ABSENT:
        del mapping[key]
    else:
        mapping[key] = before
