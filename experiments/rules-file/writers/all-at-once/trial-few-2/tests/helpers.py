from commands import run


def output(*record, args=("replay",), code=0):
    """The printed lines for a record; checks the exit code."""
    text, actual = run(list(args), "".join(line + "\n" for line in record))
    assert actual == code, text
    return text.splitlines()


def refusal(*record):
    lines = output(*record, code=1)
    assert len(lines) == 1
    return lines[0].split(": ", 1)[1]


def log(*record):
    lines = output(*record, args=("replay", "--log"))
    return [line for line in lines if line.startswith("line ")]


def reach(cell, *record, code=0):
    return output(*record, args=("reach", cell), code=code)
