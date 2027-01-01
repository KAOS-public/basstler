"""
How long one GitHub request, or the remote of one git network command, may stay silent.
"""

from __future__ import annotations

from datetime import timedelta

NETWORK_TIMEOUT = timedelta(seconds=10)
"""
The default wait for an answer to one GitHub request, or for anything at all from a git
command's remote, before it fails as timed out; the one place the number is set.
"""
