#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
d=$PWD/.scratch/T315
[[ ! -L .scratch && ! -e $d && ! -L $d && $# == 0 ]]
[[ $(sha256sum .scratch/T313/manifest | cut -d' ' -f1) == e1891389d81d1e1034ed62cef68c7527b1ca326defa680d8df90c1b8d2d57de2 ]]
[[ $(find .scratch/T313/overlay -type f | wc -l) == 7 ]]
(cd .scratch/T313/overlay && sha256sum -c ../manifest)
mkdir -m700 "$d"
mkdir "$d"/{home,tmp,cache,logs,bin,probe}
cp -a --reflink=auto .scratch/T003/basalt "$d/src"
cp probes/ista_variable_build/{build.sh,inside.sh} "$d/probe/"
cp .scratch/T313/manifest "$d/probe/manifest"
cp -a .scratch/T313/overlay "$d/probe/overlay"
exec bwrap --unshare-all --unshare-user --disable-userns --die-with-parent --new-session --clearenv \
 --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/bin /sbin --symlink usr/lib /lib --symlink usr/lib /lib64 \
 --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind /opt/cuda /opt/cuda \
 --ro-bind "$d/probe" /probe --bind "$d" /lab --bind "$d/src" /src --bind "$d/tmp" /tmp \
 --proc /proc --remount-ro /proc --dev /dev --remount-ro /dev --remount-ro / \
 --setenv PATH /opt/cuda/bin:/usr/bin --setenv HOME /lab/home --setenv TMPDIR /lab/tmp \
 --setenv XDG_CACHE_HOME /lab/cache --setenv LC_ALL C --setenv GIT_OPTIONAL_LOCKS 0 \
 --setenv CUDA_VISIBLE_DEVICES '' --setenv UV_OFFLINE 1 --chdir /lab -- \
 nice -n 10 ionice -c 3 timeout -k 10 1200 bash /probe/inside.sh > "$d/logs/build.log" 2>&1
