"""
The scripts the plan site's browser tests run in a page.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import PathEnumeration


class BrowserScript(PathEnumeration):
    """
    A script beside the tests that they run in a page.
    """

    CLIPBOARD_RECORDER = Path(__file__).with_name("clipboard_recorder.js")
    """
    Replaces the browser's clipboard with a list of what was copied.
    """

    PHONE_WIDGET_HOST = Path(__file__).with_name("phone_widget_host.js")
    """
    Runs the phone widget as a phone does, and returns what its screen holds.
    """

    VISIBLE_BANDS = Path(__file__).with_name("visible_bands.js")
    """
    Returns where a picture is visible, from its top to its foot.
    """
