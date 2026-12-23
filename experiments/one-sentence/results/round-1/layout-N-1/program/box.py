"""Draw the frame of a box around the lines of its content."""
from fill import shorten

# The characters a box takes from each line of its content: "| " and " |".
MARGIN = 4


def draw_box(lines, title, width):
    """Return the box of the given width; the lines are at most MARGIN less."""
    border = "+" + "-" * (width - 2) + "+"
    top = titled_border(title, width) if title else border
    sides = [f"| {line.ljust(width - MARGIN)} |" for line in lines]
    return [top, *sides, border]


def titled_border(title, width):
    start = f"+- {shorten(title, width - 5)} "
    return start + "-" * (width - len(start) - 1) + "+"
