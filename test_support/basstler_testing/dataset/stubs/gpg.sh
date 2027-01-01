#!/bin/bash
set -euo pipefail

# Test stub standing in for the gpg git signs a commit with: signs anything given on its
# input, and has no key to check a signature by, which it says as gpg does.

case " $* " in
  *" --verify "*)
    echo "gpg: Can't check signature: No public key" >&2
    exit 2 ;;
esac
cat > /dev/null
printf '\n[GNUPG:] SIG_CREATED \n' >&2
printf '%s\n' "-----BEGIN PGP SIGNATURE-----" "" "stub" "-----END PGP SIGNATURE-----"
