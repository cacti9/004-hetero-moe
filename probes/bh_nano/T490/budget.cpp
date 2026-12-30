// CPU-only: T483 verified Nano tokenizer sections; no model load or GPU linkage.
#include "basalt/program/tokenizer.hpp"
#include "pretok_cased.hpp"
#include <fstream>
#include <iostream>
#include <cassert>
using namespace basalt::program;
int main(int argc,char **argv){
    std::ifstream p("/home/thebe/ResourceVol/basalt-daily/models/Mistral-5-Nano-Preview-MXFP4.basalt",std::ios::binary);
    auto read=[&](size_t off,size_t len){std::string s(len,0);p.seekg(off);p.read(s.data(),len);assert(p);return s;};
    Tokenizer t;std::string err;
    t.set_pretokenize([](const char* p,size_t n,std::vector<size_t>& ends){tokenizer::pretok_cased(p,n,ends,{false,true});});
    if(!t.load(read(10485760,6513539),read(2097152,3985243),read(6291456,786432),err)){std::cerr<<err;return 1;}
    int fail=0;
    for(int i=1;i<argc;++i){
        std::ifstream s(argv[i]);assert(s);std::string text{std::istreambuf_iterator<char>(s),{}};
        std::vector<int32_t> ids;
        if(!t.encode(text,false,{},{},ids,err)){std::cerr<<err;return 1;}
        std::cout<<ids.size()<<' '<<argv[i]<<'\n';if(ids.size()>=500)fail=1;
    }
    return fail;
}
