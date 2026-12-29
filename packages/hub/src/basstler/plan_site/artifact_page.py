"""
The page that links the Claude artifact its own address names, for a surface that may
not link claude.ai itself, such as a phone's widget.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from basstler.class_property import classproperty
from basstler.plan_site.address_page import AddressPage
from basstler.plan_site.locations import SiteTemplate

# %% what the page's script reads


class ArtifactPageAttribute(StrEnum):
    """
    The data attributes marking what the artifact page's script fills in.
    """

    LINK = "data-artifact-page-link"
    """
    On the link opening the artifact.
    """

    ARTIFACT_ADDRESS = "data-artifact-page-address"
    """
    On the text showing where the link leads.
    """


# %% the page


@dataclass(kw_only=True)
class ArtifactPage(AddressPage):
    """
    The page linking the artifact whose identifier its address holds.

    It forwards nobody by itself, and links nothing but an artifact.
    """

    @classproperty
    def template(cls) -> str:
        return SiteTemplate.ARTIFACT_PAGE.name

    @classproperty
    def artifact_root(cls) -> str:
        """
        The address an artifact's identifier completes.
        """
        return "https://claude.ai/artifact/"

    def render(self) -> str:
        """
        :return: The rendered HTML page.
        """
        return self.render_address_page(
            artifact_root=self.artifact_root,
            artifact_page_attribute=ArtifactPageAttribute,
            artifact_page_script_template=SiteTemplate.ARTIFACT_PAGE_SCRIPT.name,
        )
