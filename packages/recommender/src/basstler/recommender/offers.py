"""
What is offered to take a piece of work up: a command to run, an address to open, or why
it has to wait.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel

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


class WrittenOffer(ValidatedJSONModel):
    """
    An offer as other programs read it: its command, its address, or why it waits.
    """

    label: str
    """
    The offer in a few words, as a button reads.
    """

    command: str | None
    """
    The command that takes the work up, ``None`` when none does.
    """

    url: str | None
    """
    The address that takes the work up, ``None`` when none does.
    """

    held_back_because: tuple[str, ...]
    """
    Each reason the work cannot be taken up yet, empty when it can.
    """

    @property
    def instruction(self) -> str:
        """
        What the owner does, where no button can be shown: the command, the address, or
        the label with the reasons the work waits.
        """
        return (
            self.command
            or self.url
            or f"{self.label}: {'; '.join(self.held_back_because)}"
        )


@dataclass(frozen=True, kw_only=True)
class WorkOffer(ABC):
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
    @abstractmethod
    def command_line(self) -> str | None:
        """
        The command that takes the work up, ``None`` when none does.
        """

    @property
    @abstractmethod
    def url(self) -> str | None:
        """
        The address that takes the work up, ``None`` when none does.
        """

    @property
    @abstractmethod
    def held_back_reason(self) -> str:
        """
        Why the work cannot be taken up yet, empty when it can.
        """

    @property
    def instruction(self) -> str:
        """
        :attr:`WrittenOffer.instruction`.
        """
        return self.written.instruction

    @property
    def written(self) -> WrittenOffer:
        """
        The offer without what only a button needs.
        """
        reason = self.held_back_reason
        return WrittenOffer(
            label=self.label,
            command=self.command_line,
            url=self.url,
            held_back_because=(reason,) if reason else (),
        )


# %% the kinds of offer


@dataclass(frozen=True, kw_only=True)
class RunnableOffer(WorkOffer, ABC):
    """
    Offers a command to run.
    """

    @property
    @abstractmethod
    def command_line(self) -> str:
        """
        The command that takes the work up.
        """

    @property
    def url(self) -> None:
        return None

    @property
    def held_back_reason(self) -> str:
        return ""


@dataclass(frozen=True, kw_only=True)
class AddressOffer(WorkOffer, ABC):
    """
    Offers an address to open.
    """

    @property
    def command_line(self) -> None:
        return None

    @property
    def held_back_reason(self) -> str:
        return ""


@dataclass(frozen=True, kw_only=True)
class CommandOffer(RunnableOffer):
    """
    Offers a command that is already written out.
    """

    command: str
    """
    The command as the owner runs it.
    """

    @property
    def command_line(self) -> str:
        return self.command


@dataclass(frozen=True, kw_only=True)
class ContributeOffer(AddressOffer):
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
        return self.form_url


@dataclass(frozen=True, kw_only=True)
class OpenPageOffer(AddressOffer):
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
    def command_line(self) -> None:
        return None

    @property
    def url(self) -> None:
        return None

    @property
    def held_back_reason(self) -> str:
        return self.reason
