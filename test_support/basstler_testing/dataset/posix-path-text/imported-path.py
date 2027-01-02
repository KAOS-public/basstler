"""
A member of an imported path enumeration turned into text, beside an import no path's
text depends on.
"""

from __future__ import annotations

from basstler.locations import WorkspaceLocation
from basstler.text_file import TextFile

metadata = str(WorkspaceLocation.METADATA)
text = TextFile(path=WorkspaceLocation.METADATA).read()
