#!/usr/bin/env python3
"""Device-free API inspection and mock lifetime tests; use offline.sh."""

import ctypes
import inspect
from pathlib import Path
import sys
import weakref

import probe


def require(condition):
    if not condition:
        raise AssertionError("offline check failed")


class Child:
    def __init__(self, logical):
        self.logical = logical

    def get_device_ids(self):
        return [self.logical]


class Tile:
    def __init__(self, host):
        self.host = host.clone()


class FakeTTNN:
    TILE_LAYOUT = bfloat16 = DRAM_MEMORY_CONFIG = None

    class device:
        @staticmethod
        def is_blackhole(mesh):
            return True

    def __init__(self, failure):
        self.failure = failure
        self.events = []
        self.live_tiles = set()
        self.children = []

    def CreateDevices(self, ids):
        self.events.append(("create", tuple(ids)))
        if self.failure == "create":
            raise RuntimeError("injected create failure")
        meshes = {logical: Child(logical) for logical in ids}
        self.children = [weakref.ref(child) for child in meshes.values()]
        self.map_id = id(meshes)
        return meshes

    def from_torch(self, host, *, device, **kwargs):
        require(all(child() is not None for child in self.children))
        logical = device.logical
        self.events.append(("upload", logical))
        if logical == 2 and self.failure == "upload":
            raise RuntimeError("injected upload failure")
        tile = Tile(host)
        self.live_tiles.add(id(tile))
        return tile

    def to_torch(self, tile):
        require(all(child() is not None for child in self.children) and len(self.live_tiles) == 2)
        self.events.append(("read",))
        return tile.host + 1 if self.failure == "read" else tile.host

    def synchronize_device(self, device):
        self.events.append(("sync", device.logical))

    def deallocate(self, tile):
        self.events.append(("release",))
        self.live_tiles.remove(id(tile))

    def CloseDevices(self, meshes):
        require(id(meshes) == self.map_id and not self.live_tiles)
        require(all(child() is not None for child in self.children))
        self.events.append(("close",))
        if self.failure == "close":
            raise RuntimeError("injected close failure")


def mock_lifetimes(torch):
    mapping = dict(zip(probe.CARDS, (7, 2)))  # Not /dev minors; deliberately not ID-sorted.
    for failure in (None, "create", "read", "upload", "close"):
        fake = FakeTTNN(failure)
        try:
            probe.grouped(fake, torch, mapping)
        except RuntimeError as err:
            require(failure is not None and ("injected " + failure in str(err) or
                    (failure == "read" and "readback mismatch" in str(err))))
        else:
            require(failure is None)
        prefix = [("create", (7, 2))]
        if failure != "create":
            prefix += [("upload", 7), ("sync", 7), ("upload", 2)]
            if failure != "upload":
                prefix += [("sync", 2), ("read",)]
                if failure != "read":
                    prefix += [("read",)]
            prefix += [("sync", 2), ("sync", 7)]
            prefix += [("release",)] * (1 if failure == "upload" else 2)
            prefix += [("sync", 2), ("sync", 7), ("close",)]
        require(fake.events == prefix and all(child() is None for child in fake.children))
        print(f"mock failure={failure!r}: {fake.events}; no child refs retained")


def main():
    require(not Path("/dev/tenstorrent").exists() and not Path("/dev/nvidia0").exists()
            and not Path("/dev/dri").exists() and not Path("/sys/bus/pci").exists())
    # Both std::tmpfile and Python paths must work in a read-only-root sandbox.
    libc = ctypes.CDLL(None, use_errno=True)
    libc.tmpfile.restype = ctypes.c_void_p
    libc.fclose.argtypes = (ctypes.c_void_p,)
    tmp = libc.tmpfile()
    require(tmp and libc.fclose(tmp) == 0)
    print("glibc tmpfile succeeded with lab-backed /tmp in device-free sandbox", flush=True)
    probe.disable_core_dumps()

    import torch
    import ttnn

    require(torch.version.cuda is None and torch.version.hip is None)
    print("CPU-only Torch", torch.__version__, "binding", ttnn._ttnn.__file__)
    print(inspect.signature(ttnn.CreateDevices))
    print(ttnn._ttnn.device.CreateDevices.__doc__.splitlines()[0])
    print(ttnn.CloseDevices.__doc__.splitlines()[0])
    require(inspect.signature(ttnn.CreateDevices).bind([0, 1]))
    require(all(callable(api) for api in (ttnn.CloseDevices, ttnn.get_device_ids, ttnn.cluster.serialize_cluster_descriptor,
                ttnn.from_torch, ttnn.to_torch, ttnn.synchronize_device, ttnn.deallocate, ttnn.device.is_blackhole)))
    dual, solo = [probe.load_descriptor(Path(path)) for path in sys.argv[1:]]
    require(probe.logical_by_bdf(dual, [0, 1]) == {"0000:19:00.0": 0, "0000:49:00.0": 1})
    require(probe.logical_by_bdf({**dual, "chip_pci_bdfs": {1: "0000:19:00.0", 0: "0000:49:00.0"}}, [0, 1])
            == {"0000:19:00.0": 1, "0000:49:00.0": 0})
    for desc, ids in ((solo, [0]), (dual, [0, 0]), (dual, [0, 1, 3]),
                      ({**dual, "chip_pci_bdfs": {0: "0001:19:00.0", 1: "0000:49:00.0"}}, [0, 1]),
                      ({**dual, "arch": {0: "blackhole", 1: "blackhole", 2: "blackhole"}}, [0, 1]),
                      ({**dual, "chips_with_mmio": [{0: 0}, {0: 1}]}, [0, 1])):
        try:
            probe.logical_by_bdf(desc, ids)
        except RuntimeError:
            pass
        else:
            raise AssertionError("accepted wrong topology")
    print("saved descriptors and wrong-topology cases passed (no discovery API called)")
    mock_lifetimes(torch)
    print("offline API and lifecycle checks passed")


if __name__ == "__main__":
    main()
