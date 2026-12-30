#!/bin/bash
# STQ only: explicit --mode stq225-dual (active canary) or stq225-stock.
# Foreground only. Pass SIGINT/SIGTERM to this PID; never signal a device worker.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
exec /usr/bin/python3 -IB "$here/p150_service.py" "$@"
