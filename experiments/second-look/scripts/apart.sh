#!/bin/bash
# Runs a command that sees one pull request and its installed libraries at a fixed place, and not the experiment's files.
# A hidden folder below /tmp hides all of /tmp.
# usage: apart.sh REPOSITORY_FOLDER LIBRARIES_FOLDER HIDDEN_FOLDER COMMAND...
exec unshare --mount --propagation private /bin/bash -c '
repository=$1 libraries=$2 hidden=$3; shift 3
mount --bind "$repository" /work/repository
mount --bind "$libraries" /work/libraries
[ -z "$LIBRARIES_READ_ONLY" ] || mount -o remount,bind,ro /work/libraries
mount -t tmpfs none /work/home
case "$hidden" in /tmp/*) mount -t tmpfs none /tmp ;; *) mount -t tmpfs none "$hidden" ;; esac
mount -t tmpfs none /home/user
for private in projects file-history sessions backups; do mount -t tmpfs none "/root/.claude/$private"; done
cd /work/repository
exec "$@"' apart "$@"
