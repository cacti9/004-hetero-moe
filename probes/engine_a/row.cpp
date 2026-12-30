// Read isolated IQ4_NL/Q6_K pairs and return T003 f32 decoded rows, never a model.
#include "engram_rows.hpp"
#include <cstdio>
int main() {
    using basalt::models::deepseek41::engram_row_f32;
    unsigned char pair[354]; float out[512];
    for (;;) {
        auto n=std::fread(pair,1,sizeof pair,stdin);
        if (!n && std::feof(stdin)) return std::fflush(stdout)!=0;
        if (n!=sizeof pair) return 1;
        engram_row_f32(20,256,pair,out);
        engram_row_f32(14,256,pair+144,out+256);
        if (std::fwrite(out,1,sizeof out,stdout)!=sizeof out) return 2;
    }
}
