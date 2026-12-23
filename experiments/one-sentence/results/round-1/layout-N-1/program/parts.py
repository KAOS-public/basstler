"""Put the parts of the output together, each a list of lines."""


def join_lines(parts):
    """Return the lines of the parts, with one empty line between two parts.

    A part without lines leaves no empty line.
    """
    lines = []
    for part in filter(None, parts):
        if lines:
            lines.append("")
        lines.extend(part)
    return lines


def end_lines(lines):
    """Return the lines as one text, each line ended by a newline."""
    return "".join(f"{line}\n" for line in lines)
