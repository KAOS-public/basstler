"""Why a call is answered with an error."""


class Refusal(Exception):
    """A call cannot be carried out.

    Each subclass sets `error` to the word that the answer reports. `details`
    holds what the answer says besides that word.
    """

    error: str

    def __init__(self, **details):
        super().__init__(details)
        self.details = details

    def answer(self):
        return {"error": self.error, **self.details}
