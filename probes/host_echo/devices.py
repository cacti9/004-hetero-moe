"""Physical backends; loaded and instantiated only by the guarded live worker."""

import ctypes as C
from contextlib import contextmanager, ExitStack
from pathlib import Path
import os

from echo import POISON, logical_id_for_bus

GPU_BDF = "0000:01:00.0"
GPU_NAME = "NVIDIA GeForce RTX 5090"
CARDS = {"0000:19:00.0": "8FB73AF33254E512", "0000:49:00.0": "616688798A8467F5"}


def bind(lib, name, *types, result=C.c_int):
    fn = getattr(lib, name)
    fn.argtypes = types
    fn.restype = result
    return fn


class CUDA:
    def __init__(self, cleanup):
        lib = C.CDLL("libcuda.so.1")
        i, u, p, n, d, c = C.c_int, C.c_uint, C.c_void_p, C.c_size_t, C.c_uint64, C.c_char_p
        self.error = bind(lib, "cuGetErrorName", i, C.POINTER(c))
        signatures = {
            "cuInit": (u,), "cuDeviceGetCount": (C.POINTER(i),), "cuDriverGetVersion": (C.POINTER(i),),
            "cuDeviceGetByPCIBusId": (C.POINTER(i), c), "cuDeviceGetPCIBusId": (p, i, i),
            "cuDeviceGetName": (p, i, i), "cuDeviceGetAttribute": (C.POINTER(i), i, i),
            "cuDevicePrimaryCtxRetain": (C.POINTER(p), i),
            "cuDevicePrimaryCtxRelease_v2": (i,), "cuCtxSetCurrent": (p,),
            "cuMemHostAlloc": (C.POINTER(p), n, u), "cuMemFreeHost": (p,),
            "cuMemAlloc_v2": (C.POINTER(d), n), "cuMemFree_v2": (d,),
            "cuMemcpyHtoD_v2": (d, p, n), "cuMemcpyDtoH_v2": (p, d, n),
            "cuMemcpyHtoDAsync_v2": (d, p, n, p), "cuMemcpyDtoHAsync_v2": (p, d, n, p),
            "cuMemsetD8_v2": (d, C.c_ubyte, n), "cuStreamSynchronize": (p,),
        }
        self.functions = {name: bind(lib, name, *args) for name, args in signatures.items()}
        self.call("cuInit", 0)
        count, device, version = i(), i(), i()
        bdf, name = C.create_string_buffer(32), C.create_string_buffer(128)
        self.call("cuDeviceGetCount", C.byref(count))
        if count.value != 1:
            raise RuntimeError(f"expected singleton CUDA visibility, got {count.value}")
        self.call("cuDeviceGetByPCIBusId", C.byref(device), GPU_BDF.encode())
        self.call("cuDeviceGetPCIBusId", bdf, len(bdf), device)
        self.call("cuDeviceGetName", name, len(name), device)
        if bdf.value.decode().lower() != GPU_BDF or name.value.decode() != GPU_NAME:
            raise RuntimeError(f"CUDA target mismatch: {bdf.value!r} {name.value!r}")
        # cuda.h: PAGEABLE_MEMORY_ACCESS_USES_HOST_PAGE_TABLES = 100.
        # On that path cuMemHostAlloc is not guaranteed to page-lock memory.
        host_page_tables = i()
        self.call("cuDeviceGetAttribute", C.byref(host_page_tables), 100, device)
        if host_page_tables.value:
            raise RuntimeError("CUDA host-page-table access prevents assuming page-locked cuMemHostAlloc")
        self.call("cuDriverGetVersion", C.byref(version))
        self.driver_api_version = version.value
        context = p()
        self.call("cuDevicePrimaryCtxRetain", C.byref(context), device)
        cleanup.callback(self.call, "cuDevicePrimaryCtxRelease_v2", device)
        self.call("cuCtxSetCurrent", context)
        cleanup.callback(self.call, "cuCtxSetCurrent", None)

    def call(self, name, *args):
        status = self.functions[name](*args)
        if status:
            label = C.c_char_p()
            self.error(status, C.byref(label))
            raise RuntimeError(f"{name}: CUDA result {status} ({label.value!r})")

    def alloc(self, cleanup, size):
        address = C.c_uint64()
        self.call("cuMemAlloc_v2", C.byref(address), size)
        cleanup.callback(self.call, "cuMemFree_v2", address)
        return address

    def pin(self, cleanup, size):
        address = C.c_void_p()
        self.call("cuMemHostAlloc", C.byref(address), size, 0)
        cleanup.callback(self.call, "cuMemFreeHost", address)
        return address.value


class Metal:
    def __init__(self, cleanup, adapter, bdf):
        import yaml

        lib = C.CDLL(str(adapter))
        self.error = bind(lib, "he_error", result=C.c_char_p)
        p, n = C.c_void_p, C.c_size_t
        signatures = {"he_describe": (p, n), "he_open": (C.c_int, C.POINTER(p)), "he_alloc": (p, n),
                      "he_write": (p, p, n), "he_read": (p, p, n), "he_free": (p,), "he_close": (p,)}
        self.functions = {name: bind(lib, name, *args) for name, args in signatures.items()}
        path = C.create_string_buffer(4096)
        self.call("he_describe", path, len(path))
        descriptor = Path(os.fsdecode(path.value)).resolve(strict=True)
        if not descriptor.is_relative_to(Path(os.environ["TMPDIR"])):
            raise RuntimeError(f"TT descriptor outside run temp directory: {descriptor}")
        self.logical_id = logical_id_for_bus(yaml.safe_load(descriptor.read_text())["chip_to_bus_id"], bdf)
        self.session = p()
        self.call("he_open", self.logical_id, C.byref(self.session))
        cleanup.callback(self.call, "he_close", self.session)

    def call(self, name, *args):
        if self.functions[name](*args):
            raise RuntimeError(f"{name}: {self.error().decode(errors='replace')}")


class Buffers:
    def __init__(self, cuda, tt, cleanup, size, host_path):
        self.cuda, self.tt, self.size = cuda, tt, size
        self.cuda_src = cuda.alloc(cleanup, size)
        self.cuda_dst = cuda.alloc(cleanup, size)
        self.cuda_out = cuda.pin(cleanup, size)
        self.cuda_in = cuda.pin(cleanup, size)
        self.validation = C.create_string_buffer(size)
        self.tt_staging = ()
        if host_path == "staged":
            self.tt_staging = (C.create_string_buffer(size), C.create_string_buffer(size))
            self.tt_src, self.tt_dst = map(C.addressof, self.tt_staging)
        tt.call("he_alloc", tt.session, size)
        cleanup.callback(tt.call, "he_free", tt.session)
        # On transfer errors still attempt to drain CUDA before freeing pinned memory.
        cleanup.callback(cuda.call, "cuStreamSynchronize", None)

    def prepare(self, data):
        self.cuda.call("cuMemcpyHtoD_v2", self.cuda_src, data, self.size)
        self.cuda.call("cuMemsetD8_v2", self.cuda_dst, POISON, self.size)
        self.cuda.call("cuStreamSynchronize", None)
        for ptr in (self.cuda_out, self.cuda_in, *map(C.addressof, self.tt_staging)):
            C.memset(ptr, POISON, self.size)

    def cuda_d2h(self):
        self.cuda.call("cuMemcpyDtoHAsync_v2", self.cuda_out, self.cuda_src, self.size, None)
        self.cuda.call("cuStreamSynchronize", None)

    def cuda_h2d(self):
        self.cuda.call("cuMemcpyHtoDAsync_v2", self.cuda_dst, self.cuda_in, self.size, None)
        self.cuda.call("cuStreamSynchronize", None)

    def tt_write(self, src):
        self.tt.call("he_write", self.tt.session, src, self.size)

    def tt_read(self, dst):
        self.tt.call("he_read", self.tt.session, dst, self.size)

    def readback(self):
        self.cuda.call("cuMemcpyDtoH_v2", self.validation, self.cuda_dst, self.size)
        self.cuda.call("cuStreamSynchronize", None)
        return self.validation.raw


@contextmanager
def buffers_for_size(cuda, tt, size, host_path):
    with ExitStack() as cleanup:
        yield Buffers(cuda, tt, cleanup, size, host_path)
