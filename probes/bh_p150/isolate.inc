// T380 only, included within the transport constructor after tile discovery.
// No DMA buffer, no outbound mapping. KMD blackhole.c reads this BAR0 register.
if (dma_enabled) throw std::runtime_error("T380: DMA forbidden");
const auto noc_id = impl_->bar0_rd32(0x1fd00000u+0x4044u);
const auto active_x = noc_id & 63u;
auto translated_y = [&](uint32_t y) { return (reg(0x130u + (y / 6u) * 4u) >> ((y % 6u) * 5u)) & 31u; };
std::fprintf(stderr,"TRANSPORT id=%u noc_id=%#x active_x=%u translated_19_24=%u,%u iova=none dma=0\n",
             id_,noc_id,active_x,translated_x(19),translated_y(24));
if (active_x!=2 && active_x!=11) throw std::runtime_error("bad KMD PCIe X");
if (id_==0) return;
// Verify the mapping targets DRAM before touching any BAR4 window.
constexpr uint32_t row[]={0,2,9,5};
for (unsigned c=0;c<8;c++) {
    const unsigned x=translated_x(kDramX[c]), y=translated_y(kDramY[c]);
    std::fprintf(stderr,"DRAM ch=%u translated=%u,%u physical=%u,%u\n",c,kDramX[c],kDramY[c],x,y);
    if (x!=(c<4 ? 0u:9u) || y!=row[c%4]) throw std::runtime_error("unexpected DRAM translation");
}
// Same offset in all windows, distinct simultaneous sentinels to detect aliasing.
constexpr uint64_t base=320ull<<20;
alignas(64) uint32_t pattern[8][16];
for (unsigned c=0;c<8;c++) {
    for (unsigned i=0;i<16;i++) pattern[c][i]=0x9e3779b9u*(1+c*16+i)^0xd43769a1u;
    write_dram(c,base,pattern[c],64);
}
(void)impl_->bar0_rd32(0x1fd00000u+0x4044u);
for (unsigned c=0;c<8;c++) {
    for (unsigned i=0;i<16;i++) {
        tenstorrent_noc_read r{};
        r.argsz=sizeof(r); r.x=kDramX[c]; r.y=kDramY[c]; r.width=4; r.addr=base+4*i;
        if (::ioctl(impl_->fd,TENSTORRENT_IOCTL_NOC_READ,&r)!=0) throw std::runtime_error(std::strerror(errno));
        if (r.value!=pattern[c][i]) {
            std::fprintf(stderr,"READBACK mismatch ch=%u word=%u expected=%08x actual=%08llx\n",c,i,pattern[c][i],(unsigned long long)r.value);
            throw std::runtime_error("BAR4 mismatch: keep quarantined");
        }
    }
    std::fprintf(stderr,"READBACK ch=%u bytes=64 OK\n",c);
}
