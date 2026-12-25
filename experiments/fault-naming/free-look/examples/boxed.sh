#!/bin/bash
# boxed.sh TREE OUT COMMAND...: run with the whole disk read-only but these two folders, and without a network
tree=$1 out=$2; shift 2; mkdir -p "$out/tmp" "$out/home"
exec unshare -m -n -p --fork bash -c '
tree=$1 out=$2; shift 2
mount --make-rprivate /; r=/mnt/box; mount -t tmpfs none /mnt; mkdir -p $r
mount --bind / $r; mount -o remount,bind,ro $r
mount --bind "$tree" "$r$tree"; mount --bind "$out" "$r$out"
mount -t proc proc $r/proc; mount --rbind /dev $r/dev
python3 - <<P
import socket,fcntl,struct
s=socket.socket(); q=struct.pack("16sH14s",b"lo",1|0x40,b""); fcntl.ioctl(s,0x8914,q)
P
exec chroot $r /bin/bash -c "cd \"\$0\" && exec \"\$@\"" "$tree" "$@"' _ "$tree" "$out" "$@"
