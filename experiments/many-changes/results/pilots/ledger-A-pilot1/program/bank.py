from accounts import Accounts
from payments import Payments


class Bank:
    """Everything that commands work on."""

    def __init__(self):
        self.start_over()

    def start_over(self):
        """Puts everything back to how it is before the first command."""
        self.accounts = Accounts()
        self.payments = Payments()
        # The fee of each command that has one.
        self.fees = {"withdraw": 0, "transfer": 0}
        # The accepted commands that do not only read, oldest first. Running
        # them again from the start leads to the present state, so whatever
        # they change has to be set up here.
        self.accepted = []
