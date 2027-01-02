"""
What is offered to take a piece of work up: a command to run, an address to open, or why
it has to wait.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from basstler.class_property import classproperty

# %% what every offer says


class OfferLabel(StrEnum):
    """
    What the button of an offer reads where the kind of offer alone decides it.
    """

    START = "Start now"
    """
    Starts a plan item.
    """

    CONTRIBUTE = "Contribute"
    """
    Opens a pull request on the upstream.
    """

    OPEN = "Open"
    """
    Opens the page of the work.
    """

    FINISH_OR_PARK = "Finish or park one first"
    """
    New work waits while too many pull requests wait for review.
    """


@dataclass(frozen=True, kw_only=True)
class WorkOffer:
    """
    What is offered to take one piece of work up, shown as a button.

    It has a :attr:`command_line`, a :attr:`url` or a :attr:`held_back_reason`.
    """

    label: str
    """
    The button's text, such as ``"Start now"`` or ``"Resolve"``.
    """

    @classproperty
    def css_class(cls) -> str:
        """
        The CSS class the button carries.
        """
        return "action-button"

    @property
    def command_line(self) -> str | None:
        """
        The command that takes the work up, ``None`` when none does.
        """
        return None

    @property
    def url(self) -> str | None:
        """
        The address that takes the work up, ``None`` when none does.
        """
        return None

    @property
    def held_back_reason(self) -> str:
        """
        Why the work cannot be taken up yet, empty when it can.
        """
        return ""

    @property
    def instruction(self) -> str:
        """
        What the owner does, where no button can be shown: the command, the address, or
        the label with the reason the work waits.
        """
        return self.command_line or self.url or f"{self.label}: {self.held_back_reason}"


# %% the kinds of offer


@dataclass(frozen=True, kw_only=True)
class CommandOffer(WorkOffer):
    """
    Offers a command that is already written out.
    """

    command: str
    """
    The command as the owner runs it.
    """

    @property
    def command_line(self) -> str:
        """
        :attr:`WorkOffer.command_line`: the written command.
        """
        return self.command


@dataclass(frozen=True, kw_only=True)
class ContributeOffer(WorkOffer):
    """
    Offers to open a pull request on the upstream.
    """

    label: str = OfferLabel.CONTRIBUTE
    """
    The same for every upstream.
    """

    form_url: str
    """
    The upstream's prefilled pull request form.
    """

    @classproperty
    def css_class(cls) -> str:
        """
        :attr:`WorkOffer.css_class`: the one of a button leading to the upstream.
        """
        return "promote-button"

    @property
    def url(self) -> str | None:
        """
        :attr:`WorkOffer.url`: the form's address.
        """
        return self.form_url


@dataclass(frozen=True, kw_only=True)
class OpenPageOffer(WorkOffer):
    """
    Offers the page of work that nothing else takes up.
    """

    label: str = OfferLabel.OPEN
    """
    The same for every page.
    """

    page_url: str
    """
    The page showing the work.
    """

    @property
    def url(self) -> str:
        """
        :attr:`WorkOffer.url`: the page's address.
        """
        return self.page_url


@dataclass(frozen=True, kw_only=True)
class HeldBackOffer(WorkOffer):
    """
    Offers nothing yet, as other work has to be finished first.
    """

    label: str = OfferLabel.FINISH_OR_PARK
    """
    What the owner does before the work can be taken up.
    """

    reason: str
    """
    Why the work waits.
    """

    @property
    def held_back_reason(self) -> str:
        """
        :attr:`WorkOffer.held_back_reason`: the reason given.
        """
        return self.reason
