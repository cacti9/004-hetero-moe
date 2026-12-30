#!/usr/bin/env python3
"""Build the pinned Metalium BFP2_B packer and check it, without hardware."""
import hashlib
import json
import math
import os
from pathlib import Path
import shlex
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
OUT = LAB / ".scratch/T007"
PIN = "cbd2992f8c73d2f440aa67626cb841eb1510b814"
DEFAULT_METAL = "/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal"
SRC = "tt_metal/impl/data_format"
DESCRIPTORS = "tt_metal/third_party/tt-cluster-descriptors"
MOCK = DESCRIPTORS + "/blackhole/p100_cluster_desc/p100_cluster_desc.yaml"
EDGE = 32
COUNT = EDGE**2
EXP_BYTES = 64
TILE_BYTES = 320


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def groups():
    """Map the exponent-byte index to 16 row-major positions in its face row."""
    for g in range(EXP_BYTES):
        row = g % 16 + 16 * (g // 32)
        col = 16 * ((g // 16) % 2)
        yield slice(row * EDGE + col, row * EDGE + col + 16)


def fixtures():
    golden = [0.0] * COUNT
    alphabet = [0, 1, 0, -1, 0.5, -0.5, 0.50390625, -0.50390625,
                1.5, -1.5, 1.875, -1.875, 0.25, -0.25, 0.375, -0.0]
    for g, lane in enumerate(groups()):
        scale = math.ldexp(1.0, -4 + (5 * g + g // 8) % 9)
        golden[lane] = [alphabet[(j + 3 * g) % 16] * scale for j in range(16)]

    zeros = ([0.0, -0.0, 2.0**-130, -2.0**-130, 2.0**-133, -2.0**-133, 0.0, -0.0]
             * (COUNT // 8))
    outlier = [0.0] * COUNT
    control = [1.0, -1.0, 0.75, -0.75, 0.5, -0.5, 0.25, -0.25] * 2
    outlier[0:16] = control[:15] + [-64.0]  # face 0, row 0: 15 nonzeros disappear
    outlier[16:32] = control              # face 1, same logical row: unchanged
    outlier[32:48] = control             # face 0, next row: unchanged
    outlier[64:80] = control[:14] + [2.0**100, -(2.0**126)]
    outlier[96:112] = [2.0**-126, -(2.0**-126), 2.0**-127, -(2.0**-127)] * 4

    rounding = [0.0] * COUNT
    rounding[:16] = [1.0, 1.5, 1.75, -1.5, 0.5, -0.5,
                     0.5 + 2.0**-24, -(0.5 + 2.0**-24), 0.5 - 2.0**-25,
                     0.5 + 2.0**-23, 0.5 + 2.0**-9, 0.5 - 2.0**-9,
                     -0.75, 0.875, 0.0, -0.0]
    return {"golden": golden, "zero/subnormal": zeros, "outlier/control": outlier, "rounding": rounding}


def bf16_round(v):
    """Fixture-only BF16 conversion; inputs are finite and do not overflow."""
    word = struct.unpack("<I", struct.pack("<f", v))[0]
    high, low = divmod(word, 1 << 16)
    high += low > 0x8000 or (low == 0x8000 and high % 2 != 0)
    return struct.unpack("<f", struct.pack("<I", high << 16))[0]


def reference(tile, *, align):
    """Independent real-scale model: frexp and Python round, no FP32 bit shifts."""
    exponents, payload = bytearray(), bytearray()
    decoded = [0.0] * COUNT
    for lane in groups():
        vals = tile[lane]
        peak = max(map(abs, vals))
        if peak < 2.0**-126:
            exponent, unit = 0, 1.0
        else:
            unbiased = math.frexp(peak)[1] - 1
            exponent, unit = unbiased + 127, math.ldexp(1.0, unbiased)
        exponents.append(exponent)
        codes = []
        for j, val in enumerate(vals):
            ratio = abs(val) / unit
            if align:
                # Metal aligns to a 23-fraction-bit fixed-point grid before RNE.
                ratio = math.floor(ratio * (1 << 23)) / (1 << 23)
            magnitude = min(round(ratio), 1) if abs(val) >= 2.0**-126 else 0
            code = (3 if val < 0 else 1) if magnitude else 0
            codes.append(code)
            decoded[lane.start + j] = (-unit if code == 3 else unit) if magnitude else 0.0
        payload.extend(sum(codes[j + k] * 4**k for k in range(4)) for j in range(0, 16, 4))
    return bytes(exponents + payload), decoded


def decode(packed):
    """Independent decoder, used on actual packed bytes rather than source floats."""
    require(len(packed) == TILE_BYTES, f"packed tile is {len(packed)} bytes")
    bf16 = [0] * COUNT
    for g, lane in enumerate(groups()):
        exponent = packed[g]
        for j in range(16):
            code = (packed[EXP_BYTES + 4 * g + j // 4] >> (2 * (j % 4))) & 3
            require(code != 2, f"negative zero code at face row {g}, lane {j}")
            if code:
                require(1 <= exponent <= 254, f"non-finite or non-normal code at face row {g}, lane {j}")
                bf16[lane.start + j] = (exponent << 7) | (0x8000 if code == 3 else 0)
    return struct.pack("<1024H", *bf16)


def bf16_bytes(tile):
    raw = struct.pack("<1024f", *tile)
    return b"".join(raw[i + 2:i + 4] for i in range(0, len(raw), 4))


def compare(actual, expected, tag):
    require(len(actual) == len(expected), f"{tag}: {len(actual)} bytes, expected {len(expected)}")
    offsets = [i for i, (a, e) in enumerate(zip(actual, expected)) if a != e]
    if offsets:
        i = offsets[0]
        region = "exponents" if (i % TILE_BYTES) < EXP_BYTES else "payload"
        raise RuntimeError(f"{tag}: {len(offsets)} byte mismatches; first at {i} ({region} for packed tiles): "
                           f"got 0x{actual[i]:02x}, expected 0x{expected[i]:02x}")


def verify(stage, tiles):
    golden = None
    for dtype in ("fp32", "bf16"):
        data = (stage / f"{dtype}.packed").read_bytes()
        require(len(data) == len(tiles) * TILE_BYTES, f"{dtype}: bad batch size {len(data)} bytes")
        for variant in ("face", "single"):
            compare((stage / f"{dtype}.{variant}").read_bytes(), data, f"{dtype}/{variant} vs row-major batch")
        unpacked = (stage / f"{dtype}.unpacked").read_bytes()
        require(len(unpacked) == 4 * COUNT * len(tiles), f"{dtype}: wrong unpacked length")
        for t, (name, fp32) in enumerate(tiles.items()):
            values = fp32 if dtype == "fp32" else list(map(bf16_round, fp32))
            actual = data[t * TILE_BYTES:(t + 1) * TILE_BYTES]
            expected, answer = reference(values, align=True)
            compare(actual, expected, f"{dtype}/{name}: pack vs aligned reference")
            decoded = decode(actual)
            compare(decoded, bf16_bytes(answer), f"{dtype}/{name}: independent decode vs reference BF16")
            compare(unpacked[t * 4 * COUNT:(t + 1) * 4 * COUNT], struct.pack("<1024f", *answer),
                    f"{dtype}/{name}: Metalium unpack vs reference FP32")

            _, ideal_answer = reference(values, align=False)
            deltas = [i for i, (a, b) in enumerate(zip(answer, ideal_answer)) if a != b]
            require(deltas == ([6, 7] if (dtype, name) == ("fp32", "rounding") else []),
                    f"{dtype}/{name}: unexpected ideal-rounding deltas at {deltas}")
            lost = sum(a != 0.0 and b == 0.0 for a, b in zip(values, ideal_answer))
            changed = sum(a != b for a, b in zip(values, ideal_answer))
            max_abs = max(abs(a - b) for a, b in zip(values, ideal_answer))
            print(f"{dtype}/{name}: exponent+payload and decoded bits match; ideal loss: "
                  f"changed {changed}/{COUNT}, zeroed {lost}, max_abs {max_abs:.9g}; "
                  f"extra alignment deltas at {deltas}", flush=True)

            if name == "golden":
                require(actual[0] == 123 and actual[64:68] == bytes.fromhex("c4 d0 dd 00"),
                        "golden first-face-row sentinel failed")
                if golden is None:
                    golden = actual, decoded
                else:
                    require(golden == (actual, decoded), "golden BF16 and FP32 disagree")
            elif name == "zero/subnormal":
                require(actual == bytes(TILE_BYTES), "zero or subnormal failed to flush")
            elif name == "outlier/control":
                require((actual[0], actual[1], actual[16]) == (133, 127, 127), "outlier exponent coupling failed")
                require(actual[64:68] == bytes.fromhex("00 00 00 c0") and
                        actual[68:72] == actual[128:132] == bytes.fromhex("dd 00 dd 00"),
                        "outlier suppression or control payload failed")
    return golden


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inside(metal):
    git = ["git", "--no-optional-locks", "-C", str(metal)]
    head = run([*git, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    require(head == PIN, f"expected Metalium {PIN}, got {head}")
    run([*git, "diff", "--quiet", "HEAD", "--", SRC, "tt_metal/api/tt-metalium/data_formats", DESCRIPTORS])
    build = metal / "build-arch"
    libdirs = [build / p for p in ("tt_metal", "lib", "tt_stl", "tt_metal/third_party/umd/lib")]
    print(f"Metalium HEAD {head}; libtt_metal.so SHA256 {sha(libdirs[0] / 'libtt_metal.so')}", flush=True)
    entries = json.loads((build / "compile_commands.json").read_text())
    tiles = fixtures()
    with tempfile.TemporaryDirectory(prefix="host-", dir=OUT) as tmp:
        stage = Path(tmp)
        objects = []
        for base, source in [("bfloat2.cpp", metal / SRC / "bfloat2.cpp"),
                             ("blockfloat_common.cpp", metal / SRC / "blockfloat_common.cpp"),
                             ("probe.cpp", HERE / "probe.cpp")]:
            compile_source = metal / SRC / ("bfloat2.cpp" if base == "probe.cpp" else base)
            entry, = [e for e in entries if Path(e["file"]) == compile_source]
            cmd = shlex.split(entry["command"])
            require(cmd[-4] == "-o" and cmd[-2] == "-c", "unsupported compile_commands.json entry")
            pch = cmd.index("-include")
            del cmd[pch:pch + 2]  # compile directly; do not use or rebuild an out-of-lab PCH
            obj = base + ".o"
            cmd[-3], cmd[-1] = obj, str(source)
            run([*cmd, "-ffunction-sections", "-fdata-sections"], cwd=stage)
            objects.append(obj)
        run([cmd[0], *objects, "-Wl,--gc-sections", "-Wl,-rpath," + ":".join(map(str, libdirs)),
             *(f"-L{p}" for p in libdirs), "-ltt_metal", "-ltracy", "-ltt_stl", "-ltt-umd", "-latomic",
             "-o", "probe"], cwd=stage)
        (stage / "fixtures.f32le").write_bytes(b"".join(struct.pack("<1024f", *v) for v in tiles.values()))
        run(["./probe"], cwd=stage)
        for basename, data in zip(("weights.bin", "expected.bin"), verify(stage, tiles)):
            temp = stage / basename
            temp.write_bytes(data)
            print(f"{OUT / basename}: {len(data)} bytes, SHA256 {sha(temp)}", flush=True)
            temp.replace(OUT / basename)


def main():
    if sys.argv[1:2] == ["--inside"]:
        inside(Path(sys.argv[2]))
        return
    require(len(sys.argv) <= 2, f"usage: {sys.argv[0]} [tt-metal checkout]")
    metal = Path(sys.argv[1] if len(sys.argv) == 2 else DEFAULT_METAL).resolve(strict=True)
    require((metal / MOCK).is_file(), f"missing mock descriptor: {metal / MOCK}")
    require(OUT.resolve().is_relative_to(LAB), f"refusing to write outside {LAB}: {OUT}")
    for d in ("home", "tmp", "cache"):
        require(not (OUT / d).is_symlink(), f"refusing symlink: {OUT / d}")
        (OUT / d).mkdir(parents=True, exist_ok=True)
    # The only writable host path in the build/runtime namespace is lab scratch.
    # /dev is a fresh synthetic device tree (no accelerator nodes), and there is no network.
    run(["/usr/bin/bwrap", "--die-with-parent", "--unshare-net", "--ro-bind", "/", "/",
         "--dev", "/dev", "--proc", "/proc", "--bind", str(OUT), str(OUT), "--chdir", str(OUT),
         "--clearenv", "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "HOME", str(OUT / "home"),
         "--setenv", "TMPDIR", str(OUT / "tmp"), "--setenv", "XDG_CACHE_HOME", str(OUT / "cache"),
         "--setenv", "TT_METAL_CACHE", str(OUT / "cache"), "--setenv", "TT_METAL_RUNTIME_ROOT", str(metal),
         "--setenv", "TT_METAL_MOCK_CLUSTER_DESC_PATH", str(metal / MOCK),
         "--", sys.executable, "-B", str(Path(__file__).resolve()), "--inside", str(metal)])


if __name__ == "__main__":
    main()
