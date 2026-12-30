// Standalone matched T=1 diagnostic. Device entry requires a separate authorized supervisor.
#include "diag19.hpp"
#include "quarter.hpp"
#include "serial9.hpp"
#include "brisc_bh_gsq.inc"
#include <fstream>
#include <iostream>
#include <set>
using namespace bh_gsq;
using diag19::K;
using diag19::Capture;
static void check(bool ok){ if(!ok) throw std::runtime_error("replay19 contract"); }
static void validate(const Capture& a){
    check(a.magic==Capture{}.magic && a.count>0 && a.count<=6 && a.layer<40 && a.seq>0);
    std::set<int> seen;
    for(unsigned i=0;i<a.count;++i) check(a.ids[i]>=0 && a.ids[i]<384 && seen.insert(a.ids[i]).second && std::isfinite(a.weights[i]) && a.weights[i]>=0);
    for(float x:a.input) check(std::isfinite(x) && !diag19::nonfinite(f32_to_bf16(x)));
}
static std::vector<uint16_t> run(unsigned card,const Capture& a,const std::string& dir){
    constexpr size_t gu=288*bh_strip_bytes(BH_FMT_BFP4,K), dn=320*bh_strip_bytes(BH_FMT_BFP4,2304);
    static_assert(gu+dn==19906560);
    std::ifstream ids(dir+"/ids.bin",std::ios::binary),bank(dir+"/bank.bin",std::ios::binary);
    std::array<int32_t,75> names{};
    check(bool(ids.seekg(a.layer*300).read(reinterpret_cast<char*>(names.data()),300)));
    std::vector<uint8_t> g(gu),d(dn);std::vector<uint16_t> x(K),y(K);
    std::transform(a.input,a.input+K,x.begin(),f32_to_bf16);
    BlackholeDevice dev(card,true);
    dev.load_firmware(brisc_bh_gsq_bin,sizeof(brisc_bh_gsq_bin));
    try {
        dev.check_workers();check(dev.usable_tiles()==120);
        auto pool=dev.init_expert_pool(0,1,576,K,BH_FMT_BFP4,320ull<<20,BH_DRAM_CHANNEL_BYTES);
        check(pool.ksplit_gu && pool.slot_stride==622080 && pool.max_slots>=6000);
        std::vector<BhMoeExpertEntry> entries;
        for(unsigned i=0;i<a.count;++i){
            unsigned r=std::find(names.begin(),names.end(),a.ids[i])-names.begin();check(r<75);
            check(bool(bank.seekg((a.layer*75+r)*(gu+dn)).read(reinterpret_cast<char*>(g.data()),gu).read(reinterpret_cast<char*>(d.data()),dn)));
            unsigned slot=(a.layer/2)*75+r;
            p150::write_quarters(dev,pool,slot,g,d);
            for(unsigned q=0;q<4;++q){
                BhMoeExpertEntry e{};e.run_dn=1;e.n_tok=1;e.weight[0]=a.weights[i];
                e.dram_delta_dn=e.dram_delta_gu=(4*slot+q)*pool.slot_stride;entries.push_back(e);
            }
        }
        dev.exec_moe_layer_bf16(x.data(),1,K,entries.data(),entries.size(),y.data(),K,10.f);
        dev.check_workers();
    } catch(...) {dev.park();throw;}
    dev.park();check(seq19==1);
    std::cerr<<"BH19 parked card="<<card<<" seq="<<seq19<<" bad="<<std::count_if(y.begin(),y.end(),diag19::nonfinite)<<" captured_eq="<<std::equal(y.begin(),y.end(),a.output)<<'\n';
    return y;
}
int main(int argc,char** argv) try {
    check(argc>=2);
    if(std::string(argv[1])=="--cpu-test") {
        Capture a;a.count=2;a.layer=1;a.seq=1;a.ids[0]=7;a.ids[1]=19;a.weights[0]=.25f;a.weights[1]=.125f;validate(a);
        a.ids[0]=19;try {validate(a);return 2;}catch(const std::runtime_error&){}
        std::cout<<"PASS CPU replay record\n";return 0;
    }
    check(argc==4 && std::string(argv[1])=="--guarded");
    std::ifstream cg("/proc/self/cgroup");std::string row;std::getline(cg,row);
    check(row.ends_with("/p150-replay440.service") && std::getenv("BH19_REPLAY") && !std::filesystem::exists(DIR19 "/closed.json"));
    std::ifstream gate(DIR19 "/replay.permit");std::string approval;long until=0;
    check(bool(gate>>approval>>until) && approval.size()==36 && approval==std::getenv("BH19_REPLAY") && until>time(nullptr)+120 && until<time(nullptr)+3600);
    check(p150_serial::requested()==std::vector<std::string>{p150_serial::A,p150_serial::B});
    std::ifstream f(argv[2],std::ios::binary);Capture a;check(bool(f.read(reinterpret_cast<char*>(&a),sizeof(a))) && f.peek()==EOF);validate(a);
    auto b=run(1,a,argv[3]);auto first=run(0,a,argv[3]);
    check(first==b && std::none_of(b.begin(),b.end(),diag19::nonfinite));return 0;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
