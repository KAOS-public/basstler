"""
The files every page of the plan site links.
"""

from __future__ import annotations

from dataclasses import dataclass

# %% the addresses


@dataclass(frozen=True, kw_only=True)
class SiteAssets:
    """
    Where the site serves the files every one of its pages links.
    """

    stylesheet_url: str
    """
    The address of the site's stylesheet.
    """

    logo_url: str
    """
    The address of the site's logo, which is also the icon of each page's tab.
    """


# %% the mixin


@dataclass(kw_only=True)
class HasSiteAssets:
    """
    Links the files every page of the site links.
    """

    site_assets: SiteAssets
    """
    Where those files are served from.
    """
