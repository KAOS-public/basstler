"""What takes a time in a room."""


class Spanned:
    """For everything that has a `start` and an `end`."""

    @property
    def span(self):
        return self.start, self.end

    def blocked_span(self, gap):
        """The span no booking may overlap, the gap included."""
        return self.start - gap, self.end + gap
