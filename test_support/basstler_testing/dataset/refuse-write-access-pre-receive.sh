#!/bin/bash
# A pre-receive hook standing in for GitHub refusing a push over HTTPS by someone who may
# only read the repository: it refuses every push with the message git gives.
set -euo pipefail

echo 'Permission to an-owner/a-site.git denied to a-reader.' >&2
echo "fatal: unable to access 'https://github.com/an-owner/a-site.git/': The requested URL returned error: 403" >&2
exit 1
