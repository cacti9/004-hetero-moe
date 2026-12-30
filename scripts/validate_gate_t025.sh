#!/usr/bin/env bash
# T025 offline-only build, cross-compilation, validation, manifest sealing, and tamper tests.
# Runs strictly inside a device-free Bubblewrap namespace with no accelerator nodes or network.
set -euo pipefail
export PATH=/usr/bin:/bin
umask 077
ulimit -c 0
[[ $# == 0 ]]

lab=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/..")
out="$lab/.scratch/T025"
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
[[ $(realpath -m "$out") == "$out" && ! -L "$out" ]]

rm -rf "$out"
mkdir -p "$out"/{home,tmp,cache,config,data,state}

exec bwrap --die-with-parent --unshare-net --unshare-pid --ro-bind / / --dev /dev --proc /proc \
    --bind "$out" "$out" --bind "$out/tmp" /tmp --chdir "$lab" --clearenv --setenv PATH "$PATH" \
    --setenv HOME "$out/home" --setenv TMPDIR "$out/tmp" --setenv PYTHONDONTWRITEBYTECODE 1 \
    --setenv XDG_CACHE_HOME "$out/cache" --setenv XDG_CONFIG_HOME "$out/config" \
    --setenv XDG_DATA_HOME "$out/data" --setenv XDG_STATE_HOME "$out/state" \
    --setenv TT_METAL_RUNTIME_ROOT "$tt" --setenv TT_METAL_CACHE "$out/cache/tt-metal" \
    --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 \
    bash -euc '
        set -o pipefail
        out=$1; tt=$2; lab=$PWD; build="$tt/build-arch"
        saved="$lab/.scratch/T010/physical-lab-tmp/tmp/umd_qdCZxb/cluster_descriptor.yaml"
        sfpi="$tt/runtime/sfpi/compiler/bin/riscv-tt-elf-g++"
        kernels="$lab/probes/gate_multicore/kernels"
        fixture="$lab/.scratch/T022"
        ctrl_ref="$lab/.scratch/T023/control-reference.bf16"
        offline_exe="$out/gate_multicore_offline"
        phys_exe="$out/gate_multicore_physical"

        # 0. Device-free sandbox verification
        bash "$lab/scripts/check_gate_mount_t025.sh" --offline-sandbox \
            "$(stat -c '\''%d:%i'\'' "$out/tmp")" "$lab/.scratch/T010/tmpfile-host-repro.py" \
            > "$out/sandbox-mount.log" 2>&1

        # 1. Prior evidence preservation & runtime identity
        {
            echo "=== T023 preservation ==="
            sha256sum -c "$lab/.scratch/T023/metal-host.sha256"
            echo "=== T022 manifest ==="
            python3 -B -c "
import hashlib, json
from pathlib import Path
m = json.loads(Path(\"$fixture/manifest.json\").read_text())
for name, info in m[\"files\"].items():
    data = (Path(\"$fixture\") / name).read_bytes()
    assert len(data) == info[\"bytes\"] and hashlib.sha256(data).hexdigest() == info[\"sha256\"], name
print(\"T022 verified files:\", len(m[\"files\"]))
"
            echo "=== Kernel diff vs T017 compute ==="
            diff -u "$lab/probes/bfp2_long/kernels/compute.cpp" "$kernels/compute.cpp"
            echo "=== T024 review artifact exists ==="
            test -s "$lab/reports/gate-multicore-review.md"
            echo "=== TT-Metal identity ==="
            commit=$(git --no-optional-locks -C "$tt" rev-parse HEAD)
            echo "Metalium HEAD $commit"
            [[ $commit == cbd2992f8c73d2f440aa67626cb841eb1510b814 ]]
            sha256sum "$saved" "$build/compile_commands.json" "$build/tt_metal/libtt_metal.so"
            "$sfpi" --version
        } > "$out/runtime-identity.log" 2>&1

        # 2. Shell syntax checks for all T025 scripts
        for s in scripts/check_gate_mount_t025.sh scripts/run_gate_t025.sh scripts/validate_gate_t025.sh; do
            bash -n "$s"
        done

        # 3. Build both offline-only and physical-gated executables (no physical dispatch!)
        python3 -B scripts/build_gate_t025.py --offline > "$out/build-offline.log" 2>&1
        python3 -B scripts/build_gate_t025.py --physical > "$out/build-physical.log" 2>&1
        ldd "$phys_exe" > "$out/ldd-physical.log"
        grep -F "libtt_metal.so => $build/tt_metal/libtt_metal.so " "$out/ldd-physical.log"
        grep -F "libtt-umd.so.0 => $build/tt_metal/third_party/umd/lib/libtt-umd.so.0 " "$out/ldd-physical.log"
        if grep -F "not found" "$out/ldd-physical.log"; then exit 1; fi

        # 4. Offline Blackhole RISC-V cross-compilation of reader, writer, and FP32-dest compute (all 3 TRISCs)
        python3 -B scripts/check_gate_kernels_t025.py > "$out/kernel-cross-compile.log" 2>&1

        # 5. Built-in decoder and mocked lifecycle/exception self-tests on both ELFs
        {
            "$offline_exe" --self-test-decoder
            "$offline_exe" --self-test-lifecycle
            "$phys_exe" --self-test-decoder
            "$phys_exe" --self-test-lifecycle
        } > "$out/self-tests.log" 2>&1

        # 6. Full offline fixture, control decode, comparator, 11x10 & 8x9 grid, and descriptor checks (rows 1,2,4,8,32)
        {
            for rows in 1 2 4 8 32; do
                "$phys_exe" "$rows" "$fixture" "$kernels" 11x10 --check-descriptor "$saved" "$ctrl_ref"
            done
            # Optional synthetic 8x9 baseline grid check
            "$offline_exe" 1 "$fixture" "$kernels" 8x9 --check-descriptor "$saved" "$ctrl_ref"
        } > "$out/offline-positive.log" 2>&1

        # 7. Negative tests: auth refusal, env guards, malformed fixtures, bad grids, bad descriptor
        {
            reject() {
                local exe=$1 want=$2 text=$3 rc=0 output
                shift 3
                output=$("$exe" "$@" 2>&1) || rc=$?
                printf "negative rc=%s (%s): %s\n" "$rc" "$(basename "$exe")" "$output"
                [[ $rc == "$want" && $output == *"$text"* && $output != *"begin physical discovery"* ]]
            }
            reject_env() {
                local want=$1 text=$2 rc=0 output
                shift 2
                output=$(env "$@" "$phys_exe" 1 "$fixture" "$kernels" 11x10 --physical-authorized 2>&1) || rc=$?
                printf "negative-env rc=%s: %s\n" "$rc" "$output"
                [[ $rc == "$want" && $output == *"$text"* && $output != *"begin physical discovery"* ]]
            }

            # Offline build refuses --physical-authorized
            reject "$offline_exe" 2 "physical execution disabled" 1 "$fixture" "$kernels" 11x10 --physical-authorized
            reject "$phys_exe" 2 "usage:" 1 "$fixture" "$kernels" 11x10

            # Physical build refuses missing/wrong env BEFORE any discovery
            reject_env 1 "physical runtime requires exact reserved BDF" -i PATH=/usr/bin:/bin
            reject_env 1 "physical runtime requires exact reserved BDF" -i PATH=/usr/bin:/bin TT_VISIBLE_DEVICES=0000:1a:00.0 TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0
            reject_env 1 "physical runtime requires exact reserved BDF" -i PATH=/usr/bin:/bin TT_VISIBLE_DEVICES=0000:19:00.0
            reject_env 1 "physical runtime requires exact reserved BDF" -i PATH=/usr/bin:/bin TT_VISIBLE_DEVICES=0000:19:00.0 TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=1
            reject_env 1 "physical runtime requires exact reserved BDF" -i PATH=/usr/bin:/bin TT_VISIBLE_DEVICES=0000:19:00.0 TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0 TT_METAL_MOCK_CLUSTER_DESC_PATH="$saved"
            reject_env 1 "physical runtime requires exact reserved BDF" -i PATH=/usr/bin:/bin TT_VISIBLE_DEVICES=0000:19:00.0 TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0 TT_METAL_SIMULATOR=1
            reject_env 1 "physical runtime requires exact reserved BDF" -i PATH=/usr/bin:/bin TT_VISIBLE_DEVICES=0000:19:00.0 TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0 TT_METAL_EMULE_MODE=1

            # Input / grid / path / descriptor negatives
            reject "$phys_exe" 1 "unsupported row count" 3 "$fixture" "$kernels" 11x10 --check-descriptor "$saved"
            reject "$phys_exe" 1 "fewer than 72 workers" 1 "$fixture" "$kernels" 8x8 --check-descriptor "$saved"
            reject "$phys_exe" 1 "invalid grid" 1 "$fixture" "$kernels" 0x72 --check-descriptor "$saved"
            reject "$phys_exe" 1 "invalid grid" 1 "$fixture" "$kernels" +11x10 --check-descriptor "$saved"
            reject "$phys_exe" 1 "invalid grid" 1 "$fixture" "$kernels" " 11x10" --check-descriptor "$saved"
            reject "$phys_exe" 1 "must be absolute" 1 "$fixture" relative 11x10 --check-descriptor "$saved"
            reject "$phys_exe" 1 "missing kernel" 1 "$fixture" "$out" 11x10 --check-descriptor "$saved"
            reject "$phys_exe" 1 "wrong fixture size" 1 "$out" "$kernels" 11x10 --check-descriptor "$saved"

            python3 -B -c "from pathlib import Path; import sys; s=Path(sys.argv[1]).read_text(); assert s.count(\"0000:19:00.0\")==1; Path(sys.argv[2]).write_text(s.replace(\"0000:19:00.0\",\"0000:1a:00.0\"))" "$saved" "$out/tmp/wrong-bdf.yaml"
            reject "$phys_exe" 1 "descriptor does not contain exactly" 1 "$fixture" "$kernels" 11x10 --check-descriptor "$out/tmp/wrong-bdf.yaml"

            # Malformed fixture copies in disposable .scratch/T025/tmp/bad_fix/
            python3 -B -c "
from pathlib import Path
import shutil, struct
src = Path(\"$fixture\")
base = Path(\"$out/tmp/bad_fix\")
def make_copy(name):
    d = base / name
    d.mkdir(parents=True, exist_ok=True)
    for fn in (\"gate.bfp2\", \"input-r1.bf16\", \"oracle-packed-r1.f32\"):
        shutil.copy2(src / fn, d / fn)
    return d
# 1. code == 2
d = make_copy(\"code2\"); b = bytearray((d/\"gate.bfp2\").read_bytes()); b[64] = (b[64] & ~3) | 2; (d/\"gate.bfp2\").write_bytes(b)
# 2. exponent == 255
d = make_copy(\"exp255\"); b = bytearray((d/\"gate.bfp2\").read_bytes()); b[0] = 255; (d/\"gate.bfp2\").write_bytes(b)
# 3. exponent == 0 with nonzero code == 1 (T024 LOW-1)
d = make_copy(\"exp0_nz\"); b = bytearray((d/\"gate.bfp2\").read_bytes()); b[0] = 0; b[64] = (b[64] & ~3) | 1; (d/\"gate.bfp2\").write_bytes(b)
# 4. nonfinite activation (BF16 +inf = 0x7f80)
d = make_copy(\"act_inf\"); b = bytearray((d/\"input-r1.bf16\").read_bytes()); b[0:2] = struct.pack(\"<H\", 0x7f80); (d/\"input-r1.bf16\").write_bytes(b)
# 5. nonzero activation padding (row 1, col 0)
d = make_copy(\"act_pad\"); b = bytearray((d/\"input-r1.bf16\").read_bytes()); b[64:66] = struct.pack(\"<H\", 0x3f80); (d/\"input-r1.bf16\").write_bytes(b)
# 6. nonzero oracle padding (row 1, col 0)
d = make_copy(\"ora_pad\"); b = bytearray((d/\"oracle-packed-r1.f32\").read_bytes()); b[2304*4:2304*4+4] = struct.pack(\"<f\", 1.0); (d/\"oracle-packed-r1.f32\").write_bytes(b)
# 7. truncated gate.bfp2
d = make_copy(\"trunc\"); b = (d/\"gate.bfp2\").read_bytes()[:-1]; (d/\"gate.bfp2\").write_bytes(b)
"
            reject "$phys_exe" 1 "reserved code 2" 1 "$out/tmp/bad_fix/code2" "$kernels" 11x10 --check-descriptor "$saved"
            reject "$phys_exe" 1 "non-finite exponent 255" 1 "$out/tmp/bad_fix/exp255" "$kernels" 11x10 --check-descriptor "$saved"
            reject "$phys_exe" 1 "nonzero code with zero exponent" 1 "$out/tmp/bad_fix/exp0_nz" "$kernels" 11x10 --check-descriptor "$saved"
            reject "$phys_exe" 1 "nonfinite activation" 1 "$out/tmp/bad_fix/act_inf" "$kernels" 11x10 --check-descriptor "$saved"
            reject "$phys_exe" 1 "activation padding is nonzero" 1 "$out/tmp/bad_fix/act_pad" "$kernels" 11x10 --check-descriptor "$saved"
            reject "$phys_exe" 1 "oracle padding nonzero" 1 "$out/tmp/bad_fix/ora_pad" "$kernels" 11x10 --check-descriptor "$saved"
            reject "$phys_exe" 1 "wrong fixture size" 1 "$out/tmp/bad_fix/trunc" "$kernels" 11x10 --check-descriptor "$saved"
        } > "$out/offline-negative.log" 2>&1

        # 8. Generate frozen launch_config.json and authorized.sha256 manifest
        python3 -B -c "
import json
from pathlib import Path
cfg = {
    \"task\": \"T025\",
    \"pci_bdf\": \"0000:19:00.0\",
    \"expected_asic\": \"8FB73AF33254E512\",
    \"expected_grid\": \"11x10\",
    \"worker_cores\": 72,
    \"active_rows\": 1,
    \"padded_rows\": 32,
    \"K\": 5120,
    \"N\": 2304,
    \"fp32_dest_acc_en\": True,
    \"math_fidelity\": \"HiFi4\",
    \"dram_programmable_cores\": 0,
    \"control_before_packed\": True,
    \"max_relative_l2\": 0.10,
    \"max_abs_error\": 0.75,
    \"require_finite\": True,
    \"require_zero_padded_rows\": True,
    \"timeout_term_s\": 115,
    \"timeout_kill_after_s\": 5,
    \"tt_metal_revision\": \"cbd2992f8c73d2f440aa67626cb841eb1510b814\",
}
Path(\"$out/launch_config.json\").write_text(json.dumps(cfg, indent=2) + \"\n\")
"
        awk '\''$2=="=>" && $3 ~ /^\// {print $3} $1 ~ /^\// {print $1}'\'' "$out/ldd-physical.log" | sort -u > "$out/loader-paths.list"
        mapfile -t deps < "$out/loader-paths.list"
        [[ ${#deps[@]} -gt 2 ]]
        sha256sum \
            "$phys_exe" "$offline_exe" \
            "$lab/probes/gate_multicore/metal_host_t025.cpp" \
            "$kernels/reader.cpp" "$kernels/compute.cpp" "$kernels/writer.cpp" \
            "$fixture/gate.bfp2" "$fixture/input-r1.bf16" "$fixture/oracle-packed-r1.f32" \
            "$fixture/oracle-stq-r1.f32" "$fixture/manifest.json" \
            "$saved" "$build/compile_commands.json" "$sfpi" "${deps[@]}" \
            "$lab/.scratch/T010/tmpfile-host-repro.py" \
            "$out/launch_config.json" \
            "$lab/scripts/build_gate_t025.py" \
            "$lab/scripts/check_gate_kernels_t025.py" \
            "$lab/scripts/check_gate_mount_t025.sh" \
            "$lab/scripts/validate_gate_t025.sh" \
            "$lab/scripts/run_gate_t025.sh" \
            > "$out/authorized.sha256"

        # 9. Verify real manifest via launcher --verify-manifest-only, then run tamper tests on disposable copies
        {
            bash "$lab/scripts/run_gate_t025.sh" --verify-manifest-only

            python3 -B -c "
from pathlib import Path
import shutil, subprocess

out = Path(\"$out\")
lab = Path(\"$lab\")
orig_manifest = (out / \"authorized.sha256\").read_text()
orig_cfg = (out / \"launch_config.json\").read_text()

cases = [
    (\"tamper_config\", \"launch_config.json\", lambda p: p.write_text(p.read_text().replace(\"0.1\", \"0.2\", 1))),
    (\"tamper_binary\", \"gate_multicore_physical\", lambda p: p.write_bytes(p.read_bytes()[:-1] + bytes([p.read_bytes()[-1] ^ 1]))),
    (\"tamper_fixture\", \"gate.bfp2\", lambda p: p.write_bytes(p.read_bytes()[:-1] + bytes([p.read_bytes()[-1] ^ 1]))),
    (\"tamper_kernel\", \"compute.cpp\", lambda p: p.write_text(p.read_text() + \"// tamper\n\")),
]

for cname, target_name, mutator in cases:
    tdir = out / \"tmp/tamper\" / cname
    tdir.mkdir(parents=True, exist_ok=True)
    (tdir / \"launch_config.json\").write_text(orig_cfg)
    lines = []
    mutated_path = None
    for line in orig_manifest.splitlines():
        digest, path = line.split(\"  \", 1)
        if Path(path).name == target_name:
            copy_p = tdir / target_name
            if not copy_p.exists():
                shutil.copy2(path, copy_p)
            mutated_path = copy_p
            lines.append(f\"{digest}  {copy_p}\")
        elif Path(path).name == \"launch_config.json\":
            lines.append(f\"{digest}  {tdir / '\''launch_config.json'\''}\")
        else:
            lines.append(line)
    assert mutated_path is not None, cname
    (tdir / \"authorized.sha256\").write_text(\"\n\".join(lines) + \"\n\")
    mutator(mutated_path)
    res = subprocess.run(
        [\"bash\", str(lab / \"scripts/run_gate_t025.sh\"), \"--verify-manifest-only\"],
        env={\"PATH\": \"/usr/bin:/bin\", \"T025_MANIFEST_DIR_OVERRIDE\": str(tdir)},
        capture_output=True, text=True,
    )
    print(f\"{cname}: rc={res.returncode} (expected != 0)\")
    assert res.returncode != 0, f\"tamper test {cname} unexpectedly passed!\"
print(\"All 4 manifest tampering tests failed closed as required.\")
"
        } > "$out/manifest-tamper.log" 2>&1

        # Clean up disposable tamper copies so .scratch/T025 stays lean while preserving all logs & manifest
        rm -rf "$out/tmp/tamper" "$out/tmp/bad_fix" "$out/tmp/wrong-bdf.yaml"

        echo "T025 offline build, cross-compile, validation, and manifest sealing PASSED: $out"
    ' _ "$out" "$tt"
