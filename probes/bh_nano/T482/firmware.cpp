// SPDX-License-Identifier: Apache-2.0
#include "nano_device.hpp"
#include "brisc_bh_gsq.inc"
static_assert(sizeof(brisc_bh_gsq_bin) >= 32 && sizeof(brisc_bh_gsq_bin) <= BH_CTRL_BASE);
namespace nano {
void load_embedded(bh_gsq::BlackholeDevice &d) {
    d.load_firmware(brisc_bh_gsq_bin, sizeof(brisc_bh_gsq_bin));
}
}
