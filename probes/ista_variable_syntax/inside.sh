#!/bin/bash
set -euo pipefail
umask 077
ulimit -c 0
ulimit -v 3145728
[[ $PWD == /lab && ! -e /sys && ! -e /dev/nvidia0 && ! -e /dev/tenstorrent ]]
for path in / /src /overlay /usr /opt/cuda /dev /proc; do
 [[ $(findmnt -nr -o VFS-OPTIONS -T "$path") =~ (^|,)ro(,|$) ]]
done
[[ $(wc -l </proc/net/route) == 1 ]]
g++ --version | head -1
printf 'Source revision: '; git -C /src rev-parse HEAD
sha256sum /overlay/include/basalt/core/expert_tier.hpp /overlay/src/core/* /usr/bin/g++ > logs/inputs.sha256
flags=(-DBASALT_CUDA_CC=120 -DBASALT_NVTX=1 -O3 -DNDEBUG -std=c++20 -Wall -Wextra -I/overlay/include -I/src/include -I/src/src/core -isystem /opt/cuda/targets/x86_64-linux/include -isystem /opt/cuda/targets/x86_64-linux/include/cccl -fsyntax-only)
printf 'Command: g++'; printf ' %q' "${flags[@]}"; printf ' /overlay/src/core/UNIT.cpp\n'
failed=0
for unit in expert_tier expert_tier_lookup expert_tier_plan expert_tier_ram; do
 echo "=== $unit ==="
 set +e
 g++ "${flags[@]}" "/overlay/src/core/$unit.cpp" > "logs/$unit.log" 2>&1
 rc=$?
 set -e
 printf '%s exit=%s\n' "$unit" "$rc" | tee -a logs/results.txt
 cat "logs/$unit.log"
 (( rc == 0 )) || failed=1
done
exit "$failed"
