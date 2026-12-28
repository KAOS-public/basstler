"""
Tests for the page that links the Claude artifact its own address names, opened in the
browser.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from basstler.plan_site.address_page import AddressPageAttribute
from basstler.plan_site.artifact_page import ArtifactPage, ArtifactPageAttribute

from .address_page_builders import find_part, write_address_page

# %% opening the page


@pytest.fixture
def artifact_page_url(tmp_path: Path) -> str:
    """
    The address of an artifact page on disk.
    """
    return write_address_page(page_type=ArtifactPage, directory=tmp_path)


# %% an artifact in the address


@pytest.mark.parametrize(
    "identifier",
    ["AbCdEfGh1234_x", "00000000-1111-2222-3333-444444444444"],
)
def test_the_link_opens_the_artifact_the_address_names_and_shows_where_it_leads(
    browser_page: Page, artifact_page_url: str, identifier: str
):
    """
    The reader sees the whole address before following the link.
    """
    browser_page.goto(f"{artifact_page_url}#{identifier}")

    artifact = f"{ArtifactPage.artifact_root}{identifier}"
    link = find_part(page=browser_page, attribute=ArtifactPageAttribute.LINK)
    assert link.get_attribute("href") == artifact
    shown = find_part(
        page=browser_page, attribute=ArtifactPageAttribute.ARTIFACT_ADDRESS
    )
    assert shown.text_content() == artifact


def test_the_page_neither_forwards_nor_sends_the_identifier(
    browser_page: Page, artifact_page_url: str
):
    """
    Only the reader's own tap leaves the page, and only it names the artifact to a
    server.
    """
    requested = []
    browser_page.on("request", lambda request: requested.append(request.url))
    identifier = "AbCdEfGh1234"
    address = f"{artifact_page_url}#{identifier}"

    browser_page.goto(address, wait_until="networkidle")

    assert browser_page.url == address
    assert [url for url in requested if identifier in url.partition("#")[0]] == []


# %% no artifact in the address


@pytest.mark.parametrize(
    "fragment",
    [
        "",
        "#",
        "#cut%F0%9F",
        "#../new",
        "#%2E%2E%2Fnew",
        "#identifier?query=1",
        "#https://example.com",
        "#javascript:alert(1)",
        "#two words",
        "#identifier%0A",
    ],
)
def test_an_address_naming_no_artifact_links_nothing(
    browser_page: Page, artifact_page_url: str, fragment: str
):
    """
    What is not an identifier never becomes a link, so none leads anywhere else.
    """
    browser_page.goto(f"{artifact_page_url}{fragment}")

    expect(
        find_part(page=browser_page, attribute=AddressPageAttribute.NOTHING_TO_SHOW)
    ).to_be_visible()
    expect(
        find_part(page=browser_page, attribute=ArtifactPageAttribute.LINK)
    ).to_have_count(0)
