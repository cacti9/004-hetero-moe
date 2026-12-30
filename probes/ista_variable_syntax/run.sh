#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
d=$PWD/.scratch/T307
[[ $# == 0 && ! -L .scratch && ! -e $d && ! -L $d ]]
mkdir -m700 "$d"
mkdir "$d"/{home,tmp,cache,logs}
exec bwrap --unshare-all --unshare-user --disable-userns --die-with-parent --new-session --clearenv \
 --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/bin /sbin --symlink usr/lib /lib --symlink usr/lib /lib64 \
 --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind /opt/cuda /opt/cuda \
 --ro-bind "$PWD/.scratch/T003/basalt" /src --ro-bind "$PWD/.scratch/T302/overlay" /overlay \
 --ro-bind "$PWD/probes/ista_variable_syntax/inside.sh" /inside.sh --bind "$d" /lab --bind "$d/tmp" /tmp \
 --proc /proc --remount-ro /proc --dev /dev --remount-ro /dev --remount-ro / \
 --setenv PATH /usr/bin --setenv HOME /lab/home --setenv TMPDIR /lab/tmp --setenv XDG_CACHE_HOME /lab/cache \
 --setenv LC_ALL C --setenv CUDA_VISIBLE_DEVICES '' --setenv OMP_NUM_THREADS 1 --chdir /lab -- \
 nice -n 10 ionice -c 3 timeout -k 10 600 bash /inside.sh > "$d/logs/run.log" 2>&1
