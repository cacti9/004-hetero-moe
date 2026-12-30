#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
out="$root/.scratch/T019"
metal=${TT_METAL_RUNTIME_ROOT:-/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal}
mkdir -p -- "$out"
ulimit -c 0
exec /usr/bin/bwrap --die-with-parent --unshare-net --unshare-pid \
  --ro-bind / / --dev /dev --proc /proc --tmpfs /sys \
  --bind "$out" "$out" --chdir "$root" --clearenv \
  --setenv PATH /usr/bin:/bin --setenv HOME "$out" --setenv TMPDIR "$out" \
  --setenv XDG_CACHE_HOME "$out" --setenv TT_METAL_CACHE "$out" \
  --setenv TT_METAL_RUNTIME_ROOT "$metal" \
  --setenv TT_METAL_MOCK_CLUSTER_DESC_PATH "$metal/tt_metal/third_party/tt-cluster-descriptors/blackhole/p100_cluster_desc/p100_cluster_desc.yaml" \
  --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 \
  --setenv PYTHONDONTWRITEBYTECODE 1 --setenv GIT_NO_OPTIONAL_LOCKS 1 \
  -- /usr/bin/python "$root/probes/stq_scale/run.py"
