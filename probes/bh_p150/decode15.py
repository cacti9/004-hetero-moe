"""Patch T416 cpu-speed2 decode only; the build force-includes hy15::mx."""


def _sub(s, old, new, count=1):
    if s.count(old) != count:
        raise ValueError(f'decode15: expected {count} occurrences of {old!r}')
    return s.replace(old, new)


_STATS = r'''    // Windows run serially on this card. Count entries, not unique experts.
    unsigned long long hy_routes = 0, hy_mx = 0, hy_iq = 0;
    bool hy_checked[2] = {};
    ~CardScratch() {
        if (hy_routes)
            std::fprintf(stderr, "HY15 DECODE dev=%d routes=%llu mx_gpu=%llu iq_gpu=%llu\n",
                         dev, hy_routes, hy_mx, hy_iq);'''

_HELPERS = r'''// Basalt's v5 metadata continues to describe disk, CPU and copy slots. Only
// decode's native GPU dispatch sees these immutable overrides, indexed by lookup.
struct HyPair { int gu, d; };
bool hy_pairs(int il, const ExpertLayer& el, const core::ExpertTier::Lookup& lk,
              HyPair* pairs, std::string& err) {
    for (int i = 0; i < lk.k; ++i) {
        const int e = lk.experts[i];
        if (e == -1 && lk.dropped[i] && !lk.dev[i]) {
            pairs[i] = {}; // P150, never index mx
            continue;
        }
        if (e < 0 || e >= 384 || lk.dropped[i]) { err = "HY15 lookup ID"; return false; }
        const bool mx = ::hy15::mx(il, e);
        // Check before fetch: a primary miss must never become an IQ copy.
        if (mx && (!lk.dev[i] || lk.fetched[i] || lk.peer[i] || lk.reading[i])) {
            err = "HY15 missing/fetched primary L=" + std::to_string(il) + " e=" + std::to_string(e);
            return false;
        }
        pairs[i] = mx ? HyPair{39, 39} : HyPair{el.gu_type, el.d_type};
    }
    return true;
}

// BH_VERIFY only: reconstruct every GPU route independently of the buckets/CSR.
// Launch a one-entry plan against the same native bytes and token, with dst=0
// into unused plan space. Do this before releasing fetch scratch or joining.
bool hy_check(int il, int t, const ExpertLayer& el, const core::ExpertTier::Lookup& lk,
              const int32_t* ids, int n, int ff, float clamp, const void* act, void* scratch,
              const float* rows, void* plans, cudaStream_t st, int mx, int iq, std::string& err) {
    auto fail = [&](const char* why) { err = std::string("HY15 decode: ") + why; return false; };
    constexpr int D = bhcheck::D;
    static_assert(kMaxPlanBuckets == 8 && 5 * kPlanSlotBytes >= D * sizeof(float));
    if (n != D) return fail("width");
    auto* dp = reinterpret_cast<ExpertPlan*>(static_cast<uint8_t*>(plans) + 2 * kPlanSlotBytes);
    auto* isolated = reinterpret_cast<float*>(static_cast<uint8_t*>(plans) + 3 * kPlanSlotBytes);
    int nm = 0, ni = 0;
    for (int r = 0; r < t * 6; ++r) {
        const int e = ids[r];
        if (e == -1) continue;
        int i = 0;
        while (i < lk.k && lk.experts[i] != e) ++i;
        if (i == lk.k) return fail("lookup");
        if (!lk.dev[i]) continue;
        const bool primary = ::hy15::mx(il, e);
        primary ? ++nm : ++ni;
        const auto layout = kernels::native_expert_layout(primary ? 39 : el.gu_type,
                                                         primary ? 39 : el.d_type, n, ff);
        ExpertPlan p{};
        p.ptr[0] = (unsigned long long) lk.dev[i];
        p.start[1] = p.ng[0] = 1;
        p.tok[0] = r / 6;
        put_words(&p, dp, sizeof(p) / 4, st);
        if (cudaMemsetAsync(isolated, 0xff, D * sizeof(float), st) != cudaSuccess) return fail("poison");
        kernels::native_expert_grouped_clamped(layout, clamp, dp->ptr, dp->start, dp->ng, dp->dst,
                                               dp->tok, 1, 1, act, scratch, isolated, st);
        std::array<float, D> a, b;
        if (cudaStreamSynchronize(st) != cudaSuccess || !bhcheck::copy(a.data(), isolated, D * sizeof(float)) ||
            !bhcheck::copy(b.data(), rows + (size_t) r * D, D * sizeof(float))) return fail("readback");
        for (int j = 0; j < D; ++j) {
            if (!std::isfinite(a[j]) || std::memcmp(&a[j], &b[j], sizeof(float))) {
                std::fprintf(stderr, "HY15 DIFFER L=%d T=%d r=%d e=%d j=%d isolated=%a mixed=%a\n",
                             il, t, r, e, j, a[j], b[j]);
                return fail("not exact");
            }
        }
    }
    if (nm != mx || ni != iq) return fail("entry counts");
    std::fprintf(stderr, "HY15 EXACT L=%d T=%d mx_gpu=%d iq_gpu=%d\n", il, t, mx, iq);
    return true;
}

'''

_MODE = '''    if (K != 6 || el.has_per_expert() || layer_is_exl3(el) || el.gu_type == 39 || el.d_type == 39) {
        err = "HY15 requires scalar IQ pack"; return false;
    }
    // Preserve the original v5 layout and blob-size guard; force only the dispatch below.
    const bool per_expert = el.has_per_expert();'''

_FINISH = '''        if (mx_rows && iq_rows && bhcheck::enabled() && !sc_->hy_checked[PATH]) {
            if (!hy_check(il, TOKENS, el, lk, h_ids_, g_.n_embd, g_.n_ff_exp, g_.clamp_exp[(size_t) il],
                          act_buf, ex_scr_, ex_rows_, ex_plan_, st, mx_rows, iq_rows, err)) {
                if (n_fetched) tier_->release_fetch(st);
                return false;
            }
            sc_->hy_checked[PATH] = true;
        }
        if (n_fetched) tier_->release_fetch(st);
        sc_->hy_routes += TOKENS * K;
        sc_->hy_mx += mx_rows;
        sc_->hy_iq += iq_rows;'''


def patch(routed_text, internal_text):
    h = _sub(internal_text, '#include <atomic>', '#include <atomic>\n#include <cstdio>')
    h = _sub(h, '    ~CardScratch() {', _STATS)
    h = _sub(h, '        st.v8 = st.v8 || el.has_per_expert();\n    }',
             '    }\n    st.v8 = true;   // HY15 native mixed decode + BH_VERIFY spare slots')
    r = _sub(routed_text, 'struct BhJoin {', _HELPERS + 'struct BhJoin {')
    r = _sub(r, '    const bool per_expert = el.has_per_expert();', _MODE, 2)
    r = _sub(r, '    if (per_expert) {', '    {   // HY15: always group by native type pair', 2)
    # The scalar-only fast paths (including captured graphs) cannot address MX.
    for path, (index, ids, tokens, entries, fetch) in enumerate((
            ('i', 'uniq', 'T', 'ne', 'fetch_rows(tl, lk, start)'),
            ('k', 'lk.experts', '1', 'm', 'fetch(tl, lk)'))):
        line = f'    const int n_fetched = tier_->{fetch};'
        r = _sub(r, line, '''    HyPair pairs[core::ExpertTier::kMaxK];
    if (!hy_pairs(il, el, lk, pairs, err)) return false;
    int mx_rows = 0, iq_rows = 0;
''' + line)
        a, b = index + '0', index
        cpu = f'        cpu = cpu || (!lk.dev[{b}]'
        r = _sub(r, cpu, f'''        if (pairs[{b}].gu == 39 && (lk.fetched[{b}] || !lk.dev[{b}])) {{
            if (n_fetched) {{
                if (!tier_->await_fetch(st, err)) return false;
                tier_->release_fetch(st);
            }}
            err = "HY15 primary changed during fetch"; return false;
        }}
''' + cpu)
        r = _sub(r, f'const int gu_t = el.gu_type_of({ids}[{a}]), d_t = el.d_type_of({ids}[{a}]);',
                 f'const int gu_t = pairs[{a}].gu, d_t = pairs[{a}].d;')
        r = _sub(r, f'el.gu_type_of({ids}[{b}]) != gu_t || el.d_type_of({ids}[{b}]) != d_t',
                 f'pairs[{b}].gu != gu_t || pairs[{b}].d != d_t')
        indent = ' ' * (12 + 4 * path)
        launch = ('gpu_share_L(lb, pl, slot_dev, ng, ne);' if not path else
                  'dp->dst, dp->tok, m, m, act_buf, ex_scr_, ex_rows_, stream);')
        r = _sub(r, launch, launch + f'\n{indent}(gu_t == 39 ? mx_rows : iq_rows) += {entries};')
        # Keep fetch scratch live across the diagnostic. Remove the old scalar path.
        start = r.index('            tier_->release_fetch(st);\n', r.index('dispatch_v8(true, ex_plan2_);', r.index(line)))
        end = r.index('    // the second card\'s fetched experts run', start)
        if 'const auto make_plan' not in r[start:end]:
            raise ValueError('decode15: scalar path drift')
        check = '' if path else '            if (!ok) { tier_->release_fetch(st); return false; }\n'
        r = (r[:start] + check + '        }\n' + _FINISH.replace('PATH', str(path)).replace('TOKENS', tokens)
             + '\n    }\n' + r[end:])
    return r, h
