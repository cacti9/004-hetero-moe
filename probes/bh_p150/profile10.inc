// Only in the T404 BAR4 profile ELF, inside BlackholeDevice::write_dram after bounds checks.
    auto* dst=impl_->map4+uint64_t(channel)*kBar4WindowBytes+offset;
    if(bytes%64 || offset%64 || bytes==0) throw std::runtime_error("chunk alignment");
    const auto* in=static_cast<const uint8_t*>(src);
    if(profile_kind==2) {
        for(size_t i=0;i<bytes;i+=32) _mm256_stream_si256((__m256i*)(dst+i),_mm256_loadu_si256((const __m256i*)(in+i)));
    } else if(profile_kind==3) {
        for(size_t i=0;i<bytes;i+=64) _mm512_stream_si512((__m512i*)(dst+i),_mm512_loadu_si512(in+i));
    } else std::memcpy(dst,src,bytes);
    fence_after_mmio_write();
    // Independent KMD reads, first, middle and last word, including the posted-write tail.
    if(profile_kind>=1 || profile_kind==-1) {
        for(size_t i:{size_t(0),bytes/2,bytes-4}) {
            tenstorrent_noc_read r{};
            r.argsz=sizeof(r); r.x=kDramX[channel]; r.y=kDramY[channel]; r.width=4; r.addr=offset+i;
            uint32_t word; std::memcpy(&word,in+i,4);
            if(::ioctl(impl_->fd,TENSTORRENT_IOCTL_NOC_READ,&r)!=0 || r.value!=word) throw std::runtime_error("BAR4 readback");
        }
    }
