#pragma once
#include <cstring>
namespace expert {
// A synthetic CSR slice: distinct tokens, one selected top-6 slot per token.
struct Lane {
    static constexpr unsigned slots=6, tokens=8;
    static constexpr float sentinel=-1234567.0f;
    static constexpr std::array<unsigned,tokens> tok{5,1,7,3,0,6,2,4};
    static constexpr std::array<unsigned,tokens> slot{4,0,5,2,3,1,0,5};
    unsigned rows;
    std::array<unsigned,tokens> row{};
    std::vector<float> source,scatter,expected;
    Words tx,rx;
    Lane(const Fixture& f,unsigned n):rows(n),source(tokens*model,sentinel),
        scatter(tokens*slots*model,sentinel),expected(scatter),tx(tokens*model/2),rx(tx.size()) {
        need(n==1 || n==2 || n==4 || n==8,"unsupported CSR length");
        const auto x=untilize(f.x,model);
        std::array<bool,tokens> used{};
        for(unsigned i=0;i<n;++i) {
            need(tok[i]<tokens && !used[tok[i]] && slot[i]<slots,"invalid selection");
            used[tok[i]]=true;
            row[i]=tok[i]*slots+slot[i];
            for(unsigned c=0;c<model;++c) source[tok[i]*model+c]=fp32(x[i*model+c]);
        }
    }
    // Two adjacent BF16 values per word, 8 rows per face, two faces per tile.
    void pack() {
        for(unsigned face=0;face<model/16;++face) {
            auto* p=tx.data()+face*64;
            for(unsigned i=0;i<rows;++i) {
                auto* x=source.data()+tok[i]*model+face*16;
                for(unsigned c=0;c<16;c+=2)
                    *p++=round_bf16(x[c]) | (uint32_t(round_bf16(x[c+1]))<<16);
            }
            std::fill_n(p,(tokens-rows)*8,0u);
        }
    }
    void scatter_result() {
        for(unsigned i=0;i<rows;++i) {
            auto* dst=scatter.data()+row[i]*model;
            for(unsigned face=0;face<model/16;++face) for(unsigned j=0;j<8;++j) {
                auto pair=rx[face*64+i*8+j];
                *dst++=fp32(uint16_t(pair)); *dst++=fp32(uint16_t(pair>>16));
            }
        }
    }
    void poison() {
        std::fill(tx.begin(),tx.end(),0x7fc07fc0u);
        std::fill(rx.begin(),rx.end(),0x7fc07fc0u);
        std::fill(scatter.begin(),scatter.end(),sentinel);
    }
    void set_reference(const Words& resident) {
        auto y=untilize(convert(resident,true),model);
        for(unsigned i=0;i<rows;++i) for(unsigned c=0;c<model;++c)
            expected[(tok[i]*slots+slot[i])*model+c]=fp32(y[i*model+c]);
    }
    void check(const Words& input,const Words& output) const {
        need(tx==input,"timed packed input mismatch");
        need(rx==output,"timed compact output mismatch");
        need(!std::memcmp(scatter.data(),expected.data(),expected.size()*sizeof(float)),"wrong FP32 result or unowned slot touched");
    }
};
}
