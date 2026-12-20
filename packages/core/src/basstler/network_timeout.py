"""
How long a hook waits for the network before it gives up on one call.
"""

from __future__ import annotations

from datetime import timedelta

NETWORK_TIMEOUT = timedelta(seconds=10)
"""
The longest one GitHub request or one git network command may take before it is
reported as not checked; the one place the number is set.
"""
