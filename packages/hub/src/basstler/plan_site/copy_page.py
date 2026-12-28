"""
The page that shows the command its own address holds, for a surface that can open a
link but not copy text, such as a phone's widget.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from basstler.class_property import classproperty
from basstler.plan_site.locations import SiteTemplate
from basstler.plan_site.site_assets import HasSiteAssets
from basstler.render_common import TemplatePage

# %% what the page's script reads


class CopyPageAttribute(StrEnum):
    """
    The data attributes marking what the copy page's script reads and rewrites.
    """

    COMMAND_PLACE = "data-copy-page-place"
    """
    On the element holding the command and its button, empty while the address holds no
    command.
    """

    COMMAND_TEMPLATE = "data-copy-page-template"
    """
    On the markup :attr:`COMMAND_PLACE` is filled with, anew for each command.
    """

    COMMAND = "data-copy-page-command"
    """
    On the command's text.
    """

    COPY_BUTTON = "data-copy-page-button"
    """
    On the button copying the command.
    """

    NO_COMMAND = "data-copy-page-no-command"
    """
    On the text saying that the address holds no command.
    """


# %% the page


@dataclass(kw_only=True)
class CopyPage(HasSiteAssets, TemplatePage):
    """
    The page showing the command that stands URL-encoded after the ``#`` of its address,
    which a browser never sends to a server, with a button copying it.
    """

    hub_url: str
    """
    The hub's address, linked back up to.
    """

    @classproperty
    def template(cls) -> str:
        return SiteTemplate.COPY_PAGE.name

    def render(self) -> str:
        """
        :return: The rendered HTML page.
        """
        return self.render_template(
            site_assets=self.site_assets,
            hub_url=self.hub_url,
            copy_page_attribute=CopyPageAttribute,
            copy_command_script_template=SiteTemplate.COPY_COMMAND_SCRIPT.name,
            copy_page_script_template=SiteTemplate.COPY_PAGE_SCRIPT.name,
        )
