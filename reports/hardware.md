# C007 T001/A001 — host and accelerator inventory

Captured 2026-12-24 17:37–17:40 JST (`+09:00`) on `2025msiarch`, without starting a lab workload. **Idle/background snapshots, not controlled idle, allocation tests, or throughput measurements.** Existing desktop and compute processes were left running. Only this report was written.

## Host, drivers and runtimes

| Item | Observation |
|---|---|
| Platform | AMD Ryzen 9 9950X, 16 cores/32 threads; MSI MAG X870E TOMAHAWK WIFI (MS-7E59), AMI BIOS `2.AC2` (DMI date `06/01/2026`). |
| RAM | Plan names 96 GB DDR5; Linux `MemTotal` **96,183,552 KiB (91.73 GiB)**, `MemAvailable` **77,284,040 KiB (73.70 GiB)** at 17:37:23; `SwapTotal` 48,167,932 KiB (45.94 GiB), `SwapFree` 34,811,468 KiB (33.20 GiB). No reserved hugetlb pages (`HugePages_Total=0`, distinct from THP). DIMM population and speed unverified. |
| OS/kernel/NUMA | Arch Linux `7.3.9-arch1-1` x86_64, SMP PREEMPT_DYNAMIC. Single online NUMA node 0, CPUs `0–31`. PCI `numa_node=-1` for all three targets and listed bridges (no explicit device node), `local_cpulist=0-31`. |
| NVIDIA | Loaded `nvidia` and `nvidia-smi`/KMD `620.85.02` (`nvidia-open-beta-dkms` and `nvidia-utils-beta`); `nvidia-smi` CUDA UMD `13.5`. CUDA toolkit package `13.5.1-1`; `nvcc` release 13.5, `V13.5.79`. RTX 5090 VBIOS `98.02.2E.00.B0`. |
| Tenstorrent | Loaded `tenstorrent` KMD `2.12.0` (`dkms status` installed for running kernel; loaded `srcversion=E59D53DA3A00B19BD1D8E2A`). `tt-smi` 6.8.1 and `tt-umd` 0.9.17 are installed in the TT-SMI uv tool environment. The host TT-Metal checkout has build artifacts (`build-arch/tt_metal/libtt_metal.so`, `build-arch/ttnn/_ttnn.so`) and a `python_env` TTNN package labeled `0.1.dev1+gcbd2992`; default Python did not list TTNN/TT-Metal/TT-UMD metadata. Container checkout also has `build-ubuntu` artifacts; neither build was loaded or smoke-tested. |
| USB4 | Running kernel's `thunderbolt` driver binds ASM4242 router `0000:78:00.0`; router NVM `200011.240802`. Both ASMedia 246x routes `0-1` and `0-3` report generation 4, authorized, `link=usb4`, RX/TX `20.0 Gb/s` per lane ×2 (40 Gb/s nominal per direction **per cable**, not PCIe payload). |

## Per-device map and background readings

Speeds are negotiated / endpoint-advertised max; in the path column every BDF is on domain `0000`, host to endpoint. NUMA column gives kernel device value, not an inferred node assignment.

| Device / ID | Endpoint BDF / driver | Full PCI ancestry | Negotiated / endpoint max | NUMA / IOMMU group | Idle/background sample |
|---|---|---|---|---|---|
| RTX 5090, NVIDIA index 0 (`10de:2b85`) | `0000:01:00.0` / `nvidia` | `00:01.1 → 01:00.0` | Gen5 32 GT/s ×16 / Gen5 32 GT/s ×16 | `-1` / 14 | 32,607 MiB total, 2,557 MiB used, 29,593 MiB free, 459 MiB reserved (driver-reported, rounded); P0, 7% GPU, display on; later 54.34 °C / 44.75 W. |
| Blackhole P150a, `/dev/tenstorrent/0` (`1e52:b140`, subsystem `1e52:0040`), ASIC `8FB73AF33254E512`, serial `000004033192413D` | `0000:19:00.0` / `tenstorrent` | `00:02.2 → 15:00.0 → 16:00.0 → 17:00.0 → 18:00.0 → 19:00.0` | Gen4 16 GT/s ×4 / Gen5 32 GT/s ×16 | `-1` / 25 | 50.662 °C, 20 W, 1,518 RPM; AI/ARC/AXI clocks 800/800/960 MHz; bundle `19.17.1.0`, M3 app `0.33.1.0`. |
| Blackhole P150a, `/dev/tenstorrent/1` (`1e52:b140`, subsystem `1e52:0040`), ASIC `616688798A8467F5`, serial `0000040331924050` | `0000:49:00.0` / `tenstorrent` | `00:02.2 → 15:00.0 → 16:01.0 → 47:00.0 → 48:00.0 → 49:00.0` | Gen4 16 GT/s ×4 / Gen5 32 GT/s ×16 | `-1` / 26 | 53.225 °C, 23 W, 1,726 RPM; AI/ARC/AXI clocks 800/800/960 MHz; bundle `19.17.1.0`, M3 app `0.33.1.0`. |

`fuser /dev/tenstorrent/0 /dev/tenstorrent/1` reported no holders visible to the invoking user; neither card's idle state was forced or proved. Each TT BAR4 is 32 GiB; that is an address aperture, not measured allocatable TT DRAM. RTX 4060 Ti `0000:10:00.0` is not a target and is on the separate chipset root port `00:02.1`; it had a background compute process holding ~4.7 GiB.

## Physical links, USB4 tunnel reporting and contention

| PCI link / port pair | Negotiated at both ends | Advertised max by side |
|---|---|---|
| `00:01.1 ↔ 01:00.0` (AMD CPU GPP to 5090) | 32 GT/s ×16 | 32 GT/s ×16 on both |
| **`00:02.2 ↔ 15:00.0`** (AMD CPU GPP to ASM4242 upstream) | **16 GT/s ×2** | CPU port 32 GT/s ×2; ASM4242 16 GT/s ×4 |
| `16:00.0 ↔ 17:00.0`, `16:01.0 ↔ 47:00.0` (ASM4242 downstream to ASMedia 2461 tunnel-side bridge) | PCI config view: 2.5 GT/s ×1 each | 2.5 GT/s ×1 on both sides of each |
| `18:00.0 ↔ 19:00.0`, `48:00.0 ↔ 49:00.0` (ASMedia 2461 downstream to P150a) | 16 GT/s ×4 each | Bridge ports 16 GT/s ×4; card endpoints 32 GT/s ×16 |

The **two TT branches share one Gen4 ×2 ASM4242 host uplink**; the 5090's Gen5 ×16 root link is separate. ASM4242 sibling branches `16:02.0 → 77:00.0` (USB xHCI) and `16:03.0 → 78:00.0` (USB4 router) also sit below that uplink. Gen4 ×2 gives a PCIe line-code ceiling of ~3.94 GB/s per direction aggregate, not a measured rate or a lower bound. Linux's PCI enumeration printed `2.000 Gb/s available PCIe bandwidth` for each TT endpoint (2026-12-24 11:27:39 journal), based on the 2.5 GT/s ×1 tunnel-facing PCI registers at `16:00.0` / `16:01.0`. That is the PCI hierarchy's reported value, **not** a measured USB4 tunnel ceiling or cable signaling rate. The December 23 hotplug log correlates USB4 route `0-3` appearing at 16:39:49 with `49:00.0` enumerating at 16:39:50; `0-1` corresponds to `19:00.0` by elimination (route mapping inferred, not physically traced). Measure host-staged latency/payload rates with each card alone and then both active before treating them as independent.

## Checkout revisions (local, no fetch)

TT sources below are under `/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/`; working-tree flags refer to tracked files only. UMD commits are gitlinks at checkout HEAD, and match initialized submodule HEADs where stated.

| Checkout | Branch / HEAD | Tracked status / UMD |
|---|---|---|
| This lab | `development` / `920573d6627fe765879e494c3761aa72fb73bdbc` | Existing changes present; no origin configured. |
| `tt-kmd` | Detached, tag `ttkmd-2.12.0` / `dafdb06c3239faa756fc38949c8228d921d32598` | No tracked changes shown; DKMS source `/usr/src/tenstorrent-2.12.0` resolves to a Git checkout at the same HEAD. |
| `tt-metal` | `main` / `cbd2992f8c73d2f440aa67626cb841eb1510b814` | Tracked changes present; UMD `b255b89df1d2529eb63dc0153237da6fa8635153` initialized and matches gitlink. |
| `tt-metal-container` | `cs-fundamentals-docker` / `cbd2992f8c73d2f440aa67626cb841eb1510b814` | Tracked changes present; same initialized UMD `b255b89df1d2529eb63dc0153237da6fa8635153`. |
| `tt-metal-wan-p150x2` | `wan-p150x2` / `d80d9482a418cf04ddcbeecf6adb67010d3091e6` | Tracked changes present; UMD gitlink `889651ea5525379cc6bf1807e56404661b48a76d`, submodule path absent. |

No Basalt or Strata checkout was found in a depth-two read-only directory search of `repos/FROM-GITHUB`; no clone or sibling lab search was performed. Local checkout IDs do not prove which build will run in the lab, especially with tracked changes.

## Evidence commands and blockers

```bash
date -Is; uname -a; lscpu; free -h
grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree|HugePages_Total):' /proc/meminfo
head -n1 /sys/class/dmi/id/{board_vendor,board_name,bios_vendor,bios_version,bios_date}
head -n1 /sys/devices/system/node/online
lspci -Dnn; lspci -Dtv
for b in 00:01.1 01:00.0 00:02.2 15:00.0 16:00.0 17:00.0 18:00.0 19:00.0 16:01.0 47:00.0 48:00.0 49:00.0; do
  d=/sys/bus/pci/devices/0000:$b; readlink -f "$d"; lspci -Dnnk -s "0000:$b"
  head -n1 "$d"/{current_link_speed,current_link_width,max_link_speed,max_link_width,numa_node,local_cpulist}
  readlink -f "$d/iommu_group"
done
lspci -Dvv -s 0000:19:00.0; lspci -Dvv -s 0000:49:00.0
ls -l /sys/class/tenstorrent/ /dev/tenstorrent/by-id/ /sys/bus/thunderbolt/devices/
head -n1 /sys/class/tenstorrent/*/tt_*
head -n1 /sys/bus/pci/devices/0000:{19,49}:00.0/hwmon/hwmon*/{name,*_label,*_input}
head -n1 /sys/bus/thunderbolt/devices/0-{1,3}/{generation,authorized,rx_speed,tx_speed,rx_lanes,tx_lanes,usb4_port1/link}
head -n1 /sys/bus/thunderbolt/devices/0-0/nvm_version
journalctl -b -k --no-pager -g 'thunderbolt.*(0-1|0-3)|pci 0000:(19|49):00.0'
fuser /dev/tenstorrent/0 /dev/tenstorrent/1
nvidia-smi; nvcc --version; lsmod; dkms status
nvidia-smi --query-gpu=index,name,pci.bus_id,driver_version,memory.total,memory.used,memory.free,pstate,utilization.gpu,pcie.link.gen.current,pcie.link.gen.max,pcie.link.width.current,pcie.link.width.max --format=csv
nvidia-smi -i 0000:01:00.0 --query-gpu=vbios_version,temperature.gpu,power.draw --format=csv
nvidia-smi -i 0000:01:00.0 -q -d MEMORY
for m in nvidia tenstorrent thunderbolt; do modinfo "$m"; done
head -n1 /sys/module/{nvidia,tenstorrent}/{version,srcversion}
pacman -Q | grep -Ei '(^linux |nvidia|^cuda|tenstorrent|tt-metal|tt-smi|thunderbolt|^bolt)'
PYTHONDONTWRITEBYTECODE=1 tt-smi --help
rg -n '^def discover|set_power_state' ~/.local/share/uv/tools/tt-smi/lib/python3.12/site-packages/tt_smi/utils.py
grep -EH '^(Name|Version):' ~/.local/share/uv/tools/tt-smi/lib/python3.12/site-packages/{tt_smi-,tt_umd-}*.dist-info/METADATA
TT=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent
grep -EH '^(Name|Version):' "$TT"/tt-metal/python_env/lib/python3.12/site-packages/ttnn-*.dist-info/METADATA
for d in . "$TT"/{tt-kmd,tt-metal,tt-metal-container,tt-metal-wan-p150x2} /usr/src/tenstorrent-2.12.0; do
  git --no-optional-locks -C "$d" rev-parse --show-toplevel HEAD
  git --no-optional-locks -C "$d" symbolic-ref -q --short HEAD
  git --no-optional-locks -C "$d" status --porcelain=v1 -uno --ignore-submodules=all
  git --no-optional-locks -C "$d" ls-tree HEAD tt_metal/third_party/umd
done
```

- `dmidecode -t 17` was denied both SMBIOS table and `/dev/mem` access; `lspci -vv` PCI capability bodies were access-denied, so link values come from sysfs instead. `dmesg` was denied; `journalctl -b -k` was readable. No privilege escalation.
- TT-SMI help and metadata were inspected, but `tt-smi --list` and `--snapshot` were not run: installed `tt_smi/utils.py:620` routes discovery through `TopologyDiscovery.discover()` then requests `TTDevice.PowerState.IDLE` on each device. Firmware and telemetry were obtained through kernel read-only sysfs attributes instead.
- Not verified under the read-only scope: TTNN/UMD device opening and app compatibility, allocatable device memory, pinned-buffer capacity, loaded PCIe state, effective USB4 tunnel bandwidth/contention, or end-to-end host-staged latency. No installs, resets, configuration changes, or checkout writes.
