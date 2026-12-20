"""
How long one GitHub request or git network command may wait for the network.
"""

from __future__ import annotations

from datetime import timedelta

NETWORK_TIMEOUT = timedelta(seconds=10)
"""
The default wait for one GitHub request or one git network command, before it fails as
timed out; the one place the number is set.
"""
