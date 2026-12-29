"""
The pages of the plan site that show what their own address holds after its ``#``.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from enum import StrEnum

from basstler.plan_site.locations import SiteTemplate
from basstler.plan_site.site_assets import HasSiteAssets
from basstler.render_common import TemplatePage

# %% what the shared script reads


class AddressPageAttribute(StrEnum):
    """
    The data attributes marking the parts every page of this kind has.
    """

    PLACE = "data-address-page-place"
    """
    On the element showing what the address holds, empty while it holds nothing the page
    can show.
    """

    PLACE_TEMPLATE = "data-address-page-template"
    """
    On the markup :attr:`PLACE` is filled with, anew for each address.
    """

    NOTHING_TO_SHOW = "data-address-page-nothing"
    """
    On the text saying that the address holds nothing the page can show.
    """


# %% the page


@dataclass(kw_only=True)
class AddressPage(HasSiteAssets, TemplatePage, ABC):
    """
    A page showing what stands URL-encoded after the ``#`` of its own address, which a
    browser never sends to a server.
    """

    hub_url: str
    """
    The hub's address, linked back up to.
    """

    def render_address_page(self, **context: object) -> str:
        """
        :param context: The values only this page's template substitutes, by name.
        :return: The rendered HTML page.
        """
        return self.render_template(
            site_assets=self.site_assets,
            hub_url=self.hub_url,
            address_page_attribute=AddressPageAttribute,
            address_page_script_template=SiteTemplate.ADDRESS_PAGE_SCRIPT.name,
            **context,
        )
