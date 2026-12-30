#!/usr/bin/env bash
# Offline only: host mock tests, compile/link, static inspection. Never run link-check.
set -euo pipefail
umask 077
ulimit -c 0
ulimit -v 6291456
here=$(cd "$(dirname "$0")" && pwd -P)
root=$(cd "$here/../.." && pwd -P)
src=$root/.scratch/T003/basalt
lab=$root/.scratch/T160
export GIT_OPTIONAL_LOCKS=0
head=$(git -C "$src" rev-parse HEAD)
status=$(git -C "$src" status --porcelain --untracked-files=all)
[[ $head == b9761d8d944888a0b8de5b568f7e4b24e1f1580d && -z $status ]]
mkdir -p "$lab"/{tmp,home}
exec /usr/bin/bwrap --unshare-all --unshare-user --disable-userns --die-with-parent --new-session --clearenv \
 --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/bin /sbin --symlink usr/lib /lib --symlink usr/lib /lib64 \
 --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind /opt/cuda /opt/cuda --ro-bind "$src" /src \
 --ro-bind "$here" /probe --ro-bind "$root/probes/fp4_gpu_control" /fixture --bind "$lab" /lab --bind "$lab/tmp" /tmp \
 --proc /proc --remount-ro /proc --dev /dev --remount-ro /dev --remount-ro / \
 --setenv PATH /opt/cuda/bin:/usr/bin --setenv HOME /lab/home --setenv TMPDIR /lab/tmp --setenv LC_ALL C \
 --setenv OMP_NUM_THREADS 1 --setenv CUDA_VISIBLE_DEVICES '' --chdir /lab -- /usr/bin/nice -n 10 /bin/bash -euo pipefail -c '
  find /src/include /src/src /probe /fixture /opt/cuda/targets/x86_64-linux/include -type f -print0 | sort -z | xargs -0 sha256sum > inputs.sha256
  sha256sum /usr/bin/g++ /opt/cuda/bin/{nvcc,ptxas} /opt/cuda/lib/libcudart_static.a >> inputs.sha256
  flags=(-std=c++20 -O3 -I/fixture -I/src/include -I/src/src -DBASALT_CUDA_CC=120 -DBASALT_NVTX=1)
  g++ "${flags[@]}" -Wall -Wextra -Werror -ffp-contract=off /probe/test.cpp -o host-check
  ./host-check
  g++ "${flags[@]}" -Wall -Wextra -Werror -ffp-contract=off -I/opt/cuda/include -c /probe/control.cpp -o control.o
  for file in /src/src/models/deepseek41/ops.cu /src/src/kernels/cuda/{iq_kernels,row_norm,exl3_kernels}.cu; do
    nvcc "${flags[@]}" -DNDEBUG --threads 1 --generate-code=arch=compute_120,code=sm_120 -c "$file" -o "${file##*/}.o"
  done
  g++ control.o ops.cu.o iq_kernels.cu.o row_norm.cu.o exl3_kernels.cu.o -L/opt/cuda/lib \
   -lcudart_static -lpthread -ldl -lrt -Wl,-Map=link.map -o link-check
  chmod 600 link-check
  nm -C link-check > symbols
  grep -F " T basalt::kernels::native_expert_grouped_clamped(" symbols
  grep -F " T basalt::models::deepseek41::put_words(" symbols
  grep -F " T grouped_checked_after_external_admission(" symbols
  sha256sum --check --quiet inputs.sha256
  sha256sum inputs.sha256 host-check link-check > artifacts.sha256
  echo "LINK ONLY; no GPU entry point executed"
'
