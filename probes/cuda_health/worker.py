"""Fixed CUDA-only worker; the supervisor supplies the private /dev boundary."""
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import uuid

BDF = '0000:01:00.0'
ROOT = '0000:00:01.1'
UUID = 'GPU-6921f86b-a356-b03d-cd71-fc39c4a56bca'
NAME = 'NVIDIA GeForce RTX 5090'
SIZES = (4096, 128 * 10240)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def node(path):
    s = os.lstat(path)
    require(stat.S_ISCHR(s.st_mode), f'not a direct character device: {path}')
    return [s.st_dev, s.st_ino, os.major(s.st_rdev), os.minor(s.st_rdev)]


def boundary(devices):
    require(os.environ.get('CUDA_VISIBLE_DEVICES') == UUID, 'wrong CUDA visibility')
    require(len(devices) == 3 and set(devices) - {'nvidiactl', 'nvidia-uvm'} and
            {'nvidiactl', 'nvidia-uvm'} <= devices.keys() and
            sum(bool(re.fullmatch(r'nvidia[0-9]+', k)) for k in devices) == 1,
            'invalid node allowlist')
    for parent, folders, files in os.walk('/dev', followlinks=False):
        require(folders == [] or all(d in ('pts', 'shm') for d in folders) and parent == '/dev',
                'unexpected directory under private /dev')
        for name in files:
            p = Path(parent) / name
            if parent == '/dev' and name in devices:
                require(node(p) == devices[name], f'bound device changed: {name}')
            elif parent == '/dev' and name in {'null', 'zero', 'full', 'random', 'urandom', 'tty'}:
                require(stat.S_ISCHR(p.lstat().st_mode), f'invalid private standard node: {name}')
            elif p.is_symlink() and parent == '/dev' and name in {'fd', 'stdin', 'stdout', 'stderr', 'core', 'ptmx'}:
                continue
            elif parent == '/dev/pts' and name == 'ptmx' and p.is_char_device():
                continue
            else:
                raise ValueError(f'unexpected private /dev entry: {p}')
    require(all(node(Path('/dev') / k) == v for k, v in devices.items()), 'missing allowed device')
    require(os.statvfs('/dev').f_flag & os.ST_RDONLY, '/dev is not read-only')


def pattern(size):
    return hashlib.shake_256(f'T035/cuda-health/v1/{size}'.encode('ascii')).digest(size)


class Driver:
    def __init__(self):
        self.lib = C.CDLL('/usr/lib/libcuda.so.1')

    def call(self, symbol, signature, *args):
        fn = getattr(self.lib, symbol)
        fn.argtypes, fn.restype = signature, C.c_int
        status = fn(*args)
        require(status == 0, f'{symbol} failed: CUDA status {status}')


def transfer(driver):
    call = driver.call
    i, u, ptr, size_t, devptr = C.c_int, C.c_uint, C.c_void_p, C.c_size_t, C.c_uint64
    P = C.POINTER
    call('cuInit', [u], 0)
    count, device, host_pt = i(), i(), i()
    call('cuDeviceGetCount', [P(i)], C.byref(count))
    require(count.value == 1, 'CUDA must see exactly one device')
    call('cuDeviceGet', [P(i), i], C.byref(device), 0)
    name, bdf, raw_uuid = C.create_string_buffer(128), C.create_string_buffer(32), (C.c_ubyte * 16)()
    call('cuDeviceGetName', [ptr, i, i], name, len(name), device)
    call('cuDeviceGetPCIBusId', [ptr, i, i], bdf, len(bdf), device)
    call('cuDeviceGetUuid_v2', [ptr, i], raw_uuid, device)
    require(name.value.decode('ascii') == NAME and bdf.value.decode('ascii').lower() == BDF and
            'GPU-' + str(uuid.UUID(bytes=bytes(raw_uuid))) == UUID, 'CUDA device identity mismatch')
    # CUDA ABI: CU_DEVICE_ATTRIBUTE_PAGEABLE_MEMORY_ACCESS_USES_HOST_PAGE_TABLES = 100.
    call('cuDeviceGetAttribute', [P(i), i, i], C.byref(host_pt), 100, device)
    require(host_pt.value == 0, 'driver does not guarantee host allocations are pinned')
    ctx, stream, src, dst, gpu = ptr(), ptr(), ptr(), ptr(), devptr()
    work_error = None
    close_errors = []
    rows = []
    sync = lambda: call('cuStreamSynchronize', [ptr], stream)
    try:
        call('cuCtxCreate_v2', [P(ptr), u, i], C.byref(ctx), 0, device)
        require(ctx.value, 'null CUDA context')
        call('cuStreamCreate', [P(ptr), u], C.byref(stream), 1)
        require(stream.value, 'null CUDA stream')
        for host in (src, dst):
            call('cuMemHostAlloc', [P(ptr), size_t, u], C.byref(host), max(SIZES), 0)
            require(host.value, 'null pinned allocation')
        require(abs(src.value - dst.value) >= max(SIZES), 'host allocations overlap')
        call('cuMemAlloc_v2', [P(devptr), size_t], C.byref(gpu), max(SIZES))
        require(gpu.value, 'null CUDA allocation')
        for n in SIZES:
            expected = pattern(n)
            C.memmove(src, expected, n)
            # Every destination byte starts different, so skipped/short D2H fails.
            C.memmove(dst, expected.translate(bytes(255 - x for x in range(256))), n)
            call('cuMemcpyHtoDAsync_v2', [devptr, ptr, size_t, ptr], gpu, src, n, stream)
            sync()
            call('cuMemcpyDtoHAsync_v2', [ptr, devptr, size_t, ptr], dst, gpu, n, stream)
            sync()
            observed = C.string_at(dst, n)
            require(observed == expected, f'round trip byte mismatch at size {n}')
            rows.append({'bytes': n, 'readback_sha256': hashlib.sha256(observed).hexdigest()})
    except Exception as exc:
        work_error = exc
    finally:
        def close(symbol, sig, arg):
            try:
                call(symbol, sig, arg)
            except Exception as exc:
                close_errors.append(str(exc))

        if stream.value:
            close('cuStreamSynchronize', [ptr], stream)
        if gpu.value:
            close('cuMemFree_v2', [devptr], gpu)
        for host in (dst, src):
            if host.value:
                close('cuMemFreeHost', [ptr], host)
        if stream.value:
            close('cuStreamDestroy_v2', [ptr], stream)
        if ctx.value:
            close('cuCtxDestroy_v2', [ptr], ctx)
    require(not close_errors, f'work error={work_error}; CUDA cleanup failed: {close_errors}')
    if work_error:
        raise work_error
    return {'uuid': UUID, 'bdf': BDF, 'copies': rows, 'clean_close': True}


if __name__ == '__main__':
    try:
        require(len(sys.argv) == 2, 'private worker needs a supervisor node specification')
        boundary(json.loads(sys.argv[1]))
        print(json.dumps(transfer(Driver()), sort_keys=True), flush=True)
    except (ValueError, AttributeError, OSError) as exc:
        print(f'CUDA diagnostic worker failed: {exc}', file=sys.stderr, flush=True)
        sys.exit(1)
