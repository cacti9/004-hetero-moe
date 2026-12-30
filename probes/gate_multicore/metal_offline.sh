#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
lab=$(realpath -e "$(dirname "$0")/../..")
out="$lab/.scratch/T023"
export TMPDIR="$out" HOME="$out" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$out"/{home,tmp,cache,config,data,state}
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
saved="$lab/.scratch/T010/physical-lab-tmp/tmp/umd_qdCZxb/cluster_descriptor.yaml"
exec bwrap --die-with-parent --unshare-net --unshare-pid --ro-bind / / --dev /dev --proc /proc \
  --bind "$out" "$out" --chdir "$out" --clearenv --setenv PATH /usr/bin:/bin \
  --setenv HOME "$out/home" --setenv TMPDIR "$out/tmp" --setenv PYTHONDONTWRITEBYTECODE 1 \
  --setenv XDG_CACHE_HOME "$out/cache" --setenv XDG_CONFIG_HOME "$out/config" --setenv XDG_DATA_HOME "$out/data" --setenv XDG_STATE_HOME "$out/state" \
  --setenv TT_METAL_RUNTIME_ROOT "$tt" --setenv TT_METAL_CACHE "$out/cache/tt-metal" \
  --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 \
  bash -euc '
    lab=$1 out=$2 tt=$3 saved=$4
    [[ ! -e /dev/tenstorrent && ! -e /dev/dri && ! -e /dev/nvidia0 && ! -e /dev/kfd ]]
    cd "$lab"
    { commit=$(git --no-optional-locks -C "$tt" rev-parse HEAD); echo "Metalium HEAD $commit"; [[ $commit == cbd2992f8c73d2f440aa67626cb841eb1510b814 ]]; sha256sum "$saved" "$tt/build-arch/compile_commands.json" "$tt/build-arch/tt_metal/libtt_metal.so"; } > "$out/metal-identity.log" 2>&1
    python3 -B probes/gate_multicore/build.py > "$out/metal-build.log" 2>&1
    python3 -B probes/gate_multicore/build.py --check-physical-source > "$out/metal-physical-syntax.log" 2>&1
    ldd "$out/metal_host" > "$out/metal-ldd.log"
    python3 -B probes/gate_multicore/offline.py > "$out/offline.log" 2>&1
    python3 -B probes/gate_multicore/control_reference.py > "$out/control-reference.log" 2>&1
    host="$out/metal_host"; fixture="$lab/.scratch/T022"; kernels="$lab/probes/gate_multicore/kernels"
    {
      for rows in 1 2 4 8 32; do "$host" "$rows" "$fixture" "$kernels" 8x9 --check-descriptor "$saved" "$out/control-reference.bf16"; done
      reject() { local want=$1 text=$2 rc=0 output; shift 2; output=$("$host" "$@" 2>&1) || rc=$?; printf "negative status=%s: %s\n" "$rc" "$output"; [[ $rc == "$want" && $output == *"$text"* && $output != *"begin physical discovery"* ]]; }
      reject 2 "physical execution disabled" 1 "$fixture" "$kernels" 8x9 --physical-authorized
      reject 2 "usage:" 1 "$fixture" "$kernels" 8x9
      reject 1 "unsupported row count" 3 "$fixture" "$kernels" 8x9 --check-descriptor "$saved"
      reject 1 "fewer than 72 workers" 1 "$fixture" "$kernels" 8x8 --check-descriptor "$saved"
      reject 1 "must be absolute" 1 "$fixture" relative 8x9 --check-descriptor "$saved"
      reject 1 "missing kernel" 1 "$fixture" "$out" 8x9 --check-descriptor "$saved"
      reject 1 "wrong fixture size" 1 "$out" "$kernels" 8x9 --check-descriptor "$saved"
      python3 -B -c "from pathlib import Path; import sys; s=Path(sys.argv[1]).read_text(); assert s.count(\"0000:19:00.0\")==1; Path(sys.argv[2]).write_text(s.replace(\"0000:19:00.0\",\"0000:1a:00.0\"))" "$saved" "$out/wrong-bdf.yaml"
      reject 1 "descriptor does not contain exactly" 1 "$fixture" "$kernels" 8x9 --check-descriptor "$out/wrong-bdf.yaml"
    } > "$out/metal-offline.log" 2>&1
    sha256sum probes/gate_multicore/{metal_host.cpp,build.py,metal_offline.sh,control_reference.py} probes/gate_multicore/kernels/*.cpp "$out/metal_host" > "$out/metal-host.sha256"
  ' _ "$lab" "$out" "$tt" "$saved"
