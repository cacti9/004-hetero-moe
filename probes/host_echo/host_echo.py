#!/usr/bin/env python3
"""Build offline or run one explicitly authorized CUDA/P150 host echo."""

import argparse
from contextlib import ExitStack
import ctypes as C
import fcntl
import json
import os
from pathlib import Path
import re
import resource
import shlex
import stat
import subprocess
import sys
import tempfile

from devices import CARDS, CUDA, GPU_BDF, GPU_NAME, Metal, buffers_for_size
from echo import STAGES, benchmark, validate_counts

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
SCRATCH = LAB / ".scratch/host-echo"
TT_ROOT = LAB.parents[1] / "FROM-GITHUB/tenstorrent/tt-metal"
TT_BUILD = TT_ROOT / "build-arch"


def scratch_dir(prefix):
    if SCRATCH.resolve() != SCRATCH:
        raise RuntimeError(f"refusing symlinked scratch path: {SCRATCH}")
    SCRATCH.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix, dir=SCRATCH))


def clean_env(work):
    for folder in ("home", "tmp", "cache", "config", "data", "state"):
        (work / folder).mkdir()
    return {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": str(work / "home"),
            "TMPDIR": str(work / "tmp"), "TMP": str(work / "tmp"), "TEMP": str(work / "tmp"),
            "XDG_CACHE_HOME": str(work / "cache"), "XDG_CONFIG_HOME": str(work / "config"),
            "XDG_DATA_HOME": str(work / "data"), "XDG_STATE_HOME": str(work / "state"),
            "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1", "PYTHONUNBUFFERED": "1"}


def build():
    """Compile/link a shared adapter without executing or loading it."""
    work = scratch_dir("build-")
    env = clean_env(work)
    data = json.loads((TT_BUILD / "compile_commands.json").read_text())
    entry = next(e for e in data if e["file"].endswith("/matmul_single_core.cpp"))
    args = shlex.split(entry["command"])
    flags = []
    it = iter(args[1:])
    for arg in it:
        if arg in ("-I", "-isystem", "-D"):
            flags.extend((arg, next(it)))
        elif arg.startswith(("-I", "-D")):
            flags.append(arg)
    if Path(args[0]) != Path("/usr/bin/g++"):
        raise RuntimeError(f"unexpected compiler in TT build database: {args[0]}")
    libdirs = [TT_BUILD / p for p in ("tt_metal", "tt_stl", "lib", "tt_metal/third_party/umd/lib")]
    adapter = work / "libhost_echo.so"
    cmd = [args[0], *flags, "-std=c++20", "-O2", "-fPIC", "-shared", "-Wall", "-Wextra",
           "-Wno-missing-field-initializers", str(HERE / "metal_echo.cpp"), "-o", str(adapter),
           *[f"-L{p}" for p in libdirs], *[f"-Wl,-rpath,{p}" for p in libdirs],
           "-Wl,-z,defs", "-ltt_metal", "-ltt_stl", "-ltt-umd", "-ltracy", "-pthread"]
    with (work / "build.log").open("w") as log:
        print(shlex.join(cmd), file=log, flush=True)
        proc = subprocess.run(cmd, env=env, cwd=work, stdout=log, stderr=subprocess.STDOUT)
    if proc.returncode:
        raise RuntimeError(f"compile/link failed: {work / 'build.log'}")
    print(adapter, flush=True)


def no_core_dumps():
    # RLIMIT_CORE alone may be ignored for a piped core handler.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    libc = C.CDLL(None, use_errno=True)
    prctl = libc.prctl
    prctl.argtypes = (C.c_int, C.c_ulong, C.c_ulong, C.c_ulong, C.c_ulong)
    prctl.restype = C.c_int
    if prctl(4, 0, 0, 0, 0) != 0 or prctl(3, 0, 0, 0, 0) != 0:
        raise RuntimeError("could not suppress core dumps")


def normalize_smi_bdf(value):
    # nvidia-smi prints an 8-digit domain; CUDA and Linux use four here.
    domain, bus, function = value.lower().split(":")
    return f"{int(domain, 16):04x}:{bus}:{function}"


def preflight(bdf, work, env):
    """Live-only: operator reservation remains mandatory; this is not a lock on other apps."""
    smi = ["nvidia-smi", "-i", GPU_BDF]

    def query(*args):
        return subprocess.run([*smi, *args], check=True, text=True, capture_output=True,
                              cwd=work, env=env).stdout.strip()

    info = query("--query-gpu=uuid,name,pci.bus_id,driver_version,memory.free,utilization.gpu",
                 "--format=csv,noheader,nounits")
    uuid, name, pci, driver, free, util = (item.strip() for item in info.split(","))
    compute = query("--query-compute-apps=pid", "--format=csv,noheader")
    if (not re.fullmatch(r"GPU-[0-9a-fA-F-]{36}", uuid) or name != GPU_NAME or
            normalize_smi_bdf(pci) != GPU_BDF or compute or int(free) < 1024 or int(util) > 20):
        raise RuntimeError(f"CUDA target unknown or busy: {info!r}, compute PIDs={compute!r}")
    dev_root = Path("/dev/tenstorrent")
    asic = CARDS[bdf]
    node = (dev_root / "by-id" / f"blackhole-{asic}").resolve(strict=True)
    if node.parent != dev_root or not node.name.isdecimal() or not stat.S_ISCHR(node.stat().st_mode):
        raise RuntimeError(f"expected TT character device for ASIC {asic}: {node}")
    device = (Path("/sys/class/tenstorrent") / f"tenstorrent!{node.name}" / "device").resolve(strict=True)
    if (device.name != bdf or (device / "driver").resolve(strict=True).name != "tenstorrent" or
            any((device / key).read_text().strip().lower() != value for key, value in
                {"vendor": "0x1e52", "device": "0xb140", "subsystem_device": "0x0040"}.items())):
        raise RuntimeError(f"TT ASIC {asic} does not resolve to the expected P150a at {bdf}")
    locks = sorted(Path("/dev/shm").glob("TT_UMD_LOCK.*"))
    holders = subprocess.run(["fuser", "-v", node, *locks], text=True, capture_output=True, cwd=work, env=env)
    if holders.returncode != 1 or holders.stdout.strip() or holders.stderr.strip():
        raise RuntimeError(f"TT owner visible or fuser failed: {holders.returncode} {holders.stdout}{holders.stderr}")
    return {"cuda_bdf": GPU_BDF, "cuda_uuid": uuid, "cuda_name": name, "cuda_driver": driver,
            "cuda_free_mib": int(free), "cuda_util_pct": int(util), "tt_bdf": bdf,
            "tt_asic": asic, "tt_node": str(node), "tt_umd_lock_paths": [str(p) for p in locks]}


def worker(args):
    work = Path.cwd()
    if (os.environ.get("HOST_ECHO_WORKER") != str(work) or work.parent != SCRATCH or
            not work.name.startswith("run-") or os.environ.get("TT_VISIBLE_DEVICES") != args.tt_bdf or
            not os.environ.get("CUDA_VISIBLE_DEVICES") or Path(os.environ.get("TMPDIR", "")) != work / "tmp"):
        raise RuntimeError("physical worker must use the guarded launcher")
    no_core_dumps()
    import yaml  # noqa: F401; fail on missing dependency before touching hardware

    with ExitStack() as contexts:
        cuda = CUDA(contexts)
        tt = Metal(contexts, args.adapter, args.tt_bdf)
        print(f"CUDA {GPU_BDF}, TT {args.tt_bdf} logical ID {tt.logical_id}; both contexts live", flush=True)
        results = benchmark(lambda n, mode: buffers_for_size(cuda, tt, n, mode),
                            args.warmup, args.samples, args.host_path)
    # This is intentionally only a candidate: device library teardown may still fail.
    (work / "candidate.json").write_text(json.dumps({
        "schema": 1, "host_path": args.host_path, "warmup_per_size": args.warmup,
        "samples_per_size": args.samples, "cuda_driver_api_version": cuda.driver_api_version,
        "tt_logical_id": tt.logical_id, "quantile_method": "nearest_rank", "sample_columns": STAGES,
        "sizes": results,
    }, indent=2) + "\n")


def run(args):
    validate_counts(args.warmup, args.samples)
    adapter = args.adapter.resolve(strict=True)
    if (adapter.parent.parent != SCRATCH or not adapter.parent.name.startswith("build-") or
            adapter.name != "libhost_echo.so" or not adapter.is_file()):
        raise RuntimeError("adapter must be the output of this harness's build command")
    python = TT_ROOT / "python_env/bin/python"
    if not python.is_file():
        raise RuntimeError(f"missing existing TT Python environment: {python}")
    work = scratch_dir("run-")
    print(f"run directory: {work}", flush=True)
    env = clean_env(work)
    no_core_dumps()
    # This serializes harness runs, not unrelated jobs. Operator must reserve first.
    fd = os.open(SCRATCH / "run.lock", os.O_NOFOLLOW | os.O_CREAT | os.O_RDWR, 0o600)
    with os.fdopen(fd, "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        start = preflight(args.tt_bdf, work, env)
        (work / "preflight.json").write_text(json.dumps(start, indent=2) + "\n")
        env.update(HOST_ECHO_WORKER=str(work), CUDA_VISIBLE_DEVICES=start["cuda_uuid"],
                   CUDA_CACHE_PATH=str(work / "cache/cuda"), TT_VISIBLE_DEVICES=args.tt_bdf,
                   TT_METAL_RUNTIME_ROOT=str(TT_ROOT), TT_METAL_HOME=str(work),
                   TT_METAL_CACHE=str(work / "cache/tt-metal"),
                   TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES="0")
        cmd = [str(python), "-B", str(Path(__file__).resolve()), "_worker", "--tt-bdf", args.tt_bdf,
               "--adapter", str(adapter), "--host-path", args.host_path, "--warmup", str(args.warmup),
               "--samples", str(args.samples)]
        with (work / "worker.log").open("w") as log:
            proc = subprocess.run(cmd, cwd=work, env=env, stdout=log, stderr=subprocess.STDOUT)
        if proc.returncode:
            raise RuntimeError(f"worker exit {proc.returncode}; no result published; see {work / 'worker.log'}")
        finish = preflight(args.tt_bdf, work, env)
        if any(start[key] != finish[key] for key in ("cuda_uuid", "cuda_driver", "tt_node")):
            raise RuntimeError("target mapping changed during run; no result published")
        result = json.loads((work / "candidate.json").read_text())
        result.update(status="validated_and_clean_exit", preflight=start, postflight=finish, adapter=str(adapter))
        temp = work / "result.tmp"
        temp.write_text(json.dumps(result, indent=2) + "\n")
        temp.replace(work / "result.json")
        (work / "candidate.json").unlink()
        for case in result["sizes"]:
            summary = case["quantiles_ns"]["roundtrip"]
            print(f"{case['rows']:3} rows, {case['bytes_per_leg']:7} B/leg: "
                  + ", ".join(f"{k}={v/1000:.3f} us" for k, v in summary.items()))
        print(f"validated, clean exit: {work / 'result.json'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build", help="offline compile/link only; does not load the adapter")
    for command in ("run", "_worker"):
        p = sub.add_parser(command)
        p.add_argument("--tt-bdf", required=True, choices=CARDS)
        p.add_argument("--adapter", required=True, type=Path)
        p.add_argument("--host-path", choices=("shared", "staged"), default="shared")
        p.add_argument("--warmup", type=int, default=20)
        p.add_argument("--samples", type=int, default=1000)
        if command == "run":
            p.add_argument("--confirmed-idle", action="store_true", required=True,
                           help="attest explicit operator authorization, reservations and idle checks")
    args = parser.parse_args()
    try:
        {"build": lambda _: build(), "run": run, "_worker": worker}[args.command](args)
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"host echo refused or failed: {exc}")


if __name__ == "__main__":
    main()
