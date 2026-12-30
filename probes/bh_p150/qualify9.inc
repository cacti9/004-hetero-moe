// T399. Appended to the T374 CPU proxy. The supervisor supplies one credit per dispatch.
#include <unistd.h>
#include "serial9.hpp"
namespace {
void credit(int command) {
    std::printf("CREDIT %d\n",command);
    std::fflush(stdout);
    char c=0;
    if(::read(0,&c,1)!=1 || c!='+') throw std::runtime_error("supervisor veto");
}
struct Case {
    std::vector<float> ref=std::vector<float>(T*K);
    std::vector<int32_t> ids=std::vector<int32_t>(T*R,-1);
    std::vector<float> w=std::vector<float>(T*R);
    bool built=false;
};
void qualification() {
    auto serials=p150_serial::requested();
    bool solo=serials.size()==1;
    const char *root=std::getenv("BH_BANK");
    if(!root || !std::getenv("BH_DIAG") || serials.back()!=p150_serial::B) throw std::runtime_error("qualification launcher required");
    using Peer=p150::BhP150Peer;
    std::ifstream bank(std::string(root)+"/bank.bin",std::ios::binary);
    std::mt19937 rng(374);
    std::vector<float> x(T*K);
    for(auto &v:x) v=float(int(rng()%4096)-2048)/2048;
    std::vector<Case> cases(40);
    credit(-1);
    Peer peer(root,2,solo?Peer::Mode::dma1:Peer::Mode::dual);
    int step=0;
    for(int pf=0;pf<2;pf++) {
        int rows=pf?512:T;
        std::vector<float> px(rows*K),pw(rows*R),out(rows*K);
        std::vector<int32_t> pi(rows*R);
        for(int i=0;i<rows;i++) std::copy_n(x.data()+i%T*K,K,px.data()+i*K);
        for(int iter=0;iter<(pf?20:128);iter++) for(int card=solo?1:0;card<2;card++) {
            int l=2*(iter%20)+card;
            Case &f=cases[l];
            if(!f.built) {
                for(int t=0;t<T;t++) for(int r=0;r<2;r++) if((t+1)&(1<<r)) {
                    int i=t*R+(t+3*r)%R;
                    f.ids[i]=peer.expert(l,r); f.w[i]=0.13f*(t+1+r);
                    auto single=proxy(bank,2*l+r,x.data()+t*K);
                    for(int j=0;j<K;j++) f.ref[t*K+j]+=f.w[i]*single[j];
                }
                f.built=true;
            }
            // Alternate coefficients across passes so a stale response cannot match the cached proxy.
            float scale=(iter/20)%2 ? 0.5f : 1.f;
            for(int t=0;t<rows;t++) {
                std::copy_n(f.ids.data()+t%T*R,R,pi.data()+t*R);
                for(int k=0;k<R;k++) pw[t*R+k]=scale*f.w[(t%T)*R+k];
            }
            credit(step++);
            if(peer.start(l,rows,px.data(),pi.data(),pw.data(),pf)!=rows) throw std::runtime_error("pair count");
            peer.finish(out.data());
            double worst=0;
            for(int t=0;t<rows;t++) {
                double err=0,norm=0;
                for(int j=0;j<K;j++) {
                    double v=scale*f.ref[(t%T)*K+j],diff=out[t*K+j]-v;
                    err+=diff*diff; norm+=v*v;
                }
                if(t%T==3 ? err!=0 : !(norm>0 && err<norm*0.02*0.02)) {
                    std::fprintf(stderr,"merge mismatch layer=%d t=%d rel_L2=%.9g\n",l,t,std::sqrt(err/norm));
                    throw std::runtime_error("merge mismatch");
                }
                if(norm) worst=std::max(worst,std::sqrt(err/norm));
            }
            std::fprintf(stderr,"OK layer=%d rows=%d rel_L2=%.12g\n",l,rows,worst);
        }
    }
    peer.close();
}
}
int main() {
    try { qualification();return 0; }
    catch(const std::exception &ex) { std::fprintf(stderr,"STOP %s\n",ex.what());return 1; }
}
