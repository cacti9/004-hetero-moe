#!/usr/bin/env bash
# Compiler and pure host mock only. No CMake probes, linking or engine execution.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
root=$PWD
lab=$root/.scratch/T158
probe=$root/probes/ista_override_engine
pin=$root/.scratch/T003/basalt
rev=b9761d8d944888a0b8de5b568f7e4b24e1f1580d
[[ ! -L $lab && $(git --no-optional-locks -C "$pin" rev-parse HEAD) == "$rev" ]]
mkdir -p "$lab"/{work,tmp,home,out}
export TMPDIR="$lab/tmp"
if [[ ${1:-} == host ]]; then
    g++ -std=c++20 -O1 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all "$probe/mock.cpp" -o "$lab/out/mock"
    "$lab/out/mock" | tee "$lab/out/host.txt"
    exit
fi
if [[ ${1:-} == flow ]]; then
    src="$lab/work/src/models/deepseek41"
    # Only the prompt prologue through its unconditional opt-in return;
    # no MMQ code. Exact window loop and decode entry. Stub Session::step.
    {
        awk '/^model::Result Session::prefill_chunk/{on=1} /if .*prefillp::kStepPrompt/{exit} on' "$src/session_prompt.cpp"
        echo '}'
        awk '/^bool Session::step_prompt_tokens/{on=1} on; on && /^}/{exit}' "$src/session_step.cpp"
        awk '/^model::Result Session::decode_window/{on=1} on; on && /^}/{exit}' "$src/session_decode.cpp"
    } > "$lab/out/flow.inc"
    g++ -std=c++20 -O1 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all -DBASALT_T158=2 \
        -I"$lab/out" "$probe/flow.cpp" -o "$lab/out/flow"
    "$lab/out/flow" | tee "$lab/out/flow.txt"
    exit
fi
[[ ${1:-} == objects ]]
git --no-optional-locks -C "$pin" archive "$rev" include src | tar -xf - -C "$lab/work"
exec /usr/bin/bwrap --unshare-all --unshare-user --disable-userns --die-with-parent --new-session --clearenv \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/bin /sbin \
    --symlink usr/lib /lib --symlink usr/lib /lib64 --ro-bind /etc/ld.so.cache /etc/ld.so.cache \
    --ro-bind /opt/cuda /opt/cuda --ro-bind "$probe" /probe --bind "$lab" /lab --bind "$lab/tmp" /tmp \
    --proc /proc --remount-ro /proc --dev /dev --remount-ro /dev --remount-ro / \
    --setenv PATH /opt/cuda/bin:/usr/bin --setenv HOME /lab/home --setenv LC_ALL C \
    --setenv TMPDIR /tmp --setenv CUDA_VISIBLE_DEVICES '' --chdir /lab/work -- bash /probe/objects.sh
