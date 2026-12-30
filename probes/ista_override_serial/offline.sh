#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../.."
root=$PWD
probe=$root/probes/ista_override_serial
old=$root/probes/ista_override_engine
lab=$root/.scratch/T166
pin=$root/.scratch/T003/basalt
rev=b9761d8d944888a0b8de5b568f7e4b24e1f1580d
[[ ! -L $lab && $(git --no-optional-locks -C "$pin" rev-parse HEAD) == "$rev" ]]
mkdir -p "$lab"/{work,tmp,home,out}
export TMPDIR="$lab/tmp"
if [[ ${1:-} == host ]]; then
    g++ -std=c++20 -Wall -Wextra -Werror -O1 -I"$old" -fsanitize=undefined -fno-sanitize-recover=all \
        "$probe/mock.cpp" -o "$lab/out/mock"
    "$lab/out/mock" | tee "$lab/out/host.txt"
    exit
fi
[[ ${1:-} == objects ]]
git --no-optional-locks -C "$pin" archive "$rev" include src | tar -xf - -C "$lab/work"
exec /usr/bin/bwrap --unshare-all --unshare-user --disable-userns --die-with-parent --new-session --clearenv \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/bin /sbin --symlink usr/lib /lib --symlink usr/lib /lib64 \
    --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind /opt/cuda /opt/cuda --ro-bind "$probe" /probe --ro-bind "$old" /old \
    --bind "$lab" /lab --bind "$lab/tmp" /tmp --proc /proc --remount-ro /proc --dev /dev --remount-ro /dev --remount-ro / \
    --setenv PATH /opt/cuda/bin:/usr/bin --setenv HOME /lab/home --setenv LC_ALL C \
    --setenv TMPDIR /tmp --setenv CUDA_VISIBLE_DEVICES '' --chdir /lab/work -- bash /probe/objects.sh
