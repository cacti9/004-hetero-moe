#pragma once
#include <openssl/evp.h>
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace expert {
namespace fs = std::filesystem;
using Bytes = std::vector<uint8_t>;
using Words = std::vector<uint32_t>;
using Bf16 = std::vector<uint16_t>;
constexpr unsigned tile = 32, elems = tile * tile, tile_words = elems / 2;
constexpr unsigned model = 5120, inner = 2304, bits=4;
static_assert(bits==4 || bits==8);
constexpr unsigned bfp_page = bits==4?576:1088, sign_bit=1u<<(bits-1);
constexpr unsigned k_tiles = model / tile, n_tiles = inner / tile;
constexpr unsigned gx = 11, gy = 10, cores = gx * gy;

inline void need(bool condition, std::string_view msg) {
    if (!condition) throw std::runtime_error(std::string(msg));
}
struct Pin { std::string_view name; size_t bytes; std::string_view digest; };
inline constexpr Pin pins[] = {
#include "pins.inc"
};
inline std::string sha256(const Bytes& bytes) {
    std::array<unsigned char, 32> digest{};
    unsigned len = 0;
    need(EVP_Digest(bytes.data(), bytes.size(), digest.data(), &len, EVP_sha256(), nullptr) == 1 &&
             len == digest.size(), "SHA-256 calculation failed");
    constexpr char hex[] = "0123456789abcdef";
    std::string result;
    for (auto byte : digest) { result += hex[byte >> 4]; result += hex[byte & 15]; }
    return result;
}
inline Bytes verified(const fs::path& dir, std::string_view name, size_t size = 0) {
    auto pin = std::find_if(std::begin(pins), std::end(pins), [&](auto& p) { return p.name == name; });
    need(pin != std::end(pins) && (size == 0 || size == pin->bytes), "unrecognized pin or wrong contract size");
    const auto path = dir / name;
    need(fs::is_regular_file(path), "missing or nonregular file: " + path.string());
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    need(file && file.tellg() == std::streamoff(pin->bytes), "wrong file size: " + path.string());
    Bytes bytes(pin->bytes);
    file.seekg(0);
    need(bool(file.read(reinterpret_cast<char*>(bytes.data()), bytes.size())) &&
             file.peek() == std::char_traits<char>::eof() && !file.bad(), "could not read exact file: " + path.string());
    need(sha256(bytes) == pin->digest, "SHA-256 mismatch: " + path.string());
    return bytes;
}

static_assert(std::endian::native==std::endian::little && bfp_page==576);
constexpr unsigned words_per_m8=128;
constexpr unsigned poison_word=0x7fc07fc0u;
// Five active panels, then one all-zero handoff check. Single B upload.
struct Panel {unsigned t,j;};
constexpr Panel panels[]={{7,24},{8,0},{8,8},{8,16},{8,24}};
constexpr unsigned code(unsigned t,unsigned u,unsigned h,unsigned x){
    unsigned f=h/16,y=h%16;
    unsigned hash=(t-7)*97+f*19+y*23+x*11+y*x*7;
    unsigned sign=((hash/7+y+3*x)&1)^((u>>(x%7))&1);
    // Magnitudes 4..7 occupy one binade: different exponents cannot alias.
    return 4+hash%4+sign*8;
}
constexpr unsigned exponent(unsigned t,unsigned h){return t==8?80+h:143-h;}
inline Words weights(){
    Words b(k_tiles*n_tiles*bfp_page/4);
    auto* bytes=reinterpret_cast<unsigned char*>(b.data());
    for(unsigned t:{7u,8u}) for(unsigned u=0;u<n_tiles;++u){
        auto* p=bytes+(t*n_tiles+u)*bfp_page;
        for(unsigned h=0;h<64;++h){
            p[h]=exponent(t,h);
            for(unsigned x=0;x<16;x+=2)
                p[64+h*8+x/2]=code(t,u,h,x)|(code(t,u,h,x+1)<<4);
        }
    }
    return b;
}
constexpr unsigned compact(unsigned tile_idx,unsigned row,unsigned col){
    return tile_idx*256+col/16*128+row*16+col%16;
}
inline Words impulse(Panel panel,bool blank){
    Words a(k_tiles*words_per_m8);
    if(!blank) for(unsigned r=0;r<8;++r){
        auto lane=compact(panel.t,r,panel.j+r);
        a.at(lane/2)|=0x3f80u<<(16*(lane%2));
    }
    return a;
}
// Golden reads the physical bytes, not the source formula or a simulated MOP.
inline uint16_t golden(const Words& b,Panel panel,unsigned u,unsigned r,unsigned c,bool nk){
    unsigned y=nk?c:panel.j+r, x=nk?panel.j+r:c;
    unsigned h=32*(y/16)+16*(x/16)+y%16;
    auto base=(panel.t*n_tiles+u)*144;
    auto e=(b.at(base+h/4)>>(8*(h%4)))&255;
    auto m=(b.at(base+16+2*h+(x%16)/8)>>(4*(x%8)))&15;
    need(e>=80 && e<=143 && (m&7),"invalid synthetic page");
    int mag=int(m&7);
    auto v=std::ldexp(float(m>=8?-mag:mag),int(e)-129);
    auto bits32=std::bit_cast<uint32_t>(v);
    need(std::isfinite(v) && v!=0 && (bits32&65535)==0,"not an exact normal BF16");
    return uint16_t(bits32>>16);
}
inline void check(const Words& raw,const Words& b,Panel panel,bool nk,bool blank){
    need(raw.size()==n_tiles*words_per_m8,"bad output length");
    unsigned discriminating=0;
    for(unsigned u=0;u<n_tiles;++u) for(unsigned r=0;r<8;++r) for(unsigned c=0;c<32;++c){
        auto lane=compact(u,r,c);
        auto got=uint16_t(raw.at(lane/2)>>(16*(lane%2)));
        uint16_t ref=blank?0:golden(b,panel,u,r,c,nk);
        if(!blank) discriminating+=ref!=golden(b,panel,u,r,c,!nk);
        if(blank?(got&0x7fff)!=0:got!=ref){
            std::cerr<<"FAIL t="<<panel.t<<" j="<<panel.j<<" transpose="<<nk<<" u="<<u<<" r="<<r
                     <<" c="<<c<<" got="<<got<<" expected="<<ref<<'\n';
            throw std::runtime_error("lane mismatch");
        }
    }
    need(blank || discriminating==72*8*31,"weak orientation witness");
    std::cout<<"lanes PASS count=18432 orientation="<<discriminating<<'\n';
}
// Every off-diagonal pair has different physical row exponents. For this
// generator, verify at compile time that mantissa scaling cannot mask that.
constexpr bool asymmetric(unsigned t){
    for(unsigned i=0;i<32;++i) for(unsigned j=0;j<32;++j){
        if(i==j) continue;
        unsigned a=i/16*32+j/16*16+i%16,b=j/16*32+i/16*16+j%16;
        int d=int(exponent(t,a))-int(exponent(t,b));
        if(d>2 || d<-2) continue;
        if((code(t,0,a,j%16)&7)<<std::max(d,0) == (code(t,0,b,i%16)&7)<<std::max(-d,0)) return false;
    }
    return true;
}
static_assert(asymmetric(7) && asymmetric(8));
} // namespace expert
