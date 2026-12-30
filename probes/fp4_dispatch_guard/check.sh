#!/usr/bin/env bash
# No device, link or launcher. Prints the private patched source directory.
set -euo pipefail
umask 077
ulimit -c 0
ulimit -v 6291456
here=$(cd "$(dirname "$0")" && pwd -P)
root=$(cd "$here/../.." && pwd -P)
src=$root/.scratch/T003/basalt
rev=b9761d8d944888a0b8de5b568f7e4b24e1f1580d
export GIT_OPTIONAL_LOCKS=0 GIT_NO_REPLACE_OBJECTS=1
[[ $(git -C "$src" rev-parse HEAD) == "$rev" ]]
mkdir -p "$root/.scratch/T161"
lab=$(mktemp -d "$root/.scratch/T161/build.XXXXXXXX")
mkdir "$lab"/{tmp,home,src}
git -C "$src" archive "$rev" include src | tar -xf - -C "$lab/src"
(cd "$lab/src" && git apply --no-index --whitespace=error "$here/guard.patch")
cp "$here/guard.hpp" "$lab/src/src/kernels/cuda/guard.hpp"
printf 'patched tree: %s/src\n' "$lab"
exec /usr/bin/bwrap --unshare-all --unshare-user --disable-userns --die-with-parent --new-session --clearenv \
 --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/bin /sbin --symlink usr/lib /lib --symlink usr/lib /lib64 \
 --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind /opt/cuda /opt/cuda \
 --ro-bind "$here" /probe --bind "$lab" /lab --ro-bind "$lab/src" /lab/src --bind "$lab/tmp" /tmp \
 --proc /proc --remount-ro /proc --dev /dev --remount-ro /dev --remount-ro / \
 --setenv PATH /opt/cuda/bin:/usr/bin --setenv HOME /lab/home --setenv TMPDIR /lab/tmp --setenv LC_ALL C \
 --setenv OMP_NUM_THREADS 1 --setenv CUDA_VISIBLE_DEVICES '' --chdir /lab -- /usr/bin/nice -n 10 /bin/bash -euo pipefail -c '
  flags=(-std=c++20 -O3 -I/lab/src/include -I/lab/src/src -DBASALT_CUDA_CC=120 -DBASALT_NVTX=1)
  g++ "${flags[@]}" -Wall -Wextra -Werror /probe/test.cpp -o test
  ./test
  d=src/src/kernels/cuda
  sed -n "/^bool sm90_usable(/,/^}/p" "$d/iq_kernels_launch.cuh" >helpers.inc
  sed -n "/^void check(/,/^}/p" "$d/iq_kernels_vecdot.cuh" >>helpers.inc
  sed -n "/^template<unsigned Threads = 256,/,/^}/p" "$d/gu2.cuh" >>helpers.inc
  g++ "${flags[@]}" -I/lab -Wall -Wextra -Werror /probe/mock.cpp -o mock
  ./mock
  nvcc "${flags[@]}" -DNDEBUG --threads 1 --generate-code=arch=compute_120,code=sm_120 -c /lab/src/src/kernels/cuda/iq_kernels.cu -o iq.o
  nm -C iq.o | grep -F " T t161::snapshot()"
  sha256sum iq.o /probe/guard.patch src/src/kernels/cuda/{guard.hpp,iq_kernels.cu,iq_kernels_launch.cuh,iq_kernels_vecdot.cuh,gu2.cuh}
'
