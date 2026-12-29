#!/bin/bash
# A pre-receive hook standing in for a remote that refuses pushes only for a while, as one
# does while another push holds the branch: it refuses as many pushes as its repository's
# git config refusal.remaining says, counting them down there.
set -euo pipefail

remaining="$(git config refusal.remaining)"
[ "${remaining}" -gt 0 ] || exit 0
git config refusal.remaining "$((remaining - 1))"
echo "Try again later." >&2
exit 1
