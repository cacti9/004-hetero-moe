#include "callsite.hpp"
#include <bit>
#include <cmath>
#include <cstdint>
#include <iostream>

using Page=std::array<uint8_t,576>;
using Matrix=std::vector<Page>;
using Panel=std::array<float,256>;
enum class Fault { good,xy,faces,exponent,nibbles,flag,grid,wrap,wave };

// Physical bytes from synthetic signed fields. Paired pages encode a common
// logical matrix in KN and NK, with fixed step within each 16x16 quadrant.
Page make_page(unsigned tag,bool paired,bool nk){
    Page p{};
    for(unsigned f=0;f<4;++f) for(unsigned y=0;y<16;++y){
        unsigned q=paired && nk ? (f%2)*2+f/2 : f;
        unsigned row=16*f+y;
        p[row]=paired ? 118+q : 80+row;
        for(unsigned x=0;x<16;++x){
            unsigned i=paired&&nk?x:y, j=paired&&nk?y:x;
            unsigned hash=tag*97+q*19+i*23+j*11+i*j*7;
            unsigned mag=1+hash%7;
            unsigned code=mag | (((hash/7+i+j*3)%2)<<3);
            p[64+row*8+x/2]|=code<<(4*(x%2));
        }
    }
    return p;
}

// Direct coordinate decoder. No address-mod replay or register views.
float physical(const Page& p,unsigned row,unsigned col){
    auto h=(row/16*2+col/16)*16+row%16;
    auto code=(p[64+h*8+(col%16)/2]>>(4*(col%2)))&15;
    need(code!=8 && p[h]!=255 && (p[h] || !code));
    int mag=code&7;
    return std::ldexp(float(code<8?mag:-mag),int(p[h])-129);
}
Panel direct(const Matrix& w,unsigned nt,unsigned u,unsigned k0,unsigned rows,bool nk){
    Panel out{};
    for(unsigned r=0;r<rows;++r) for(unsigned c=0;c<32;++c){
        unsigned k=k0+r;
        auto& p=w.at(k/32*nt+u);
        out[r*32+c]=nk?physical(p,c,k%32):physical(p,k%32,c);
    }
    return out;
}

// Hypothesis under test: exponent stays attached to the original physical
// face row. Read 32-bit payload words into SrcA slots, then replay M8 mods.
Panel replay(const Page& p,unsigned start,unsigned rows,bool transpose,Fault fault){
    if(fault==Fault::flag) transpose=!transpose;
    bool xy=transpose && fault!=Fault::xy, swap=transpose && fault!=Fault::faces;
    float a[64][16]{},b[32][16]{},dst[32][16]{};
    for(unsigned w=0;w<128;++w){
        uint32_t word=0;
        for(unsigned byte=0;byte<4;++byte) word|=uint32_t(p[64+4*w+byte])<<(8*byte);
        for(unsigned l=0;l<8;++l){
            unsigned code=(word>>(4*(fault==Fault::nibbles?(l^1):l)))&15;
            unsigned f=w/32,y=(w/2)%16,x=(w%2)*8+l;
            unsigned e=w/2;
            if(fault==Fault::exponent) e=(f%2*2+f/2)*16+x;
            int val=code>=8?8-int(code):int(code);
            need(code!=8 && p[e]<255 && (p[e] || !val));
            if(val) a[f*16+(xy?x:y)][xy?y:x]=float(val)*std::exp2(float(int(p[e])-129));
        }
    }
    // Two compact 8x16 activation faces land in separate 16-row slots.
    for(unsigned r=0;r<rows;++r) b[((start+r)/16)*16+r][(start+r)%16]=1;
    unsigned sa=0,sb=0,d=0;
    for(unsigned mod:{2,4,2,5}){
        need(sa<=48 && sb<=16 && d<=16);
        for(unsigned r=0;r<8;++r) for(unsigned n=0;n<16;++n)
            for(unsigned j=0;j<16;++j) dst[d+r][n]+=b[sb+r][j]*a[sa+j][n];
        if(mod==2){sa+=swap?32:16; d+=16;}
        if(mod==4){sa=swap?16:sa+16; sb+=16; d=0;}
        if(mod==5) sa=sb=d=0;
    }
    Panel out{};
    for(unsigned r=0;r<8;++r) for(unsigned n=0;n<32;++n){
        float v=dst[(n/16)*16+r][n%16];
        need(std::isfinite(v) && !(std::bit_cast<uint32_t>(v)&65535) && (r<rows || v==0));
        out[r*32+n]=v;
    }
    return out;
}

struct Counts {unsigned owners=0,tiles=0,panels=0,nonzero=0,asymmetric=0;};
struct Difference {unsigned t,u,panel,rows;};
// Full shape; impulses select exactly one K tile per M8 panel. All other
// tiles' zero products are elided. Read/consume traces still cover every tile.
void check(unsigned role,bool paired,Fault fault,Counts& counts){
    unsigned kt=role==3?72:160,nt=role==3?160:72,split=role==3?110:36;
    Matrix w(kt*nt),other(kt*nt);
    unsigned tag=role*16;
    for(unsigned t:{0u,7u,8u,kt-1}) for(unsigned u:{0u,split-1,split,nt-1}){
        w[t*nt+u]=make_page(++tag,paired,false);
        if(paired) other[t*nt+u]=make_page(tag,true,true);
    }
    for(unsigned chain=0;chain<2;++chain) for(unsigned nk:{0u,1u}){
        const auto& data=paired&&nk?other:w;
        auto stages=factory(nk);
        need(stages.size()==5 && stages[2].compute.empty() && stages[2].reader_suffix.empty());
        unsigned owner=0;
        for(auto& s:stages) if(s.role==role){
            need(s.kt==kt && s.nt==nt && s.base==owner && s.count==(role==3?(owner?50:110):72));
            for(unsigned local=0;local<s.count;++local,++owner){
                unsigned u=s.base+local;
                Reader reader{0,nt,u,0,{}};
                gate_overlap::produce<2>(reader,kt,nt,u);
                need(reader.state==0 && reader.t==kt);
                Trace trace{0,0,9,reader.pages,{}};
                if(kt==72) trace.dispatch<72>(s); else trace.dispatch<160>(s);
                need(trace.flag==nk);
                ++counts.owners; counts.tiles+=trace.t;
                for(unsigned t:{0u,7u,8u,kt-1}){
                    unsigned page=trace.consumed.at(t);
                    if(nk && fault==Fault::grid) page=u*kt+t;
                    if(nk && fault==Fault::wrap && t==8) page=trace.consumed.at(0);
                    if(nk && fault==Fault::wave && s.base) page-=s.base;
                    for(unsigned panel:{0u,8u,16u,24u}) for(unsigned rows:{8u,1u,2u,4u}){
                        auto got=replay(data.at(page),panel,rows,trace.flag,nk?fault:Fault::good);
                        auto expected=direct(data,nt,u,t*32+panel,rows,nk);
                        if(got!=expected) throw Difference{t,u,panel,rows};
                        if(nk){
                            auto kn=direct(w,nt,u,t*32+panel,rows,false);
                            if(paired) need(got==kn);
                            else counts.asymmetric+=got!=kn;
                        }
                        ++counts.panels; counts.nonzero+=got!=Panel{};
                    }
                }
            }
        }
        need(owner==nt);
    }
}

template<class F> void reject(F fn){
    try{fn();}catch(const std::runtime_error&){return;}
    throw std::runtime_error("negative survived");
}
int main(){
    for(bool paired:{false,true}){
        Counts c;
        for(unsigned role:{0,1,3}) check(role,paired,Fault::good,c);
        need(c.owners==1216 && c.tiles==138240 && c.panels==77824 && c.nonzero==3072);
        need(c.asymmetric==(paired?0:1536));
        std::cout<<(paired?"paired":"same bytes")<<" owners="<<c.owners<<" tiles="<<c.tiles
                 <<" panels="<<c.panels<<" nonzero="<<c.nonzero<<" different="<<c.asymmetric<<'\n';
    }
    for(auto fault:{Fault::xy,Fault::faces,Fault::exponent,Fault::nibbles,Fault::flag,Fault::grid,Fault::wrap,Fault::wave}){
        try {Counts c; check(3,false,fault,c);}
        catch(const Difference& diff){
            constexpr const char* names[]={"good","xy","face","exponent","nibbles","flag","grid","wrap","wave"};
            std::cout<<names[unsigned(fault)]<<" output differs at t="<<diff.t<<" u="<<diff.u
                     <<" start="<<diff.panel<<" rows="<<diff.rows<<'\n';
            continue;
        }
        throw std::runtime_error("negative output matched");
    }
    reject([]{factory(2);});
    for(auto args:{Args{72,2},Args{72,2,2},Args{72,2,1,0}}){
        auto s=factory(1)[3]; s.compute=args;
        Args pages(72); Trace trace{0,0,9,pages,{}};
        reject([&]{trace.dispatch<72>(s);});
    }
    std::cout<<"8 data-path and 4 argument negatives rejected\n";
}
