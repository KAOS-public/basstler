"""The requests that wait for their time to become bookable."""

from entry import Entry


class WaitingRequest(Entry):
    def listing(self):
        return self.listing_as("waiting")
