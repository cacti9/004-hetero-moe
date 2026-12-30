# T482 / A001 – host Nano driver, offline only

API `#include "nano_device.hpp"` (`-I.scratch/T482`). Construct `bh_gsq::BlackholeDevice d(logical_slot)` once; `nano::init(d)` itself boots embedded firmware, checks workers and installs + reads back both descriptors on **every** tile. Do not load firmware yourself. Use `d.write_dram(ch, 0x20000000ull+uint64_t(slot)*442368, data, nslots*442368)` for contiguous slots. `BH_VERIFY=1` samples first, middle and last word via T407 NOC ioctl per write, no per-slot log; any nonempty BH_VERIFY (including `0`) enables. Call `d.check_workers()` at shutdown before `d.park()`; destructor also parks on unwinding. On exception abort work, no retries. Serialize all calls per card externally. `nano::run` takes distinct contiguous host buffers; passing `false` as constructor second arg selects explicit MMIO for KAT, never automatic fallback on DMA failure.

## Build from repo root (not run instructions)

```
# T481 owner builds .scratch/T481/bh: make firmware
bash .scratch/T482/build.sh test     # CPU only; no device objects linked
bash .scratch/T482/build.sh host     # compile device.o + quant.o only
bash .scratch/T482/build.sh          # AFTER T481 make firmware: all three objects + temporary link check
# link KAT example; use same three objects with lead's relink script
# g++ -std=c++20 -DP150_DUAL -I.scratch/T482 -I.scratch/T481/bh/src -Iprobes/bh_p150 KAT.cpp .scratch/T482/{device,quant,firmware}.o -pthread -o KAT
```

Fresh T481 objects required after any FW/header change. `build.sh` defaults to g++ -std=gnu++20 -O2 -ffp-contract=off -fPIC -DP150_DUAL; add this define to any TU using serial9.hpp to avoid ODR mismatches. Do not also link a second bh_gsq_quant.cpp. No installation or hardware access. Do not run device-linked binaries offline.

## Traps

- `serial9.hpp::open_slot` only: slot 0=A, slot 1=B, **not Linux minors**. `BASALT_BH_SERIALS` must be `0000040331924050` or `0000040331924050,000004033192413D`, not B alone. Both validated before opening either. Parity must equal `ordinal & 1`, ordinals 0..27. T407 safety inherited incl. exclusive binding, BAR limits, 120 workers, ARC scratch skip, checked KMD mapping; constructor failures now unwind mappings + FD too. No T407 fill10/legacy offload sink.
- Use `BH_CMD_NANO` (13, not 12 which is lab echo), output FP32 fresh, no clamp, no extra router scale or accumulation. BFP4 runs use **2** phases, unlike default legacy pools. Every row has 1..10 distinct active IDs, finite final FP32 (signed or zero weights legal), optional `(-1,0)` tail only for low-level KAT. Invalid shape/route, including last row, rejected before first submission. Split 32 rows into at most four **disjoint** <=8-row commands; each holds all 80 possible routes, grouping shared IDs once per packet. No cross-packet reduction needed.
- Bank slot 7167 has unsigned delta > INT32_MAX. End exclusive per channel is 3707764736 = **3536 MiB** (initial independent static assertion typo 3568 caught and corrected); no 4 GiB wrap. Zero-strip W2 descriptors still installed for t>=48. No 5:3 split. `write_dram` is deliberately specialized to whole Nano slots on this private branch, not for legacy benchmarks.
- FW owner owns make target `firmware`; generic upstream `make all` isn't this host build. No generated FW checked in here. Verify `build.sh` default after FW prepared; early offline attempt reported `Need fresh T481 make firmware first`.

## Evidence

`./build.sh host` successful. `./build.sh test` and `g++ -std=c++20 -DP150_DUAL -I../T481/bh/src -I../../probes/bh_p150 -O1 -fsanitize=address,undefined -fno-sanitize-recover=all test.cpp -o test_cpu && ./test_cpu` (cwd `.scratch/T482`) both passed, using pure shared `nano_fw::valid` on every command and rejecting truncated sizes. `nm -uC test_cpu` shows no open, ioctl, mmap, filesystem or bh_gsq references.

```
PASS grouped rows=1..32 k=1..10 modes=shared,unique,mixed ord=0,1,26,27 packets=9600
PASS serial allowlist, all 7168 slots x 120 tiles x 2 runs, invalid routes/bounds, pool_end=3707764736
```

Compile/link shape verified separately with temporary 32-byte all-zero array declaration in place of missing generated header (`g++ -shared -Wl,-z,defs`); exported `nano::init`, `nano::run`. Temporary link artifact and dummy array removed immediately, never executed. Actual firmware embedding/link requires T481 build. No device inspection or running any device-linked target. No hardware correctness/performance claims.
