"""The table of all commands.

Each entry is name -> (function, listed). The function takes the state and the
command and returns the fields of the answer. `listed` is the name of the list
in the answer of a command that only reads (it then supports `first`), else None.
"""

from booker.commands import blocks, bookings, reports, rooms, series, settings, waiting

COMMANDS = {
    **rooms.COMMANDS,
    **bookings.COMMANDS,
    **series.COMMANDS,
    **waiting.COMMANDS,
    **blocks.COMMANDS,
    **settings.COMMANDS,
    **reports.COMMANDS,
}
