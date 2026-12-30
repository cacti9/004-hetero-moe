"""Device-independent workload, timing, and validation (stdlib only)."""

import ctypes as C
import random
from time import perf_counter_ns

ROWS = (1, 2, 4, 6, 8, 32, 128)
ROW_BYTES = 5120 * 2
MAX_TRIALS = 8192  # Each seed gives distinct BF16 words within a size.
STAGES = (
    "cuda_d2h", "cpu_to_tt_host", "tt_h2d", "tt_d2h", "cpu_to_cuda_host", "cuda_h2d",
    "cpu_memcpy_total", "roundtrip",
)
POISON = 0xff


class Payloads:
    def __init__(self, size):
        rng = random.Random(0x5090150)
        self.low = rng.randbytes(size // 2)
        self.high = self.low.translate(bytes(0x40 | (i & 31) for i in range(256)))
        self.word_bytes = size

    def __call__(self, trial):
        if not 0 <= trial < MAX_TRIALS:
            raise ValueError("trial outside payload seed range")
        data = bytearray(self.word_bytes)
        data[::2] = self.low.translate(bytes(i ^ (trial & 255) for i in range(256)))
        data[1::2] = self.high.translate(bytes(i ^ (trial >> 8) for i in range(256)))
        return bytes(data)


def quantiles_ns(values):
    ordered = sorted(values)
    return {f"p{p}": ordered[(p * len(ordered) + 99) // 100 - 1] for p in (50, 95, 99)}


def validate_counts(warmup, samples):
    if not (warmup >= 1 and samples >= 1 and warmup + samples <= MAX_TRIALS):
        raise ValueError(f"require positive warmup/samples and at most {MAX_TRIALS} total trials per size")


def timed_echo(buf, size, host_path, clock):
    """Each transfer method must return only after the associated transfer completes."""
    staged = host_path == "staged"
    src = buf.tt_src if staged else buf.cuda_out
    dst = buf.tt_dst if staged else buf.cuda_in
    t0 = clock()
    buf.cuda_d2h()
    t1 = clock()
    if staged:
        C.memmove(src, buf.cuda_out, size)
        t2 = clock()
    else:
        t2 = t1
    buf.tt_write(src)
    t3 = clock()
    buf.tt_read(dst)
    t4 = clock()
    if staged:
        C.memmove(buf.cuda_in, dst, size)
        t5 = clock()
    else:
        t5 = t4
    buf.cuda_h2d()
    t6 = clock()
    return (t1 - t0, t2 - t1, t3 - t2, t4 - t3, t5 - t4, t6 - t5,
            (t2 - t1) + (t5 - t4), t6 - t0)


def benchmark(buffers_for_size, warmup, samples, host_path, clock=perf_counter_ns):
    validate_counts(warmup, samples)
    if host_path not in ("shared", "staged"):
        raise ValueError("unrecognized host path")
    results = []
    for rows in ROWS:
        size = rows * ROW_BYTES
        payload = Payloads(size)
        measured = []
        with buffers_for_size(size, host_path) as buf:
            for trial in range(warmup + samples):
                expected = payload(trial)
                # Outside wall interval: seed CUDA source, poison CUDA destination
                # and host buffers, and drain preparation before starting the clock.
                buf.prepare(expected)
                sample = timed_echo(buf, size, host_path, clock)
                # Read back the distinct CUDA destination (not the return staging buffer).
                actual = buf.readback()
                if actual != expected:
                    offset = next((i for i, (a, b) in enumerate(zip(actual, expected)) if a != b),
                                  min(len(actual), len(expected)))
                    phase = "warmup" if trial < warmup else "measured"
                    raise RuntimeError(f"byte mismatch: rows={rows} {phase} trial={trial} offset={offset} "
                                       f"actual={actual[offset:offset+8].hex()} expected={expected[offset:offset+8].hex()}")
                if trial >= warmup:
                    measured.append(sample)
        counts = 2 if host_path == "staged" else 0
        results.append({"rows": rows, "bytes_per_leg": size,
                        "application_cpu_copy_calls": counts, "application_cpu_copy_bytes": counts * size,
                        "validated_trials": warmup + samples, "samples_ns": measured,
                        "quantiles_ns": {stage: quantiles_ns(v) for stage, v in zip(STAGES, zip(*measured))}})
    return results


def logical_id_for_bus(bus_map, bdf):
    """UMD emits quoted, 0x-prefixed PCI buses, not character-device minors."""
    if not isinstance(bus_map, dict) or len(bus_map) != 1:
        raise RuntimeError(f"expected a singleton TT bus map, got {bus_map!r}")
    (logical, bus), = bus_map.items()
    if (type(logical) is not int or not 0 <= logical < (1 << 31) or not isinstance(bus, str)
            or not bus.startswith("0x") or int(bus, 16) != int(bdf.split(":")[1], 16)):
        raise RuntimeError(f"TT descriptor does not match requested PCI bus {bdf}: {bus_map!r}")
    return logical
