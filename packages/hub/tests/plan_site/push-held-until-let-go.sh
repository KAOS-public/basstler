#!/bin/sh
# A bare repository's pre-receive hook: says the push arrived, then holds it until told
# to let it go. A hook runs in the repository's own directory.
touch push-held
while [ ! -e let-push-go ]; do sleep 0.1; done
