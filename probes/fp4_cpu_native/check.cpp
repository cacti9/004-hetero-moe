#include "basalt/kernels/cpu/native_expert.hpp"
#include "basalt/kernels/cpu/expert_layout.hpp"
#include "basalt/kernels/cpu/swiglu.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
using namespace basalt::kernels::cpu;
using byte=uint8_t;
constexpr int K=5120,H=2304,P=6266880,R=96;
static_assert(GGML_TYPE_MXFP4==39 && GGML_TYPE_Q8_0==8);
void need(bool ok,const char* msg){if(!ok){fprintf(stderr,"FAIL %s\n",msg);exit(1);}}

// Only instrument the cross-object dispatch edges. Forward every argument unchanged.
int isa,gu,down;
#define EDGE(id,role,symbol,params,args) \
 extern "C" void real##role##id params asm("__real_" symbol); \
 extern "C" void wrap##role##id params asm("__wrap_" symbol); \
 extern "C" void wrap##role##id params {need(isa==id,"ISA"); ++role; real##role##id args;}
#define EDGES(id) \
 EDGE(id,gu,"_ZN6basalt7kernels3cpu17mxfp4_" #id "_gu_rowsEPKhmmiRKNS1_6SwiGluEPKPKviPKPfii", \
 (const byte*w,size_t s,size_t u,int n,const SwiGlu& g,const void*const*x,int m,float*const*y,int a,int b),(w,s,u,n,g,x,m,y,a,b)) \
 EDGE(id,down,"_ZN6basalt7kernels3cpu19mxfp4_" #id "_down_rowsEPKhmiPKPKviPKPfii", \
 (const byte*w,size_t s,int n,const void*const*x,int m,float*const*y,int a,int b),(w,s,n,x,m,y,a,b))
EDGES(256)
EDGES(512)

template<class T> auto readn(size_t n){
    std::vector<T> v(n); need(fread(v.data(),sizeof(T),n,stdin)==n,"short stream");return v;
}
struct Block{_Float16 d; int8_t q[32];};
static_assert(sizeof(Block)==34);
void quant(const float*x,int n,Block*b){
    for(int k=0;k<n;k+=32,++b){
        float peak=0;
        for(int j=0;j<32;j++) peak=std::max(peak,std::abs(x[k+j]));
        float inv=peak?127.f/peak:0;
        b->d=_Float16(peak/127.f);
        for(int j=0;j<32;j++) b->q[j]=int8_t(std::nearbyint(x[k+j]*inv));
    }
}
// Official FP32 weights are dyadics: each four-product sum here is exact.
// Split even/odd blocks and fold in the x86 ggml order, not scalar K order.
float oracle(const float*w,const Block*x,int n){
    float s[16]={};
    for(int b=0;b<n/32;b++,w+=32){
        for(int j=0;j<8;j++){
            float v=0;
            for(int i=4*j;i<4*j+4;i++) v+=w[i]*x[b].q[i];
            float& a=s[(b%2)*8+j]; a=std::fma(v,float(x[b].d),a);
        }
    }
    for(int d=8;d;d/=2) for(int j=0;j<d;j++) s[j]+=s[j+d];
    return s[0];
}
struct Metric{
    double e=0,n=0;
    void add(float a,float b){need(std::isfinite(a)&&std::isfinite(b),"nonfinite");double d=double(a)-b;e+=d*d;n+=double(b)*b;}
    double pct()const{need(n>0,"empty");return 100*sqrt(e/n);}
};
bool geometry(const NativeFmt& f){
    return f.gu_type==39&&f.up_type==39&&f.d_type==39&&f.gu_act==8&&f.d_act==8&&
        f.n_embd==K&&f.n_ff==H&&f.n_ffk==H&&f.gu_row==2720&&f.up_row==2720&&f.d_row==1224&&
        f.up_off==P&&f.down_off==2*P&&f.bytes==3*P&&!f.tail&&f.act_bytes==5440&&f.h_bytes==2448&&
        f.swiglu_limit==10&&!f.gelu&&!f.gate_softcap&&!f.up_softcap&&!f.down_sectors&&!f.sparse_down&&!f.relu2_cap;
}
bool paths(int calls){return gu==calls&&down==calls;}
int main(){
    need(cpu_avx2_ok(),"requires AVX2/FMA/F16C");isa=cpu_avx512_novbmi_ok()?512:256;
    NativeFmt f{},bad{};std::string err;
    need(native_fmt(39,39,K,H,f,err,10)&&geometry(f),"format");
    const auto*t=ggml_get_type_traits_cpu(GGML_TYPE_MXFP4);
    need(t&&t->vec_dot&&t->vec_dot_type==8&&t->nrows==1&&t==(cpu_avx512_ok()?ggml_get_type_traits_cpu_avx512:ggml_get_type_traits_cpu_avx2)(GGML_TYPE_MXFP4),"dot traits");
    printf("dot=%s row-path=%d avxvnni=%d\n",cpu_avx512_ok()?"avx512":"avx2",isa,cpu_avxvnni_ok());
    need(!native_fmt(39,39,K-1,H,bad,err,10),"partial block");
    need(native_fmt(39,8,K,H,bad,err,10)&&!geometry(bad),"wrong down type");
    bad=f;bad.gu_act=GGML_TYPE_Q8_1;need(!geometry(bad),"Q8_1");
    bad=f;bad.tail=16;need(!geometry(bad),"tail");
    auto blob=readn<byte>(3*P);auto W=readn<float>(3*K*H);
    auto x=readn<float>(R*K),G=readn<float>(R*H),U=readn<float>(R*H),F=readn<float>(R*H),Y=readn<float>(R*K);
    need(getchar()==EOF&&!ferror(stdin),"extra stream");
    int dots=0,calls=0;
    auto dot=[&](const byte*w,const void*a,int k){float v=NAN;t->vec_dot(k,&v,0,w,0,a,0,1);return v;};
    auto exact=[&](float a,float b,const char* stage){need(std::isfinite(a)&&std::bit_cast<uint32_t>(a)==std::bit_cast<uint32_t>(b),stage);};
    std::array<float,K> tie={127,-127,.5f,-.5f,1.5f,-2.5f};
    Block tq[K/32],tr[K/32];native_quant_act(f,tie.data(),tq);quant(tie.data(),K,tr);
    need(!memcmp(tq,tr,sizeof tq)&&!tq[0].q[2]&&!tq[0].q[3]&&tq[0].q[4]==2&&tq[0].q[5]==-2,"ties and zero");
    quant(x.data(),K,tr);
    float want=oracle(W.data(),tr,K);exact(dot(blob.data(),tr,K),want,"first dot");
    auto row=std::vector<byte>(blob.begin(),blob.begin()+2720);
    for(int i=0;i<2720;i+=17) ++row[i];
    float wrong=dot(row.data(),tr,K);need(wrong!=want&&wrong==2*want,"scale fault");
    for(int i=0;i<2720;i++) if(i%17) row[i]=byte((blob[i]<<4)|(blob[i]>>4));else row[i]=blob[i];
    need(dot(row.data(),tr,K)!=want,"nibble fault");
    // Exercise real generic fallback using a legal odd-block width, never the fixture format.
    NativeFmt small{};need(native_fmt(39,39,32,32,small,err,10),"small");
    float tmp[32];float* dst=tmp;const void* src=tr;
    std::vector<byte> smallblob(3*32*17,0);std::copy_n(blob.data(),smallblob.size(),smallblob.data());
    native_gu_rows(small,smallblob.data(),&src,1,&dst,0,32);
    native_down_rows(small,smallblob.data(),&src,1,&dst,0,32);
    need(paths(0)&&!paths(1)&&std::isfinite(tmp[0]),"fallback not rejected");
    printf("negative gates PASS: partial, wrong type, Q8_1, tail, double scale, nibble swap, real fallback; ties/zero PASS\n");
    int start=0;
    for(int band=0;band<3;band++){
        Metric gerr,uerr,herr,yerr;int hi=0,pos=0,neg=0,low=0;
        for(int m:{1,3,8,8,8,3,1}){
            Block aq[8][K/32],hq[8][H/32],ar[8][K/32],hr[H/32];
            const void* a[8];const void* b[8];float h[8][H],y[8][K],*hp[8],*yp[8];
            for(int i=0;i<m;i++){
                const float* v=x.data()+(start+i)*K;
                native_quant_act(f,v,aq[i]);quant(v,K,ar[i]);need(!memcmp(aq[i],ar[i],5440),"input quant");
                a[i]=aq[i];b[i]=hq[i];hp[i]=h[i];yp[i]=y[i];
                std::fill_n(h[i],H,NAN);std::fill_n(y[i],K,NAN);
            }
            native_gu_rows(f,blob.data(),a,m,hp,0,H);
            for(int i=0;i<m;i++) native_quant_h(f,h[i],hq[i]);
            native_down_rows(f,blob.data(),b,m,yp,0,K);need(paths(++calls),"unexpected fallback");
            for(int i=0;i<m;i++,start++){
                auto project=[&](int plane,int j,int n,const Block*r){
                    float v=oracle(W.data()+plane*H*K+j*n,r,n);
                    float z=dot(blob.data()+plane*P+j*(n/32)*17,plane==2?b[i]:a[i],n);
                    exact(z,v,"ggml dot");dots++;return v;
                };
                float ref[H];
                for(int j=0;j<H;j++){
                    float g=project(0,j,K,ar[i]),u=project(1,j,K,ar[i]);
                    hi+=g>10;low+=g< -10;pos+=u>10;neg+=u< -10;
                    gerr.add(g,G[start*H+j]);uerr.add(u,U[start*H+j]);
                    g=std::min(10.f,g);ref[j]=g/(1.f+std::exp(-g))*std::clamp(u,-10.f,10.f);
                    exact(h[i][j],ref[j],"SwiGLU");herr.add(h[i][j],F[start*H+j]);
                }
                quant(ref,H,hr);need(!memcmp(hr,hq[i],2448),"hidden quant");
                for(int j=0;j<K;j++){
                    exact(y[i][j],project(2,j,H,hr),"down");yerr.add(y[i][j],Y[start*K+j]);
                }
            }
        }
        need(band==2?(hi&&low&&pos&&neg):!(hi||pos||neg),"saturation coverage");
        printf("RMS %.2f gate+/gate-/up+/up- %d/%d/%d/%d relative L2 pct G U H Y %.7f %.7f %.7f %.7f\n",std::array{.25,1.,4.}[band],hi,low,pos,neg,gerr.pct(),uerr.pct(),herr.pct(),yerr.pct());
    }
    need(start==R&&dots==R*(K+2*H)&&paths(21),"coverage");
    printf("PASS rows=%d M=1,3,8 gu=%d down=%d dots=%d Q8_bytes=%d hidden=%d output=%d\n",start,gu,down,dots,R*(5440+2448),R*H,R*K);
}
