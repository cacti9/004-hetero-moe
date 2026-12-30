// Included in the private T407 transport TU only. Test the start of the pool,
// not reserved low DRAM. Distinct simultaneous lines catch channel aliases.
void BlackholeDevice::test_bar4() {
    static_assert(BH_DRAM_CHANNELS == 8);
    constexpr uint64_t base = 320ull << 20;
    alignas(64) uint32_t pattern[8][16];
    for (uint32_t mask : {0u, ~0u}) {
        for (unsigned c=0; c<8; ++c) {
            for (unsigned i=0; i<16; ++i)
                pattern[c][i] = mask ^ 0xd43769a1u ^ (0x9e3779b9u*(1+c*16+i));
            write_dram(c, base, pattern[c], 64);
        }
        (void)impl_->bar0_rd32(0x1fd00000u+0x4044u); // drain posted writes
        for (unsigned c=0; c<8; ++c) {
            for (unsigned i=0; i<16; ++i) {
                tenstorrent_noc_read r{};
                r.argsz=sizeof(r); r.x=kDramX[c]; r.y=kDramY[c]; r.width=4; r.addr=base+4*i;
                const auto where=" channel="+std::to_string(c)+" word="+std::to_string(i);
                if (::ioctl(impl_->fd,TENSTORRENT_IOCTL_NOC_READ,&r)!=0)
                    throw std::runtime_error("NOC_READ"+where);
                fence_before_mmio_read();
                auto actual=*reinterpret_cast<volatile uint32_t*>(impl_->map4 + c*kBar4WindowBytes + base + i*4);
                fence_after_mmio_read();
                if (r.value!=pattern[c][i] || actual!=pattern[c][i])
                    throw std::runtime_error("BAR4 mismatch"+where+" expected="+hex32(pattern[c][i])+
                                             " noc="+hex32(r.value)+" mapped="+hex32(actual));
            }
        }
    }
}
