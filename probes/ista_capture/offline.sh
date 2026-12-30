#!/usr/bin/env bash
set -euo pipefail
umask 077
probe=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
root=$(cd -- "$probe/../.." && pwd -P)
lab="$root/.scratch/T090"
[[ ! -L $lab ]]
args=()
case ${1:-} in
  cached) args=(--ro-bind "$root/.scratch/T071/build" /cache --ro-bind "$root/probes/ista_trace_v2/trace.patch" /trace.patch) ;;
  fresh|test) ;;
  *) echo 'usage: offline.sh test|cached|fresh' >&2; exit 2 ;;
esac
mkdir -p "$lab"/{home,cache,tmp,logs,stage}
exec /usr/bin/bwrap --unshare-all --unshare-user --disable-userns --die-with-parent --new-session --clearenv \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/bin /sbin \
    --symlink usr/lib /lib --symlink usr/lib /lib64 \
    --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind /opt/cuda /opt/cuda \
    --ro-bind "$root/.scratch/T003/basalt" /pin --ro-bind "$probe" /probe "${args[@]}" \
    --bind "$lab" /lab --bind "$lab/tmp" /tmp \
    --proc /proc --remount-ro /proc --dev /dev --remount-ro /dev --remount-ro / \
    --setenv PATH /opt/cuda/bin:/usr/bin --setenv HOME /lab/home \
    --setenv XDG_CACHE_HOME /lab/cache --setenv TMPDIR /lab/tmp \
    --setenv LC_ALL C --setenv PYTHONDONTWRITEBYTECODE 1 --setenv GIT_OPTIONAL_LOCKS 0 \
    --setenv CUDA_VISIBLE_DEVICES '' --setenv UV_OFFLINE 1 --setenv CMAKE_BUILD_PARALLEL_LEVEL 2 \
    --chdir /lab -- /usr/bin/nice -n 10 ionice -c 3 timeout -k 10 1000 bash /probe/inside.sh "$1"
