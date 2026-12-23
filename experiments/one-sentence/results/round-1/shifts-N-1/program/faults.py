"""Faults in what the user gave, each with the exit code it leads to."""


class Fault(Exception):
    """A fault in the text. Its message is what follows `error: `."""

    exit_code = 1


class ArgumentFault(Fault):
    """A fault in the command line arguments."""

    exit_code = 2
