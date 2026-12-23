"""
Prints what the order on its standard input costs.
"""

from __future__ import annotations

import json
import sys

from shop.order import Order

if __name__ == "__main__":
    print(Order.from_json(data=json.load(sys.stdin)).total())
