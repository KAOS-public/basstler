"""
Stands in for :mod:`basstler.plan_site.build_start`, failing before it can tell whether
the session can start the build.
"""

from __future__ import annotations

import sys

sys.exit(
    "no GitHub token was found\nSuggestion: log gh in:\n\n```bash\ngh auth login\n```"
)
