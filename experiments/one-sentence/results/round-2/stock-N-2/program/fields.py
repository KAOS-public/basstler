"""Reading the fields of a request, and the rules for every list in a call."""

from contextlib import contextmanager

from stock import Refused


def with_fields_read(request, fields):
    """Return the request with the values under the fields checked and read."""
    return {**request, **{field: read(request, field) for field, read in fields}}


def list_of(*entry_fields):
    """Return the rule for a list whose entries have the entry_fields.

    The entry_fields are given like the fields of a command in COMMANDS.
    """
    def read_list(request, field):
        given = request.get(field)
        if not isinstance(given, list) or not given:
            raise Refused("bad-list", field=field)
        return for_each_entry(
            given, lambda entry: _read_entry(entry, entry_fields))
    return read_list


def _read_entry(entry, fields):
    # An entry that is not an object counts as one without fields.
    return with_fields_read(entry if isinstance(entry, dict) else {}, fields)


def for_each_entry(entries, act):
    """Call act with each entry in order and return what the calls returned.

    A refusal gets the line of its entry. A command with a list uses this to
    carry out its entries.
    """
    results = []
    for line, entry in enumerate(entries, start=1):
        with _refusals_at(line):
            results.append(act(entry))
    return results


@contextmanager
def _refusals_at(line):
    try:
        yield
    except Refused as refused:
        refused.answer["line"] = line
        raise
