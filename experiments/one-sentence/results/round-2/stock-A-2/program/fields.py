"""What the readers of a request's fields have in common."""
from refusal import Refusal


class BadField(Refusal):
    """The value under a field of a request is wrong."""

    def __init__(self, field):
        super().__init__(field=field)


def read_fields(request, readers):
    """Return the value of each field, read in the order of the readers."""
    return {field: read(request, field) for field, read in readers.items()}
