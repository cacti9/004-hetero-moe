#pragma once
#include "../iq_factor_preflight/verify.hpp"
#include <bit>
#include <limits>
#include <openssl/sha.h>

namespace binding {
using preflight::U;
using preflight::require;
using preflight::Words;
struct Span {
    U address,word_offset,words;
    bool operator==(const Span&) const = default;
};
struct Image {
    U handle,key,binary_ptr,slot,processor,text_address,text_bytes,packed_bytes;
    std::string full_name,cpu,packed;
    std::vector<Span> spans;
    bool operator==(const Image&) const = default;
};
using Images=std::vector<Image>;
using Records=std::array<preflight::Kernel,3>;

// Pinned x86 host, RISC-V LE, no byte swapping, padding or span metadata in the digest.
static_assert(std::endian::native==std::endian::little);
inline std::string digest(const Words& words) {
    unsigned char hash[SHA256_DIGEST_LENGTH];
    require(SHA256(reinterpret_cast<const unsigned char*>(words.data()),words.size()*4,hash)!=nullptr,"SHA256 failed");
    std::string result;
    for(auto c:hash) {
        constexpr char hex[]="0123456789abcdef";
        result+=hex[c>>4]; result+=hex[c&15];
    }
    return result;
}
// Same template instantiated with ll_api::memory and synthetic CPU memory.
template<class Memory>
void collect(const Memory& mem, Image& image) {
    require(mem.get_loading()==Memory::Loading::CONTIGUOUS_XIP,"unexpected loading");
    const auto& data=mem.data();
    require(!data.empty() && data.size()<=UINT32_MAX/4 && data.size()*4==mem.get_packed_size(),"packed size");
    require(image.text_bytes && image.text_bytes==mem.get_text_size() && image.text_bytes%4==0 &&
            image.text_bytes<=mem.get_packed_size(),"text size");
    image.text_address=mem.get_text_addr();
    require(image.text_address==0,"unexpected XIP base");
    image.packed_bytes=mem.get_packed_size();
    // tt_memory.cpp:86-107 merges all contiguous segments into a single span.
    require(mem.num_spans()==1,"unexpected XIP span count");
    Words ordered;
    mem.process_spans([&](Words::const_iterator it,U address,uint32_t count){
        require(image.spans.empty() && address==image.text_address && count && count<=data.size()-ordered.size() &&
                it==data.cbegin()+ordered.size(),"invalid span");
        image.spans.push_back({address,ordered.size(),count});
        ordered.insert(ordered.end(),it,it+count);
    });
    require(image.spans.size()==mem.num_spans() && ordered==data,"incomplete span coverage");
    image.packed=digest(ordered);
}

// Called only after T119 verification. Kernel lookup is on the actual moved program.
template<class Handles,class Lookup>
Images capture(const Records& records,U key,const Handles& handles,Lookup lookup) {
    Images images;
    std::set<U> unique_handles,unique_images;
    for(unsigned role=0;role<3;++role) {
        const auto& rec=records[role];
        const auto handle=handles[role];
        require(handle==rec.handle && unique_handles.insert(handle).second,"handle mismatch");
        const auto kernel=lookup(handle);
        require(kernel && reinterpret_cast<uintptr_t>(&*kernel)==rec.ptr && kernel->get_full_kernel_name()==rec.full_name,
                "kernel substitution");
        const auto& bins=kernel->binaries(key);
        require(bins.size()==(role==2?3u:1u) && bins.size()==rec.text.size() &&
                bins.size()==kernel->expected_num_binaries(),"binary count");
        for(unsigned j=0;j<bins.size();++j) {
            auto proc=kernel->get_kernel_processor_type(j);
            U ptr=reinterpret_cast<uintptr_t>(bins[j]);
            require(proc==(role==2?j:1-role) && ptr && unique_images.insert(ptr).second,"processor/image mismatch");
            std::string cpu=role==2?"trisc"+std::to_string(proc):(proc?"ncrisc":"brisc");
            Image image{handle,key,ptr,j,proc,0,rec.text[j],0,rec.full_name,cpu,{},{}};
            collect(*bins[j],image);
            images.push_back(std::move(image));
        }
    }
    return images;
}
inline void unchanged(const Images& original,const Images& current) {
    require(original.size()==5 && original==current,"image drift");
}
} // namespace binding
