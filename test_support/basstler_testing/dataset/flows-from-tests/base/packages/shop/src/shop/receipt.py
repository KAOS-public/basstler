"""
Printing a receipt.
"""

from __future__ import annotations


def main() -> None:
    """
    Print one receipt.
    """
    print(receipt_text())


def receipt_text() -> str:
    """
    :return: What a receipt says.
    """
    return "Thank you"


if __name__ == "__main__":
    main()
