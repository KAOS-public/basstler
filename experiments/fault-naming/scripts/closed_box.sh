#!/bin/bash
# closed_box.sh PLACE SIDE ENVIRONMENT OUT COMMAND...
# Run a command where SIDE lies at PLACE, the folder the environment was installed from. There is no network.
# The machine's home, temporary and run folders are hidden, so no other case, repair or later copy of the project can be read.
# Only OUT can be written.
place=$1 side=$2 environment=$3 out=$4; shift 4; mkdir -p "$out/tmp" "$out/home"
exec unshare -m -n -p --fork --kill-child bash -c '
place=$1 side=$2 environment=$3 out=$4; shift 4
mount --make-rprivate /
mount -t tmpfs none /mnt; keep=/mnt/keep; mkdir $keep; mkdir "$keep"/{side,environment,out}
mount --bind "$side" "$keep/side"; mount --bind "$environment" "$keep/environment"; mount --bind "$out" "$keep/out"
r=/run/box; mkdir -p $r; mount --bind / $r; mount -o remount,bind,ro $r
for hidden in /home /root /tmp /run /mnt /srv /var/tmp /opt; do [ -d "$r$hidden" ] && mount -t tmpfs none "$r$hidden"; done
mkdir -p "$r$place" "$r$environment" "$r$out"
mount --bind "$keep/side" "$r$place"; mount -o remount,bind,ro "$r$place"
mount --bind "$keep/environment" "$r$environment"; mount -o remount,bind,ro "$r$environment"
mount --bind "$keep/out" "$r$out"
mount -t proc proc $r/proc
mount -t tmpfs none $r/dev; for d in null zero random urandom; do touch $r/dev/$d; mount --bind /dev/$d $r/dev/$d; done; mkdir $r/dev/shm; ln -s /proc/self/fd $r/dev/fd
python3 - <<P
import socket,fcntl,struct
s=socket.socket(); fcntl.ioctl(s,0x8914,struct.pack("16sH14s",b"lo",1|0x40,b""))
P
exec chroot $r /usr/bin/env -i PATH=/usr/bin:/bin LANG=C.UTF-8 HOME="$out/home" TMPDIR="$out/tmp" PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 \
  /bin/bash -c "ulimit -v 6000000; cd \"\$0\" && exec \"\$@\"" "$place" "$@"' _ "$place" "$side" "$environment" "$out" "$@"
