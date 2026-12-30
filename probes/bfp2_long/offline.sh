#!/usr/bin/env bash
# Host validation only. No real device nodes or network in the namespace.
set -euo pipefail
export PATH=/usr/bin:/bin
umask 077
ulimit -c 0
[[ $# == 0 ]] || exit 2
lab=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/../..")
out="$lab/.scratch/T015"
[[ $(realpath -m "$out") == "$out" && ! -L "$out" ]]
mkdir -p "$out"
for name in home tmp cache config data state; do
    [[ ! -L "$out/$name" ]]
    mkdir -p "$out/$name"
done
probe="$lab/probes/bfp2_long"
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
build="$tt/build-arch"
# Use a saved descriptor only. Do not use live discovery, even to refresh it.
saved="$lab/.scratch/T010/physical-lab-tmp/tmp/umd_qdCZxb/cluster_descriptor.yaml"
exec bwrap --die-with-parent --unshare-net --unshare-pid --ro-bind / / --dev /dev --proc /proc \
    --bind "$out" "$out" --chdir "$out" --clearenv --setenv PATH "$PATH" \
    --setenv HOME "$out/home" --setenv TMPDIR "$out/tmp" --setenv XDG_CACHE_HOME "$out/cache" \
    --setenv XDG_CONFIG_HOME "$out/config" --setenv XDG_DATA_HOME "$out/data" --setenv XDG_STATE_HOME "$out/state" \
    --setenv TT_METAL_RUNTIME_ROOT "$tt" --setenv TT_METAL_CACHE "$out/cache/tt-metal" \
    bash -euc '
        lab=$1; out=$2; probe=$3; tt=$4; build=$5; saved=$6
        [[ ! -e /dev/tenstorrent && ! -e /dev/dri && ! -e /dev/nvidia0 && ! -e /dev/kfd ]]
        cd "$lab"
        {
            commit=$(git --no-optional-locks -C "$tt" rev-parse HEAD)
            printf "Metalium HEAD %s\n" "$commit"
            [[ $commit == cbd2992f8c73d2f440aa67626cb841eb1510b814 ]]
            sha256sum "$saved" "$build/compile_commands.json" "$build/tt_metal/libtt_metal.so"
        } > "$out/build-identity.log" 2>&1
        python3 -B "$probe/fixtures.py" > "$out/fixtures.log" 2>&1
        python3 -B "$probe/build.py" > "$out/build.log" 2>&1
        python3 -B "$probe/build.py" --check-physical-source > "$out/physical-source.log" 2>&1
        python3 -B "$probe/check_packer.py" > "$out/packer.log" 2>&1
        {
            for k in 2304 5120; do
                d="$out/k$k"
                "$out/bfp2_long" "$k" "$d/activation.bf16" "$d/weights.bfp2" \
                    "$d/control.bf16" "$d/expected.bf16" "$probe/kernels" --check-descriptor "$saved"
            done
            d="$out/k2304"
            args=(2304 "$d/activation.bf16" "$d/weights.bfp2" "$d/control.bf16" "$d/expected.bf16" "$probe/kernels")
            reject() {
                local want=$1 message=$2 rc=0 output
                shift 2
                output=$("$out/bfp2_long" "$@" 2>&1) || rc=$?
                printf "negative status=%s: %s\n" "$rc" "$output"
                [[ $rc == "$want" && $output == *"$message"* && $output != *"begin physical discovery"* ]]
            }
            reject 2 "physical execution disabled" "${args[@]}" --physical-authorized
            reject 2 "usage:" "${args[@]}"
            reject 1 "K must be 2304 or 5120" 64 "${args[@]:1}" --check-descriptor "$saved"
            reject 1 "kernel directory must be absolute" "${args[@]:0:5}" relative --check-descriptor "$saved"
            reject 1 "missing kernel:" "${args[@]:0:5}" "$out" --check-descriptor "$saved"
            reject 1 "wrong size or cannot open" "${args[@]:0:2}" "$d/expected.bf16" "${args[@]:3}" --check-descriptor "$saved"
            python3 -B -c "from pathlib import Path; import sys; s=Path(sys.argv[1]).read_text(); assert s.count(\"0000:19:00.0\")==1; Path(sys.argv[2]).write_text(s.replace(\"0000:19:00.0\",\"0000:1a:00.0\"))" "$saved" "$out/wrong-bdf.yaml"
            reject 1 "descriptor does not contain exactly" "${args[@]}" --check-descriptor "$out/wrong-bdf.yaml"
        } > "$out/offline.log" 2>&1
        if [[ -f "$out/t011-preservation.sha256" ]]; then
            sha256sum -c "$out/t011-preservation.sha256" > "$out/t011-preservation.log"
        fi
        sha256sum "$probe"/*.py "$probe"/*.sh "$probe/main.cpp" "$probe/kernels"/*.cpp \
            probes/bfp2_host/{run.py,probe.cpp} "$out/bfp2_long" "$out"/k{2304,5120}/* > "$out/offline.sha256"
        echo "T015 host-only validation passed: $out"
    ' _ "$lab" "$out" "$probe" "$tt" "$build" "$saved"
