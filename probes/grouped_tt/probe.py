#!/usr/bin/env python3
"""T013: one grouped CreateDevices/CloseDevices pair, no runtime imports at module load."""

import ctypes
from contextlib import ExitStack
from datetime import datetime
import hashlib
import os
from pathlib import Path
import re
import resource
import sys

CARDS = {
    "0000:19:00.0": (43, "24db1d5399ed7995b65fe178135a2ca5fdc0165c74c698f516a451a37024cc8c"),
    "0000:49:00.0": (69, "feae1c323d02c148c58ef5e856996ca5f2c3539aa4a5f19a9ec5f31948664952"),
}
RUN = Path(__file__).resolve().parents[2] / ".scratch/T013/physical"


def log(message):
    print(f"{datetime.now().astimezone().isoformat(timespec='seconds')} {message}", flush=True)


def disable_core_dumps():
    # RLIMIT_CORE alone does not protect against piped core handlers.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    libc = ctypes.CDLL(None, use_errno=True)
    prctl = libc.prctl
    prctl.argtypes = (ctypes.c_int,) + (ctypes.c_ulong,) * 4
    if prctl(4, 0, 0, 0, 0) != 0:  # PR_SET_DUMPABLE
        raise OSError(ctypes.get_errno(), "PR_SET_DUMPABLE failed")
    if resource.getrlimit(resource.RLIMIT_CORE) != (0, 0) or prctl(3, 0, 0, 0, 0) != 0:
        raise RuntimeError("Could not verify core dump suppression")
    log("RLIMIT_CORE=0/0 PR_GET_DUMPABLE=0")


def load_descriptor(path):
    import yaml

    class DescriptorLoader(yaml.SafeLoader):
        def resolve(self, kind, value, implicit):
            # Unquoted numeric BDFs are sexagesimal floats to PyYAML's YAML 1.1 resolver.
            if kind is yaml.ScalarNode and implicit[0] and re.fullmatch(
                    r"[0-9A-Fa-f]{4}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}\.[0-7]", value):
                return self.DEFAULT_SCALAR_TAG
            return super().resolve(kind, value, implicit)

    return yaml.load(path.read_text(), Loader=DescriptorLoader)


def logical_by_bdf(desc, available_ids):
    """Use full BDFs and logical MMIO chips; MMIO values are not TTNN IDs."""
    bdfs = desc["chip_pci_bdfs"]
    arch = desc["arch"]
    mmio = desc["chips_with_mmio"]
    ids = set(bdfs)
    mmio_ids = [next(iter(entry)) for entry in mmio if isinstance(entry, dict) and len(entry) == 1]
    if (desc["io_device_type"] != "PCIe" or any(type(i) is not int or i < 0 for i in ids)
            or len(ids) != len(CARDS) or set(bdfs.values()) != set(CARDS)
            or arch != dict.fromkeys(ids, "blackhole")
            or len(mmio) != len(mmio_ids) or len(mmio_ids) != len(ids) or set(mmio_ids) != ids
            or len(available_ids) != len(ids) or set(available_ids) != ids):
        raise RuntimeError(f"Unexpected PCIe topology: {bdfs=}, {arch=}, {mmio=}, {available_ids=}")
    return {bdf: logical for logical, bdf in bdfs.items()}


def payload_bytes(tensor, torch):
    return tensor.contiguous().view(torch.int16).numpy().tobytes()


def make_payload(torch, bdf):
    seed, digest = CARDS[bdf]
    tile = (((torch.arange(1024, dtype=torch.int32, device="cpu") * 29 + seed) % 251) - 125)
    tile = tile.to(torch.bfloat16).reshape(1, 1, 32, 32)
    expected = payload_bytes(tile, torch)
    if len(expected) != 2048 or hashlib.sha256(expected).hexdigest() != digest:
        raise RuntimeError(f"{bdf} host reference differs from T006")
    return tile, expected


def transfer(ttnn, torch, meshes, mapping):
    tensors = {}
    expected = {}

    def sync(stage, bdf, logical):
        log(f"{bdf} {stage} synchronize begin")
        ttnn.synchronize_device(meshes[logical])
        log(f"{bdf} {stage} synchronize returned")

    def release(bdf):
        log(f"{bdf} deallocate begin")
        ttnn.deallocate(tensors.pop(bdf))
        log(f"{bdf} deallocate returned; tensor reference released")

    # Each layer completes all of its callbacks even on a workload/cleanup exception.
    # The outer mesh scope stays alive for both drains and the tensor release layer.
    with ExitStack() as after, ExitStack() as release_stack, ExitStack() as before:
        for bdf in CARDS:
            logical = mapping[bdf]
            before.callback(sync, "pre-release", bdf, logical)
            after.callback(sync, "post-release", bdf, logical)
        for bdf in CARDS:
            tile, expected[bdf] = make_payload(torch, bdf)
            log(f"{bdf} upload begin")
            tensors[bdf] = ttnn.from_torch(tile, dtype=ttnn.bfloat16, layout=ttnn.TILE_LAYOUT,
                                           device=meshes[mapping[bdf]], memory_config=ttnn.DRAM_MEMORY_CONFIG)
            release_stack.callback(release, bdf)
            sync("upload", bdf, mapping[bdf])
        log("both BF16 device tensors live; starting readbacks")
        for bdf in reversed(CARDS):
            log(f"{bdf} readback begin")
            result = ttnn.to_torch(tensors[bdf])
            if tuple(result.shape) != (1, 1, 32, 32) or result.dtype != torch.bfloat16:
                raise RuntimeError(f"{bdf} readback shape/dtype mismatch: {result.shape}, {result.dtype}")
            actual = payload_bytes(result, torch)
            digest = hashlib.sha256(actual).hexdigest()
            if actual != expected[bdf]:
                raise RuntimeError(f"{bdf} readback mismatch: got {digest}, expected {CARDS[bdf][1]}")
            log(f"{bdf} readback PASS {len(actual)} bytes sha256={digest}")
    log("tensors released and both queues drained; leaving transfer scope")


def grouped(ttnn, torch, mapping):
    ids = [mapping[bdf] for bdf in CARDS]
    log(f"CreateDevices begin logical IDs={ids}")
    meshes = ttnn.CreateDevices(ids)
    try:
        log(f"CreateDevices returned keys={list(meshes)}")
        if set(meshes) != set(ids):
            raise RuntimeError("CreateDevices returned unexpected logical IDs")
        for logical in ids:
            if list(meshes[logical].get_device_ids()) != [logical] or not ttnn.device.is_blackhole(meshes[logical]):
                raise RuntimeError(f"Unexpected device in grouped child {logical}")
        transfer(ttnn, torch, meshes, mapping)
    finally:
        try:
            log("CloseDevices begin (one call with original map)")
            ttnn.CloseDevices(meshes)
            log("CloseDevices returned")
        finally:
            log("mesh wrapper release begin")
            meshes.clear()  # Also clears the map if a Python exception retains a traceback.
            del meshes
            log("mesh map and app-held wrapper references released")
    log("worker complete; awaiting process exit")


def main():
    if (sys.argv[1:] != ["--from-guarded-launcher"] or os.environ.get("T013_PREFLIGHT_PASSED") != "1"
            or Path.cwd() != RUN or RUN.resolve() != RUN
            or os.environ.get("CUDA_VISIBLE_DEVICES") != ""
            or os.environ.get("TT_VISIBLE_DEVICES") != ",".join(CARDS)
            or any(v in os.environ for v in ("TT_METAL_SIMULATOR", "TT_METAL_MOCK_CLUSTER_DESC_PATH", "TT_METAL_EMULE_MODE"))):
        print("Refusing direct worker invocation; use the separately authorized guarded launcher", file=sys.stderr)
        return 2
    disable_core_dumps()
    import torch
    if torch.version.cuda is not None or torch.version.hip is not None:
        raise RuntimeError("Expected CPU-only Torch")
    import ttnn

    log(f"torch={torch.__version__} ttnn={ttnn.__file__} TT_VISIBLE_DEVICES={os.environ['TT_VISIBLE_DEVICES']}")
    log("physical discovery begin (before CreateDevices)")
    descriptor = Path(ttnn.cluster.serialize_cluster_descriptor())
    mapping = logical_by_bdf(load_descriptor(descriptor), ttnn.get_device_ids())
    log(f"descriptor {descriptor} maps full BDFs to logical IDs: {mapping}")
    grouped(ttnn, torch, mapping)
    return 0


if __name__ == "__main__":
    sys.exit(main())
