#!/bin/bash
# Runs one shell command of an agent without network and without the machine's credentials.
exec unshare --net --mount --propagation private /bin/bash -c '
mount -t tmpfs none /home
for name in $(compgen -e); do
  case "$name" in PATH|LANG|TERM|PWD|SHLVL|VIRTUAL_ENV) ;; *) unset "$name" ;; esac
done
export HOME=/work/home PYTHONDONTWRITEBYTECODE=1
python3 -c "
import fcntl, socket, struct
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as one:
    fcntl.ioctl(one, 0x8914, struct.pack(\"16sh\", b\"lo\", 0x1 | 0x40))"
exec /bin/bash -c "$1"' without_network "$1"
