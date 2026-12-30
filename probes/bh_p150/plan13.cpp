// CPU only. Validate the private engine's long-context workspace ceiling and chunk grid.
#include "models/deepseek41/prefill_plan.hpp"
#include <cassert>
#include <cstdio>
using namespace basalt::models::deepseek41::prefillp;
int main() {
    static_assert((kMaxChunk==kHomeChunk || kMaxChunk==16384) && kHomeChunk==8192 && kGridChunk==4096);
    static_assert(kMaxChunk==8192 || kShortPrompt==1024);
    Dims d{};d.n_embd=5120;d.n_used=6;d.n_expert=384;d.n_ff_exp=2304;d.expert_blob_bytes=18800640;
    const auto room=chunk_bytes(d,kMaxChunk,262144)+kMargin;
    for(int n: {1,256,1024,2048,2049,2288,4096,7999,8192,8193,16384,65536,262144}) {
        int left=n,seen=0;
        while(left>0){auto f=plan_chunk(d,room,kMargin,left);assert(f.chunk>0 && f.chunk<=kMaxChunk);
            if(left>kMaxChunk/2)assert(f.chunk==kMaxChunk);
            if(left>1024 && left<=2048 && kShortPrompt==1024)assert(f.chunk==2048);
            int consumed=std::min(f.chunk,left);left-=consumed;seen+=consumed;}
        assert(seen==n);
    }
    assert(plan_chunk(d,room-1,kMargin,262144).chunk==kMaxChunk/2);
    assert(plan_chunk(d,0,kMargin,262144).chunk==0);
    std::printf("PASS 262144 cap=%d short=%d delta excluding attention/Engram=%llu B\n",kMaxChunk,kShortPrompt,(unsigned long long)(workspace_bytes(d,16384)-workspace_bytes(d,8192)));
}
