#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
lab=$(realpath -e "$(dirname "$0")/../..")
out="$lab/.scratch/T059"
[[ $(realpath -e "$lab/.scratch") == "$lab/.scratch" && ! -L $out ]]
mkdir -p "$out"
for private in tmp home cache config data state; do
  [[ ! -L $out/$private ]]
  mkdir -p "$out/$private"
done
# Mount staging is the only host-side write before the sandbox; logs/builds/tests live under T059.
exec bwrap --die-with-parent --unshare-user --unshare-pid --unshare-net --unshare-ipc --cap-drop ALL \
  --ro-bind / / --dev /dev --proc /proc --bind "$out" "$out" --bind "$out/tmp" /tmp \
  --chdir "$out" --clearenv --setenv PATH /usr/bin:/bin --setenv HOME "$out/home" --setenv TMPDIR /tmp \
  --setenv XDG_CACHE_HOME "$out/cache" --setenv XDG_CONFIG_HOME "$out/config" \
  --setenv XDG_DATA_HOME "$out/data" --setenv XDG_STATE_HOME "$out/state" \
  --setenv PYTHONDONTWRITEBYTECODE 1 --setenv LC_ALL C \
  /usr/bin/bash -euc '
    lab=$1 out=$2
    [[ $(ulimit -c) == 0 ]]
    [[ -z $(find /dev -type b -o -type c ! -name null ! -name zero ! -name full ! -name random ! -name urandom ! -name tty ! -name ptmx) ]]
    [[ ! -e /dev/tenstorrent && ! -e /dev/dri && ! -e /dev/nvidiactl && ! -e /dev/kfd ]]
    { for dir in / /tmp "$out"; do findmnt -no TARGET,OPTIONS -T "$dir"; done; } > sandbox.log
    [[ $(stat -c %d:%i /tmp) == $(stat -c %d:%i "$out/tmp") ]]
    { printf "no accelerator nodes; zero core limit; isolated private /dev and network\n";
      python3 -IB -c "import os,tempfile; assert os.statvfs(\"/\").f_flag & os.ST_RDONLY; assert not os.statvfs(\"/tmp\").f_flag & os.ST_RDONLY; f=tempfile.TemporaryFile(dir=\"/tmp\"); f.write(b\"T059\"); f.close(); print(\"effective root read-only; lab-backed tmpfile ok\")";
    } >> sandbox.log
    python3 -IB "$lab/probes/gate_m8/build.py" > build.log 2>&1
    ./gate_m8_offline --offline-check "$lab/.scratch/T022" > offline.log 2>&1
    rc=0; ./gate_m8_offline --physical-authorized > no-device-mode.log 2>&1 || rc=$?
    [[ $rc == 2 ]] && grep -q "no device mode" no-device-mode.log
    ldd ./gate_m8_offline > ldd.log
    python3 -IB "$lab/probes/gate_m8/cross_compile.py" > cross-compile.log 2>&1
    find kernel_objects -name "*.o" -type f -print0 | sort -z | xargs -0 readelf -h > object-headers.log
    [[ $(grep -c "Machine:.*RISC-V" object-headers.log) == 16 && $(grep -c "Type:.*REL" object-headers.log) == 16 ]]
    nm -C ./gate_m8_offline > host-symbols.log
    grep -q " T gate_m8::run_matched(" host-symbols.log
    find "$lab/probes/gate_m8" kernel_objects -type f -print0 | sort -z | xargs -0 sha256sum > build-inputs-and-objects.sha256
    sha256sum gate_m8_offline >> build-inputs-and-objects.sha256
  ' _ "$lab" "$out"
