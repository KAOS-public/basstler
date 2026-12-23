"""
Opens an address without saying how long to wait for it.
"""

from __future__ import annotations

import urllib.request

answer = urllib.request.urlopen("https://example.org", context=None, timeout=30)
