"""
The page that shows the command its own address holds, for a surface that can open a
link but not copy text, such as a phone's widget.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from basstler.class_property import classproperty
from basstler.plan_site.address_page import AddressPage
from basstler.plan_site.locations import SiteTemplate

# %% what the page's script reads


class CopyPageAttribute(StrEnum):
    """
    The data attributes marking what the copy page's script fills in.
    """

    COMMAND = "data-copy-page-command"
    """
    On the command's text.
    """

    COPY_BUTTON = "data-copy-page-button"
    """
    On the button copying the command.
    """


# %% the page


@dataclass(kw_only=True)
class CopyPage(AddressPage):
    """
    The page showing the command its address holds, with a button copying it.
    """

    @classproperty
    def template(cls) -> str:
        return SiteTemplate.COPY_PAGE.name

    def render(self) -> str:
        """
        :return: The rendered HTML page.
        """
        return self.render_address_page(
            copy_page_attribute=CopyPageAttribute,
            copy_command_script_template=SiteTemplate.COPY_COMMAND_SCRIPT.name,
            copy_page_script_template=SiteTemplate.COPY_PAGE_SCRIPT.name,
        )
