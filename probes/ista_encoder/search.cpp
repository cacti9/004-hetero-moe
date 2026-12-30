// Offline SSE-optimal dyadic ternary fit for 16 contiguous output lanes.
#include <cmath>
#include <algorithm>

extern "C" void search16(const float* w, float* dst, int groups) {
    for (; groups; --groups, w += 16, dst += 16) {
        double a[16], peak = 0, sum = 0;
        for (int i=0;i<16;++i) {
            a[i] = std::abs(w[i]);
            peak = std::max(peak,a[i]);
            sum += a[i];
        }
        double score = 0, best = 0;
        if (peak > 0) {
            for (int e=std::min(127,std::ilogb(peak)+1); e>=-120; --e) {
                double s = std::ldexp(1.,e);
                if (2*s*sum <= score) break;
                double benefit = 0;
                for (double v:a) benefit += std::max(0.,2*v-s);
                if (s*benefit > score) {score = s*benefit; best = s;}
            }
        }
        for (int i=0;i<16;++i)
            dst[i] = best && 2*a[i]>=best ? std::copysign(float(best),w[i]) : 0.f;
    }
}
