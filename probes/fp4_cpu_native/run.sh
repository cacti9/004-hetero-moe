#!/bin/bash
set -euo pipefail
umask 077
ulimit -c 0
ulimit -v 4194304
export GIT_OPTIONAL_LOCKS=0
s=$PWD/.scratch/T003/basalt
p=$PWD/probes/fp4_cpu_native
t=$PWD/.scratch/T203
[[ $(git -C "$s" rev-parse HEAD) == b9761d8d944888a0b8de5b568f7e4b24e1f1580d && -z $(git -C "$s" status --porcelain --untracked-files=all) ]]
mkdir -p "$t/tmp"
exec taskset -c 0 nice -n 10 bwrap --unshare-all --unshare-user --disable-userns --die-with-parent --new-session --clearenv \
 --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 --ro-bind /etc/ld.so.cache /etc/ld.so.cache \
 --ro-bind "$s" /src --ro-bind "$p" /probe --bind "$t" /work --bind "$t/tmp" /tmp \
 --ro-bind "$PWD/probes/fp4_type39/witness.py" /lab/probes/fp4_type39/witness.py --ro-bind "$PWD/.scratch/T133" /lab/.scratch/T133 \
 --proc /proc --remount-ro /proc --dev /dev --remount-ro /dev --remount-ro / --chdir /work \
 --setenv PATH /usr/bin --setenv HOME /work --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 --setenv LC_ALL C \
 /bin/bash /probe/build.sh "$@"
