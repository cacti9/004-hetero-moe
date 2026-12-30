#!/usr/bin/env python3
"""C007: tiny host/device round trips; run from the lab with python3 -B."""

import argparse
from contextlib import ExitStack
import ctypes as C
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile

LAB = Path(__file__).resolve().parents[1]
TT_ROOT = LAB.parents[1] / "FROM-GITHUB/tenstorrent/tt-metal"
GPU = "0000:01:00.0"
CARDS = {0: ("0000:19:00.0", "8FB73AF33254E512"), 1: ("0000:49:00.0", "616688798A8467F5")}
SEQUENCE = ("cuda", "tt0", "tt1", "all")
PHASES = (*SEQUENCE, "dual-tt")
TT_PHASES = {"tt0": (0,), "tt1": (1,), "all": (0, 1), "dual-tt": (0, 1)}


def log(message):
    print(f"{datetime.now().astimezone().isoformat(timespec='seconds')} {message}", flush=True)


def cmd(*args):
    return subprocess.run(args, text=True, capture_output=True, check=True).stdout.strip()


def preflight(phase):
    if phase in ("cuda", "all", "check"):
        gpu_info = cmd("nvidia-smi", "-i", GPU, "--query-gpu=uuid,name,pci.bus_id,memory.free,utilization.gpu",
                       "--format=csv,noheader,nounits")
        compute = cmd("nvidia-smi", "-i", GPU, "--query-compute-apps=pid", "--format=csv,noheader")
        log(f"preflight CUDA [uuid,name,BDF,free MiB,util %]: {gpu_info}; compute PIDs: {compute or 'none'}")
        uuid, name, bdf, free, util = (x.strip() for x in gpu_info.split(","))
        if (compute or name != "NVIDIA GeForce RTX 5090" or not bdf.lower().endswith(":01:00.0")
                or int(free) < 1024 or int(util) > 20):
            raise RuntimeError("CUDA target busy, low on free memory, or unexpected identity")
    else:
        uuid = ""
    if phase in TT_PHASES or phase in ("check", "check-tt"):
        nodes = sorted(Path("/dev/tenstorrent").glob("[0-9]*"))
        if [node.name for node in nodes] != [str(i) for i in CARDS]:
            raise RuntimeError(f"Unexpected TT device nodes: {nodes}")
        for node, (idx, (bdf, asic)) in zip(nodes, CARDS.items()):
            cls = Path(f"/sys/class/tenstorrent/tenstorrent!{idx}")
            actual_bdf = (cls / "device").resolve(strict=True).name
            serial_link = Path(f"/dev/tenstorrent/by-id/blackhole-{asic}")
            if not node.is_char_device() or actual_bdf != bdf or serial_link.resolve(strict=True) != node:
                raise RuntimeError(f"TT node {node} no longer matches {bdf}/{asic}")
            log(f"preflight TT {node} BDF={bdf} ASIC={asic} AI_MHz={(cls / 'tt_aiclk').read_text().strip()}")
        locks = sorted(Path("/dev/shm").glob("TT_UMD_LOCK.*"))
        seats = Path("/dev/shm/tt-drisc-seats")
        if seats.exists():
            locks += sorted(p for p in seats.iterdir() if p.is_file())
        result = subprocess.run(["fuser", "-v", *nodes, *locks], text=True, capture_output=True)
        if result.returncode != 1 or result.stdout.strip() or result.stderr.strip():
            raise RuntimeError(f"TT holders visible or fuser failed: rc={result.returncode}\n"
                               f"{result.stdout}{result.stderr}")
        log(f"preflight TT fuser: no visible holders on both nodes and {len(locks)} shared lock files (rc=1)")
    return uuid


def host(stage):
    wanted = {"VmRSS", "VmHWM", "VmLck", "VmPin", "VmSize", "Threads"}
    fields = {}
    for path, keys in (("/proc/self/status", wanted), ("/proc/self/smaps_rollup", {"Pss"}),
                       ("/proc/meminfo", {"MemAvailable"})):
        try:
            for line in Path(path).read_text().splitlines():
                key, _, value = line.partition(":")
                if key in keys:
                    fields[key] = value.strip()
        except OSError as exc:
            log(f"host metric unavailable: {path}: {exc}")
    log(f"host {stage} pid={os.getpid()} {fields} peak_rss={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} KiB")


class Cuda:
    def __init__(self, stack):
        self.lib = C.CDLL("libcuda.so.1")
        self.call("cuInit", C.c_uint(0))
        self.device = C.c_int()
        self.call("cuDeviceGetByPCIBusId", C.byref(self.device), C.c_char_p(GPU.encode()))
        bdf = C.create_string_buffer(32)
        self.call("cuDeviceGetPCIBusId", bdf, C.c_int(len(bdf)), self.device)
        if bdf.value.decode().lower() != GPU:
            raise RuntimeError(f"CUDA returned wrong BDF: {bdf.value!r}")
        context = C.c_void_p()
        self.call("cuDevicePrimaryCtxRetain", C.byref(context), self.device)
        stack.callback(self.call, "cuDevicePrimaryCtxRelease_v2", self.device)
        self.call("cuCtxSetCurrent", context)
        stack.callback(self.call, "cuCtxSetCurrent", C.c_void_p())
        log(f"CUDA context live on {GPU}")

    def call(self, name, *args):
        rc = getattr(self.lib, name)(*args)
        if rc:
            details = C.c_char_p()
            self.lib.cuGetErrorName(C.c_int(rc), C.byref(details))
            raise RuntimeError(f"{name}: CUDA result {rc} ({details.value!r})")

    def memory(self):
        free, total = C.c_size_t(), C.c_size_t()
        self.call("cuMemGetInfo_v2", C.byref(free), C.byref(total))
        log(f"CUDA {GPU} post-init free={free.value} B total_reported={total.value} B")

    def upload(self, buffers, seed):
        expected = bytes(((i * 37 + (i >> 8) * 11 + seed) & 255) for i in range(4096))
        ptr = C.c_uint64()
        self.call("cuMemAlloc_v2", C.byref(ptr), C.c_size_t(len(expected)))
        buffers.callback(self.call, "cuMemFree_v2", ptr)
        self.call("cuMemcpyHtoD_v2", ptr, C.c_char_p(expected), C.c_size_t(len(expected)))
        return ptr, expected

    def verify(self, payload):
        ptr, expected = payload
        dest = C.create_string_buffer(len(expected))
        self.call("cuMemcpyDtoH_v2", dest, ptr, C.c_size_t(len(expected)))
        verify(f"CUDA {GPU}", dest.raw, expected)


class Tenstorrent:
    def __init__(self, stack, idx, logical_id, torch, ttnn):
        self.ttnn, self.torch = ttnn, torch
        self.bdf, asic = CARDS[idx]
        self.device = ttnn.open_device(device_id=logical_id)
        stack.callback(self.close)
        if not ttnn.device.is_blackhole(self.device):
            raise RuntimeError("Unexpected TT architecture")
        log(f"TT context live: physical node={idx} logical_id={logical_id} BDF={self.bdf} ASIC={asic}")

    def close(self):
        # Drop the returned MeshDevice wrapper immediately after its explicit
        # close, rather than leaving it in the worker frame until both close.
        device, self.device = self.device, None
        log(f"TT {self.bdf} closing mesh")
        try:
            self.ttnn.close_device(device)
        finally:
            del device
        log(f"TT {self.bdf} explicit close returned; wrapper reference released")

    def memory(self):
        try:
            view = self.ttnn.get_memory_view(self.device, self.ttnn.BufferType.DRAM)
            stats = (view.num_banks, view.total_bytes_per_bank, view.total_bytes_free_per_bank,
                     view.total_bytes_allocated_per_bank)
        except (AttributeError, NotImplementedError, TypeError) as exc:
            log(f"TT {self.bdf} allocator stats unavailable: {exc}")
            return
        banks, total, free, allocated = stats
        log(f"TT {self.bdf} post-init banks={banks} allocatable={banks * total} B free={banks * free} B "
            f"allocated={banks * allocated} B (per bank: {total}/{free}/{allocated} B)")

    def synchronize(self):
        # Drain the mesh-owned queues without taking a Python queue handle.
        self.ttnn.synchronize_device(self.device)

    def release_tensor(self, slot):
        # Pop before invoking TTNN, so no payload container keeps a live tensor.
        try:
            self.synchronize()
        finally:
            self.ttnn.deallocate(slot.pop())

    def upload(self, buffers, seed):
        t = self.torch
        expected = (((t.arange(1024, dtype=t.int32) * 29 + seed) % 251) - 125).to(t.bfloat16).reshape(1, 1, 32, 32)
        slot = [self.ttnn.from_torch(expected, dtype=self.ttnn.bfloat16, layout=self.ttnn.TILE_LAYOUT,
                                     device=self.device, memory_config=self.ttnn.DRAM_MEMORY_CONFIG)]
        buffers.callback(self.release_tensor, slot)
        self.synchronize()
        return slot, expected

    def verify(self, payload):
        slot, expected = payload
        result = self.ttnn.to_torch(slot[0]).contiguous()
        if result.shape != expected.shape or result.dtype != expected.dtype:
            raise RuntimeError(f"TT {self.bdf} shape or dtype mismatch: {result.shape}, {result.dtype}")
        verify(f"TT {self.bdf}", result.view(self.torch.int16).numpy().tobytes(),
               expected.view(self.torch.int16).numpy().tobytes())


def verify(label, actual, expected):
    if actual != expected:
        raise RuntimeError(f"{label}: round trip mismatch (expected {hashlib.sha256(expected).hexdigest()}, "
                           f"got {hashlib.sha256(actual).hexdigest()})")
    log(f"{label} PASS {len(actual)} bytes sha256={hashlib.sha256(actual).hexdigest()}")


def tt_device_map(ttnn, indices):
    import yaml

    # GetPCIeDeviceID is the associated *logical* MMIO chip, not the /dev minor.
    # The runtime renumbers filtered chips. On this host each card has a distinct PCI bus.
    path = Path(ttnn.cluster.serialize_cluster_descriptor())
    ids = {logical: int(str(bus), 0) for logical, bus in yaml.safe_load(path.read_text())["chip_to_bus_id"].items()}
    expected = {int(CARDS[idx][0].split(":")[1], 16): idx for idx in indices}
    if len(ids) != len(expected) or set(ids.values()) != set(expected) or set(ids) != set(ttnn.get_device_ids()):
        raise RuntimeError(f"TT descriptor {path} doesn't match requested PCI buses: {ids}")
    log(f"TT logical IDs bound by PCI bus from {path}: {ids}")
    return {expected[bus]: logical for logical, bus in ids.items()}


def transfer(phase, devices):
    # Exit the payload scope and run all buffer callbacks before closing any
    # mesh. Drain again after deallocation while both meshes are still valid.
    with ExitStack() as drains:
        for device, _ in devices:
            if isinstance(device, Tenstorrent):
                drains.callback(device.synchronize)
        with ExitStack() as buffers:
            payloads = [(device, device.upload(buffers, seed)) for device, seed in devices]
            host("with all smoke buffers live")
            for device, payload in reversed(payloads):
                device.verify(payload)
    log(f"{phase}: smoke buffers released and TT queues drained before context close")


def disable_core_dumps():
    # A piped kernel core collector may ignore RLIMIT_CORE; mark this worker
    # non-dumpable as well, so a future runtime crash leaves no external dump.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    libc = C.CDLL(None, use_errno=True)
    if libc.prctl(C.c_int(4), C.c_ulong(0), C.c_ulong(0), C.c_ulong(0), C.c_ulong(0)) != 0:  # PR_SET_DUMPABLE
        raise OSError(C.get_errno(), "PR_SET_DUMPABLE failed")
    if resource.getrlimit(resource.RLIMIT_CORE) != (0, 0) or libc.prctl(
            C.c_int(3), C.c_ulong(0), C.c_ulong(0), C.c_ulong(0), C.c_ulong(0)) != 0:  # PR_GET_DUMPABLE
        raise RuntimeError("Worker core dump suppression could not be verified")


def worker(phase):
    disable_core_dumps()
    log("worker core dump suppression verified: RLIMIT_CORE=0/0, PR_GET_DUMPABLE=0")
    host("baseline")
    if phase in TT_PHASES:
        import torch
        if phase == "dual-tt" and (os.environ.get("CUDA_VISIBLE_DEVICES") != "" or torch.version.cuda is not None):
            raise RuntimeError("dual-tt requires CUDA hidden and a CPU-only Torch build")
        import ttnn
        log(f"torch={torch.__version__}; ttnn={ttnn.__file__}")
        host("after TT imports")
    with ExitStack() as contexts:
        devices = []
        if phase in ("cuda", "all"):
            devices.append((Cuda(contexts), 31))
            host("after CUDA init")
        if phase in TT_PHASES:
            indices = TT_PHASES[phase]
            mapping = tt_device_map(ttnn, indices)
            for idx in indices:
                devices.append((Tenstorrent(contexts, idx, mapping[idx], torch, ttnn), 43 + 26 * idx))
                host(f"after TT{idx} init")
        log(f"{phase}: all {len(devices)} requested contexts live; no smoke allocations yet")
        for device, _ in devices:
            device.memory()
        transfer(phase, devices)
    host("after context close")
    log(f"{phase}: data verified and explicit closes returned; awaiting worker exit")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=(*PHASES, "check", "check-tt", "sequence"), default="sequence",
                        help="dual-tt opens both TT cards only; check-tt is a read-only TT preflight")
    parser.add_argument("--tt-root", type=Path, default=TT_ROOT)
    parser.add_argument("--confirmed-idle", action="store_true",
                        help="confirm separately there are no competing users/jobs; fuser is not privileged")
    args = parser.parse_args()
    if args.phase in ("check", "check-tt"):
        preflight(args.phase)
        return
    if not args.confirmed_idle:
        check_phase = "check-tt" if args.phase in ("tt0", "tt1", "dual-tt") else "check"
        parser.error(f"run --phase {check_phase}, verify other users/jobs separately, then supply --confirmed-idle")
    root = args.tt_root.resolve()
    scratch = LAB / ".scratch"
    if scratch.resolve() != scratch:
        raise RuntimeError("Refusing symlinked scratch directory")
    scratch.mkdir(exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="coexistence-", dir=scratch))
    log(f"run scratch: {run}")
    for phase in SEQUENCE if args.phase == "sequence" else (args.phase,):
        cuda_uuid = preflight(phase)
        wd = run / phase
        for name in ("home", "tmp", "cache", "config", "data", "state"):
            (wd / name).mkdir(parents=True, exist_ok=True)
        # Clean child environment: no inherited application, diagnostic, or device overrides.
        env = {key: os.environ[key] for key in ("PATH", "USER", "LOGNAME", "LANG", "LC_ALL", "TZ") if key in os.environ}
        env.update(HOME=str(wd / "home"), TMPDIR=str(wd / "tmp"), XDG_CACHE_HOME=str(wd / "cache"),
                   XDG_CONFIG_HOME=str(wd / "config"), XDG_DATA_HOME=str(wd / "data"), XDG_STATE_HOME=str(wd / "state"),
                   CUDA_CACHE_PATH=str(wd / "cache/cuda"), CUDA_VISIBLE_DEVICES=cuda_uuid,
                   PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1", PYTHONUNBUFFERED="1",
                   OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", HF_HUB_OFFLINE="1")
        python = sys.executable
        if phase in TT_PHASES:
            python = str(root / "python_env/bin/python")
            env.update(TT_METAL_RUNTIME_ROOT=str(root), TT_METAL_HOME=str(wd),
                       TT_METAL_CACHE=str(wd / "cache/tt-metal"), TTNN_CONFIG_PATH=str(wd / "config/ttnn.json"),
                       TTNN_CONFIG_OVERRIDES=json.dumps({"tmp_dir": str(wd / "tmp/ttnn")}),
                       TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES="0",
                       TT_VISIBLE_DEVICES=",".join(CARDS[i][0] for i in TT_PHASES[phase]))
        env["COEXISTENCE_SMOKE_WORKER"] = phase
        log(f"launch {phase}: {python} -B {Path(__file__).resolve()} cwd={wd} "
            f"CUDA_VISIBLE_DEVICES={cuda_uuid or '(empty)'} TT_VISIBLE_DEVICES={env.get('TT_VISIBLE_DEVICES', '(unset)')}")
        with (wd / "run.log").open("w") as evidence:
            process = subprocess.Popen([python, "-B", str(Path(__file__).resolve())], env=env, cwd=wd,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in process.stdout:
                evidence.write(line)
                evidence.flush()
                print(line, end="", flush=True)
            if process.wait():
                raise RuntimeError(f"{phase} failed (exit {process.returncode}); no further phases; see {evidence.name}")
        log(f"{phase}: stage PASS (worker exited cleanly)")
    preflight("check" if args.phase == "sequence" else args.phase)


if __name__ == "__main__":
    phase = os.environ.get("COEXISTENCE_SMOKE_WORKER")
    if phase in PHASES:
        worker(phase)
    else:
        main()
