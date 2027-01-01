"""
The Sphinx configuration of basstler's documentation site.
"""

from __future__ import annotations

# %% project

project = "basstler"
"""
The name the site's title and every page's title carry.
"""

# %% extensions

extensions = (
    "myst_parser",
    "sphinx_design",
    "sphinxcontrib.mermaid",
    "sphinxcontrib.bibtex",
)
"""
Markdown pages, the visual components, mermaid diagrams and citations.
"""

bibtex_bibfiles = ("references.bib",)
"""
The bibliography citations on the pages resolve against.
"""

# %% Markdown

myst_fence_as_directive = ("mermaid",)
"""
The fenced code blocks rendered as the directive of their language.
"""

myst_heading_anchors = 3
"""
The deepest heading level a page's ``#heading`` links can reach.
"""

# %% theme

html_theme = "shibuya"
"""
The theme, with its light and dark modes.
"""

# %% logo

html_static_path = ("_static",)
"""
The files served beside the pages.
"""

html_theme_options = {
    "light_logo": "_static/logo/basstler.svg",
    "dark_logo": "_static/logo/basstler-dark.svg",
}
"""
The logo beside the site's title, as drawn for each of the theme's modes.
"""

html_favicon = "../packages/hub/src/basstler/templates/logo.svg"
"""
The icon of a page's tab: the plan site's own.
"""
