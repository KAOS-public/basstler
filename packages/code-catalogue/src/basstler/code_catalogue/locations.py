"""
The files the code catalogue names.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import INSTALLED_PACKAGE, PackageFile, ProjectFile

# %% the page describing the format


class CatalogueProjectLocation(ProjectFile):
    """
    The files the code catalogue writes in basstler's own repository.
    """

    FORMAT_PAGE = Path("docs") / "code-catalogue.md"
    """
    The page describing every field of the documents.
    """

    SAMPLE_COMPARISON = Path("docs") / "code-catalogue" / "pull-request-504.json"
    """
    The comparison of a merged pull request of basstler, as a sample document.
    """


class CodeCatalogueFile(PackageFile):
    """
    The files the code catalogue ships beside its modules.
    """

    LIBRARY = INSTALLED_PACKAGE.shipped(
        Path("code_catalogue") / "effects" / "library.toml"
    )
    """
    What the functions of the standard library do.
    """


class RecordModule(PackageFile):
    """
    The modules declaring the records the documents hold, in the order the page
    describes them.
    """

    DOCUMENT = INSTALLED_PACKAGE.shipped(Path("code_catalogue") / "document.py")
    """
    The documents and what each says of its commits.
    """

    CATALOGUE = INSTALLED_PACKAGE.shipped(Path("code_catalogue") / "catalogue.py")
    """
    The files left out.
    """

    COMPARISON = INSTALLED_PACKAGE.shipped(Path("code_catalogue") / "comparison.py")
    """
    What two commits hold differently.
    """

    DEFINITIONS = INSTALLED_PACKAGE.shipped(Path("code_catalogue") / "definitions.py")
    """
    The definitions.
    """

    REFERENCES = INSTALLED_PACKAGE.shipped(Path("code_catalogue") / "references.py")
    """
    The references and declared types.
    """

    SOURCE = INSTALLED_PACKAGE.shipped(Path("code_catalogue") / "python_source.py")
    """
    The runs of lines.
    """
