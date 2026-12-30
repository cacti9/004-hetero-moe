// Host-only test of the staged prompt/decode branching. No engine headers.
#include "t158.hpp"
#include <cassert>
#include <cstdio>
#include <functional>
#include <vector>
namespace model {
enum class Status { Ok, Error };
struct Result { Status status=Status::Ok; std::string err{}; };
struct PrefillRequest {
    int32_t* tokens=nullptr;
    int n_tokens=0;
    int64_t pos=0;
    bool images=false,n_images=false,yield=false,chunk_rows=false,beside=false,between=false,others=false,more=false;
    std::function<void(int)> progress;
    std::function<bool()> stop;
};
struct DecodeRequest {
    int32_t* tokens=nullptr;
    int n_tokens=0;
    int64_t pos=0;
    int32_t *row_tokens=nullptr,*next_token=nullptr;
    float* logits=nullptr;
};
}
namespace prefillp { bool may_resume(int64_t,int64_t,int64_t) { return true; } }
struct Ops { bool graph=true; bool graph_capable() const { return graph; } } ops;
struct Session {
    static constexpr int kMaxWindow=8;
    static constexpr auto kSkippedRows="skipped";
    std::string dump_dir_;
    std::vector<int> hist_,widths;
    bool prefill_=false,in_prompt_=false,split_=false;
    int head_=0,whole_from_=0,reopen_plan_=0;
    Ops* op_[1]={&ops};
    struct LossyWindow { explicit LossyWindow(Session&) {} };
    void sync_rewind(int64_t) {}
    void settle_tier() {}
    bool flush_features(int64_t,std::string&) { return true; }
    void forget_tier_use() {}
    bool ensure_positions(int64_t,std::string&) { return true; }
    bool prepare_draw(const model::DecodeRequest&,std::string&) { return true; }
    bool step(const int32_t*,int t,int64_t,bool,int32_t*,float*,std::string&) { widths.push_back(t); return true; }
    bool step_prompt_tokens(const int32_t*,int,int64_t,const std::function<void(int)>&,const std::function<bool()>&,std::string&);
    model::Result prefill_chunk(const model::PrefillRequest&);
    model::Result decode_window(const model::DecodeRequest&);
};
#include "flow.inc"
struct Stub final:t158::Provider {
    bool attest(const t158::Manifest&) const noexcept override { return true; }
    bool compute(const t158::Request&, std::span<const float,5120>, std::span<float,5120>, t158::Request&) const noexcept override {
        std::abort(); // no experts in this control-flow test
    }
};
int main() {
    using namespace t158;
    Session s;
    int32_t tokens[25]={};
    model::PrefillRequest prompt;
    prompt.tokens=tokens; prompt.n_tokens=25;
    assert(s.prefill_chunk(prompt).status==model::Status::Error);
    Stub stub;
    const Manifest m{Arm::F,{10},{{{0,1,{1}},{0,2,{2}},{1,2,{3}}}}};
    std::string err;
    assert(boundary.open(Arm::F,{m,&stub},err));
    for (auto flag:{&prompt.images,&prompt.n_images,&prompt.yield,&prompt.chunk_rows,&prompt.beside,&prompt.between,&prompt.others}) {
        *flag=true;
        assert(s.prefill_chunk(prompt).status==model::Status::Error && s.widths.empty());
        *flag=false;
    }
    assert(s.prefill_chunk(prompt).status==model::Status::Ok);
    assert((s.widths==std::vector<int>{8,8,8,1}));
    s.widths.clear(); ops.graph=false; prompt.n_tokens=3;
    assert(s.prefill_chunk(prompt).status==model::Status::Ok);
    assert((s.widths==std::vector<int>{1,1,1}));
    s.widths.clear(); ops.graph=true;
    model::DecodeRequest d;
    d.tokens=tokens; d.n_tokens=8; d.row_tokens=tokens;
    assert(s.decode_window(d).status==model::Status::Ok);
    d.n_tokens=9;
    assert(s.decode_window(d).status==model::Status::Error);
    d.n_tokens=2; d.row_tokens=nullptr;
    assert(s.decode_window(d).status==model::Status::Ok);
    assert((s.widths==std::vector<int>{8,1,1}));
    std::puts("PASS: patched prompt/target branches dispatch step widths; unsupported paths refused");
}
