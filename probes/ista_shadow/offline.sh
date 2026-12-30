#!/usr/bin/env bash
# Run from any directory. All writable build paths live inside T094.
set -euo pipefail
umask 077
probe=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
root=$(cd -- "$probe/../.." && pwd -P)
lab="$root/.scratch/T094"
[[ ! -L $lab ]]
case ${1:-} in
  stock) mkdir "$lab"; mkdir "$lab"/{home,cache,tmp,logs,stage} ;;
  shadow|test) [[ -d $lab && -f $lab/logs/stock.ok ]] ;;
  *) echo 'usage: offline.sh stock|shadow|test' >&2; exit 2 ;;
esac
exec nice -n 10 ionice -c 3 /usr/bin/bwrap --unshare-all --unshare-user --disable-userns --die-with-parent --new-session --clearenv \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/bin /sbin \
    --symlink usr/lib /lib --symlink usr/lib /lib64 \
    --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind /opt/cuda /opt/cuda \
    --ro-bind "$root/.scratch/T003/basalt" /pin --ro-bind "$probe" /probe \
    --ro-bind "$root/probes/ista_trace_v2" /v2 \
    --bind "$lab" /lab --bind "$lab/tmp" /tmp \
    --proc /proc --remount-ro /proc --dev /dev --remount-ro /dev --remount-ro / \
    --setenv PATH /opt/cuda/bin:/usr/bin --setenv HOME /lab/home \
    --setenv XDG_CACHE_HOME /lab/cache --setenv TMPDIR /lab/tmp \
    --setenv LC_ALL C --setenv PYTHONDONTWRITEBYTECODE 1 --setenv GIT_OPTIONAL_LOCKS 0 \
    --setenv CUDA_VISIBLE_DEVICES '' --setenv UV_OFFLINE 1 --setenv CMAKE_BUILD_PARALLEL_LEVEL 2 \
    --chdir /lab -- /usr/bin/bash /probe/inside.sh "$1"
