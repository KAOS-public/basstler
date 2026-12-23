"""
Methods named ``open`` given a keyword argument no function opening a file takes.
"""

from __future__ import annotations

pull_requests = browser = page = None

pull_requests.open(head="feature", base="main")
pull_requests.open("feature", base="main")
pull_requests.open(mode="draft", base="main")
browser.open(fragment="#recommended")
