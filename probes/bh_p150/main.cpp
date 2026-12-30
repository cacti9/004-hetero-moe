// SPDX-License-Identifier: Apache-2.0
#include "bh_gsq_device.h"
#include "brisc_bh_gsq.inc"
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <fstream>
#include <future>
#include <stdexcept>
#include <string>
#include <unistd.h>
#include <sys/resource.h>
using Device=bh_gsq::BlackholeDevice;
void decode(Device&,unsigned,bool);
void prefill(Device&,unsigned);
void peer_test();
using Clock=std::chrono::steady_clock;
static long long number(const std::string &s) {
    long long v; if(!(std::ifstream(s)>>v)) throw std::runtime_error(s); return v;
}
static void boot(Device& d) {
    d.load_firmware(brisc_bh_gsq_bin,sizeof(brisc_bh_gsq_bin));
    d.check_workers();
    std::printf("BOOT id=%u ready=%zu aiclk=%lld\n",d.device_id(),d.usable_tiles(),number("/sys/class/tenstorrent/tenstorrent!"+std::to_string(d.device_id())+"/tt_aiclk"));
}
static void echo(Device& d, std::shared_future<void> start) {
    std::vector<unsigned char> src(BH_INPUT_BYTES),dst(BH_INPUT_BYTES);
    const auto id=d.device_id();
    for (unsigned j=0;j<src.size();j++) src[j]=(j*29u+(j>>8)*3+id*79)&255;
    start.wait();
    for(unsigned bytes: {64u,10240u,40960u,61440u,131072u}) {
        std::vector<double> us;
        for(unsigned i=0;i<210;i++) {
            for(unsigned j=0;j<bytes;j+=64) src[j]=static_cast<unsigned char>(src[j]+1);
            auto begin=Clock::now(); d.echo(src.data(),dst.data(),bytes);
            double dt=std::chrono::duration<double,std::micro>(Clock::now()-begin).count();
            if(!std::equal(src.begin(),src.begin()+bytes,dst.begin())) throw std::runtime_error("echo mismatch");
            if(i>=10) us.push_back(dt);
        }
        std::sort(us.begin(),us.end());
        std::printf("DMA_ECHO id=%u n=200 bytes_each_way=%u p50_us=%.3f p95_us=%.3f payload_GBs=%.4f\n",id,bytes,us[99],us[189],2*bytes/(1000*us[99]));
    }
}
static void work(const std::string& mode,unsigned fmt) {
    if(mode=="peer") return peer_test();
    Device a(0); boot(a);
    if(mode=="dual" || mode=="solo") {
        std::promise<void> release; auto ready=release.get_future().share();
        if(mode=="dual") {
            Device b(1); boot(b);
            auto other=std::async(std::launch::async,echo,std::ref(b),ready);
            release.set_value(); echo(a,ready); other.get();
            b.check_workers(); b.park();
        } else { release.set_value(); echo(a,ready); }
    } else if(mode=="decode" || mode=="quarter") decode(a,fmt,mode=="quarter");
    else prefill(a,fmt);
    a.check_workers(); a.park();
}
int main(int argc,char** argv) try {
    std::setvbuf(stdout,nullptr,_IOLBF,0);
    std::string cg; std::getline(std::ifstream("/proc/self/cgroup"),cg);
    if(!cg.starts_with("0::/") || !cg.ends_with("/p150-phase1.service")) throw std::runtime_error("use run.py");
    cg="/sys/fs/cgroup"+cg.substr(3);
    if(number(cg+"/memory.max")!=4ll*1024*1024*1024 || number(cg+"/memory.swap.max")!=0) throw std::runtime_error("bad cgroup limits");
    std::string mode=argc>1 ? argv[1] : "";
    unsigned fmt=argc==3 ? std::stoul(argv[2]) : 0;
    if(!((argc==2 && (mode=="solo" || mode=="dual" || mode=="peer")) || (argc==3 && mode=="quarter" && (fmt==7 || fmt==15)) || (argc==3 && (mode=="decode" || mode=="prefill") && (fmt==7 || fmt==15 || fmt==32 || fmt==33)))) throw std::runtime_error("bad mode");
    work(mode,fmt);
    if(number(cg+"/memory.swap.peak")) throw std::runtime_error("swap");
    std::ifstream events(cg+"/memory.events"); std::string k; unsigned v;
    while(events>>k>>v) if(v) throw std::runtime_error("memory event "+k);
    std::printf("CLOSED mode=%s peak_bytes=%lld swap=0\n",mode.c_str(),number(cg+"/memory.peak"));
    return 0;
} catch(const std::exception &e) { std::fprintf(stderr,"STOP %s\n",e.what()); return 1; }
