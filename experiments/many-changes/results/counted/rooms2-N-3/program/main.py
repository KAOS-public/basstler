"""Start the room booking program: one JSON command per line on stdin."""

import sys

from protocol import serve

if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
