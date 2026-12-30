// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "../T481/bh/src/bh_gsq_device.h"

namespace nano {
// Device index is the logical serial slot (A=0, B=1). Caller serializes use,
// uploads bank separately, and calls check_workers(), park() at shutdown.
void init(bh_gsq::BlackholeDevice &device);
// All arrays row-major. 1..32 rows. For synthetic tests only, routes after
// the final active route of a row may be padded with (-1, 0). No aliasing.
void run(bh_gsq::BlackholeDevice &device, unsigned ordinal, unsigned rows,
         const uint16_t *x_bf16, const int32_t *expert_ids,
         const float *weights, float *y);
}
