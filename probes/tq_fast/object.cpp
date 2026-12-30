#include "fast.hpp"
extern "C" void tile(const uint8_t* in, uint32_t* out) {
    tq_fast::tile<SHIFTED,TAGGED>(in,out);
}
