#!/usr/bin/env bash
# Offline validation of the physical-gated ELF, with no accelerator nodes or network.
set -euo pipefail
export PATH=/usr/bin:/bin
umask 077
ulimit -c 0
[[ $# == 0 ]]
lab=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/..")
out="$lab/.scratch/T017"
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
[[ $(realpath -m "$out") == "$out" && ! -L "$out" ]]
mkdir "$out"
mkdir "$out"/{home,tmp,cache,config,data,state}
exec bwrap --die-with-parent --unshare-net --unshare-pid --ro-bind / / --dev /dev --proc /proc \
    --bind "$out" "$out" --bind "$out/tmp" /tmp --chdir "$lab" --clearenv --setenv PATH "$PATH" \
    --setenv HOME "$out/home" --setenv TMPDIR "$out/tmp" --setenv XDG_CACHE_HOME "$out/cache" \
    --setenv XDG_CONFIG_HOME "$out/config" --setenv XDG_DATA_HOME "$out/data" --setenv XDG_STATE_HOME "$out/state" \
    bash -euc '
        set -o pipefail
        out=$1; tt=$2; lab=$PWD; build="$tt/build-arch"
        probe="$lab/probes/bfp2_long"; prior="$lab/.scratch/T015"; exe="$out/bfp2_long_physical"
        saved="$lab/.scratch/T010/physical-lab-tmp/tmp/umd_qdCZxb/cluster_descriptor.yaml"
        sfpi="$tt/runtime/sfpi/compiler/bin/riscv-tt-elf-g++"
        [[ ! -e /dev/tenstorrent && ! -e /dev/dri && ! -e /dev/nvidia0 && ! -e /dev/kfd ]]
        {
            sha256sum -c "$prior/offline.sha256"
            sha256sum -c .scratch/T011/authorized.sha256
            sha256sum -c "$prior/t011-preservation.sha256"
            diff -qr probes/bfp2_reduce/kernels "$probe/kernels"
        } > "$out/prior-evidence.log" 2>&1
        {
            read -r label branch commit < "$prior/build-identity.log"
            [[ "$label $branch $commit" == "Metalium HEAD cbd2992f8c73d2f440aa67626cb841eb1510b814" ]]
            [[ $(git --no-optional-locks -C "$tt" rev-parse HEAD) == "$commit" ]]
            tail -n +2 "$prior/build-identity.log" | sha256sum -c -
            "$sfpi" --version
        } > "$out/runtime-identity.log" 2>&1
        python3 -B scripts/build_bfp2_t017.py > "$out/build.log" 2>&1
        ldd "$exe" > "$out/ldd.log"
        grep -F "libtt_metal.so => $build/tt_metal/libtt_metal.so " "$out/ldd.log"
        grep -F "libtt-umd.so.0 => $build/tt_metal/third_party/umd/lib/libtt-umd.so.0 " "$out/ldd.log"
        if grep -F "not found" "$out/ldd.log"; then exit 1; fi
        {
            for k in 2304 5120; do
                d="$prior/k$k"
                "$exe" "$k" "$d/activation.bf16" "$d/weights.bfp2" "$d/control.bf16" \
                    "$d/expected.bf16" "$probe/kernels" --check-descriptor "$saved"
            done
            shopt -s nullglob
            args=(2304 "$prior/k2304/activation.bf16" "$prior/k2304/weights.bfp2" \
                "$prior/k2304/control.bf16" "$prior/k2304/expected.bf16" "$probe/kernels")
            for setting in missing wrong-bdf mock simulator emulation; do
                rc=0; envargs=()
                case "$setting" in
                    wrong-bdf) envargs=(TT_VISIBLE_DEVICES=0000:1a:00.0);;
                    mock) envargs=(TT_VISIBLE_DEVICES=0000:19:00.0 TT_METAL_MOCK_CLUSTER_DESC_PATH="$saved");;
                    simulator) envargs=(TT_VISIBLE_DEVICES=0000:19:00.0 TT_METAL_SIMULATOR=1);;
                    emulation) envargs=(TT_VISIBLE_DEVICES=0000:19:00.0 TT_METAL_EMULE_MODE=1);;
                esac
                output=$(env "${envargs[@]}" "$exe" "${args[@]}" --physical-authorized 2>&1) || rc=$?
                printf "negative gate %s status=%s: %s\n" "$setting" "$rc" "$output"
                [[ $rc == 1 && $output == *"requires the exact reserved PCI BDF"* && $output != *"begin physical discovery"* ]]
            done
            python3 -B .scratch/T010/tmpfile-host-repro.py lab-tmp-bind
        } > "$out/offline.log" 2>&1
        awk '\''$2=="=>" && $3 ~ /^\// {print $3} $1 ~ /^\// {print $1}'\'' "$out/ldd.log" > "$out/loader-paths.list"
        mapfile -t deps < "$out/loader-paths.list"
        [[ ${#deps[@]} -gt 2 ]]
        sha256sum "$exe" "$probe/main.cpp" "$probe/kernels/"*.cpp "$prior"/k{2304,5120}/{activation.bf16,weights.bfp2,control.bf16,expected.bf16} \
            "$saved" "$build/compile_commands.json" "$sfpi" "${deps[@]}" .scratch/T010/tmpfile-host-repro.py \
            scripts/{build_bfp2_t017.py,validate_bfp2_t017.sh,run_bfp2_t017.sh,check_bfp2_mount_t017.sh} > "$out/authorized.sha256"
        echo "T017 synthetic-device build and validation passed: $out"
    ' _ "$out" "$tt"
