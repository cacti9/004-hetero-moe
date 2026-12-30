// Local MXFP4 type 39 blocks -> the T385 official source representation.
// Include the original converter directly so the quantizer and strip order cannot diverge.
#define main unused_hot_pack_main
#include "hot_pack.cpp"
#undef main

extern "C" int convert14(const uint8_t *in, uint8_t *out, int index) noexcept {
    try {
        std::vector<uint8_t> scratch(3*SRC);
        for (int m=0;m<3;++m) {
            auto *raw=scratch.data()+m*SRC;
            const auto *blocks=in+m*SRC;
            #pragma omp parallel for schedule(static)
            for (int b=0;b<N/32;++b) {
                const auto *block=blocks+17*b;
                raw[N/2+b]=block[0];
                for (int j=0;j<8;++j) {
                    const int a=block[1+2*j], c=block[2+2*j];
                    raw[16*b+j]=(a&15)|((c&15)<<4);
                    raw[16*b+8+j]=(a>>4)|(c&240);
                }
            }
            pack(raw,out+m*DST,m==2 ? F : K);
        }
        if (index==0 || index==750 || index==1500 || index==2999) check(index,scratch.data(),out);
        return 0;
    } catch(...) { return 1; }
}
