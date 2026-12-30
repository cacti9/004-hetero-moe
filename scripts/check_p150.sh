#!/bin/bash
# Active test, not a passive status query. Never resets PCI devices.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
exec /usr/bin/python3 -IB "$here/p150_canary.py" "$@"
