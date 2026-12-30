#!/bin/bash
# Offline only: relink.sh path/to/overlay [extra.o ...] [-lcrypto]
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
export TMPDIR=$here LIBRARY_PATH=/opt/cuda/lib CUDA_VISIBLE_DEVICES='' GIT_OPTIONAL_LOCKS=0
unset CUDAARCHS NVCC_PREPEND_FLAGS NVCC_APPEND_FLAGS
exec nice -n 15 python3 -IB "$here/relink.py" "$@"
