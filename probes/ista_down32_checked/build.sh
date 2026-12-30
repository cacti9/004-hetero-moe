#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
d=$PWD/.scratch/T266
[[ ! -L .scratch && ! -e $d && ! -L $d && $# == 0 ]]
mkdir -m700 "$d"
mkdir "$d"/{home,tmp,cache,logs,bin,probe}
cp -a --reflink=auto .scratch/T003/basalt "$d/src"
cp probes/ista_down32_checked/{build.sh,inside.sh,prepare.py,impl.hpp,ledger.hpp} probes/ista_down32/down32.hpp "$d/probe/"
exec bwrap --unshare-all --unshare-user --disable-userns --die-with-parent --new-session --clearenv \
 --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/bin /sbin --symlink usr/lib /lib --symlink usr/lib /lib64 \
 --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind /opt/cuda /opt/cuda \
 --ro-bind "$d/probe" /probe --bind "$d" /lab --bind "$d/src" /src --bind "$d/tmp" /tmp \
 --proc /proc --remount-ro /proc --dev /dev --remount-ro /dev --remount-ro / \
 --setenv PATH /opt/cuda/bin:/usr/bin --setenv HOME /lab/home --setenv TMPDIR /lab/tmp \
 --setenv XDG_CACHE_HOME /lab/cache --setenv LC_ALL C --setenv GIT_OPTIONAL_LOCKS 0 \
 --setenv CUDA_VISIBLE_DEVICES '' --setenv UV_OFFLINE 1 --chdir /lab -- \
 nice -n 10 ionice -c 3 timeout -k 10 1200 bash /probe/inside.sh > "$d/logs/build.log" 2>&1
