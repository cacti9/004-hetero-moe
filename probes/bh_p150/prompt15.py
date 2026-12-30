"""Phase 15 hybrid prompt overlay for T416 cpu-speed2 (force include hy15::mx).

Only the main-card pointer MMQ path may consume an MX primary.  The pack,
including host/file strides, still describes the IQ experts exclusively.
"""


def patch(text: str) -> str:
    def replace(old, new):
        nonlocal text
        if text.count(old) != 1:
            raise ValueError(f'prompt15: expected one {old!r}')
        text = text.replace(old, new)

    def span(start, end, new):
        a = text.index(start)
        replace(text[a:text.index(end, a)], new)

    replace('    all_stq_ = !m_.pack().experts.empty();', '''    // Same activation and index scratch for both formats.  MX never touches
    // the IQ-sized host/device blob stages (including the last slot).
    const auto mx = kernels::native_expert_layout(39, 39, g_.n_embd, g_.n_ff_exp);
    if (g_.n_embd != 5120 || g_.n_ff_exp != 2304 || g_.n_expert != 384 || g_.n_used != 6 ||
        m_.pack().experts.size() != 40 || m_.cards() != 1 || tier_lo_ != 0 ||
        !mmq::fits(39, 2 * g_.n_ff_exp) || !mmq::fits(39, g_.n_embd) ||
        mmq::read_past_bytes(39, g_.n_embd) || mmq::read_past_bytes(39, g_.n_ff_exp) ||
        mx.down_off != 12533760 || mx.bytes != 18800640 ||
        mmq::matrix_bytes(39, 2 * g_.n_ff_exp, g_.n_embd) != mx.down_off ||
        mmq::matrix_bytes(39, g_.n_embd, g_.n_ff_exp) != mx.bytes - mx.down_off) {
        err = "hy15: unsupported direct MX prompt layout";
        return false;
    }
    all_stq_ = !m_.pack().experts.empty();''')
    span('        if (layer_is_exl3(e)) {', '        all_stq_ = false;', '''        if (e.has_per_expert() || (e.gu_type != 19 && e.gu_type != 16 && e.gu_type != 29) ||
            (e.d_type != 19 && e.d_type != 16 && e.d_type != 17 && e.d_type != 22 && e.d_type != 29)) {
            err = "hy15: expected scalar IQ base layer";
            return false;
        }
''')
    replace('    all = routed;', '''    for (int64_t rows : {2 * (int64_t) g_.n_ff_exp, (int64_t) g_.n_embd}) {
        add(routed, 39, rows);
        add(pointers, 39, rows);
    }
    all = routed;''')
    # The ahead producer uses a layer-wide type and the early matcher expects
    # ascending IDs across stages. Neither can handle these two type runs.
    span('        ahead_primed_ = true;', '    }\n    return true;\n}', '')
    span('// Give the next layer', '// Both native paths', '')
    replace('    if (!has_stq_) recent_.resize(tokens.size());\n', '')
    replace('    return stage_next(il, err);', '    return true;')
    replace('    const size_t bytes = (size_t) T * (size_t) g_.n_used * sizeof(*ids);', '''    if (T <= 0 || T > cap_) { err = "hy15: prompt ID capacity"; return false; }
    const size_t bytes = (size_t) T * (size_t) g_.n_used * sizeof(*ids);''')
    replace('    const int K = g_.n_used;', '''    if (il < 0 || il >= 40 || T <= 0 || T > cap_) { err = "hy15: prompt capacity"; return false; }
    const int K = g_.n_used;''')
    span('    if (layer_is_exl3(el)) {', '    int32_t* const map_h', '''    const auto iq = kernels::native_expert_layout(el.gu_type, el.d_type, g_.n_embd, g_.n_ff_exp);
    const auto mx = kernels::native_expert_layout(39, 39, g_.n_embd, g_.n_ff_exp);
    if (!tier_ || tier_->peer() || has_share() || iq.bytes != el.blob_bytes || staged_stride(el) > slot_) {
        err = "hy15: invalid IQ stage or tier";
        return false;
    }
    const cudaEvent_t input_ready = staged ? ids_ev_in_ : nullptr;
''')
    span('    Share share;', '    // the main card', '''    const int tl = il - tier_lo_;
    std::vector<int> primary;
    int64_t primary_rows = 0;
    for (int e = 0; e < g_.n_expert; ++e) {
        if (by[(size_t) e].empty() || !::hy15::mx(il, e)) continue;
        if (tier_->bh_peer() && tier_->bh_peer()->owns(il, e)) {
            err = "hy15: MX/P150 prompt collision";
            return false;
        }
        primary.push_back(e);
        primary_rows += (int64_t) by[(size_t) e].size();
    }
    Share share;
    if (!route_bh(il, T, x, w, out, st, by, map_h, share.peer_acc, err)) return false;
    // Only IQ IDs reach the CPU planner. Its outputs follow *all* MMQ rows,
    // so move the CPU base and map together before finish_share copies them.
    std::vector<int> used;
    for (int e = 0; e < g_.n_expert; ++e)
        if (!by[(size_t) e].empty() && !::hy15::mx(il, e)) used.push_back(e);
    if (!plan_share(il, T, x, w, by, used, share, map_h, stream, err, input_ready)) return false;
    if (!share.cpu.pair.empty()) {
        share.cpu_at += primary_rows;
        for (int32_t p : share.cpu.pair) map_h[p] += (int32_t) primary_rows;
    }
    // Two homogeneous runs: pack (el.gu_type, el.d_type), then (39,39).
    const size_t iq_count = used.size();
    used.insert(used.end(), primary.begin(), primary.end());

''')
    replace('        // experts of this launch: up to kStageExperts, up to max_rows_ rows', '''        const bool is_mx = b0 >= iq_count;
        const size_t end = is_mx ? used.size() : iq_count;
        const auto& L = is_mx ? mx : iq;
        const size_t stride = is_mx ? L.bytes : staged_stride(el);
        const bool zero_copy = is_mx || direct_weights(el, g_);
        // xq_tok_ is stream-ordered, reusable after the preceding run's gather.
        if (b0 == 0 || b0 == iq_count)
            mmq::quantize(x, nullptr, xq_tok_, L.gu_type, g_.n_embd, g_.n_embd, T, st);''')
    replace('while (b0 + (size_t) nb < used.size()', 'while (b0 + (size_t) nb < end')
    span('        const uint64_t group = launch_', '        Stage& B =', '''        if (!nb || rows <= 0 || rows > max_rows_ || pos + rows > (int64_t) T * K ||
            bnd_off + nb + 1 > 2 * (size_t) g_.n_expert + 16) {
            err = "hy15: prompt launch bounds";
            return false;
        }
''')
    span('        const auto* slots = early', '        struct DownCopy', '''        auto destination = [&](int q) { return B.blobs + stride * (size_t) q; };
''')
    span('            uint8_t* dst = destination(q);', '            if (src.dev && zero_copy)', '''            const auto src = tier_->locate(tl, e);
            if (is_mx != ::hy15::mx(il, e)) { err = "hy15: mixed prompt group"; return false; }
            if (is_mx) {
                if (!src.dev || src.pinned || src.peer || ((uintptr_t) src.dev & 15)) {
                    err = "hy15: missing or invalid MX prompt primary";
                    return false;
                }
                B.h_w_gu[q] = src.dev;
                B.h_w_dn[q] = src.dev + L.down_off;
                continue;
            }
            uint8_t* dst = destination(q);
''')
    span('                if (!slots ||', '            } else {\n                from_file', '''                const size_t bytes = zero_copy ? L.down_off : L.bytes;
                if (!stage_ok(cudaMemcpyAsync(dst, src.pinned, bytes, cudaMemcpyHostToDevice, copy_), err)) return false;
                if (zero_copy) down[nd++] = {dst + L.down_off, src.pinned + L.down_off};
''')
    replace('p.type = el.gu_type;', 'p.type = L.gu_type;')
    replace('d.type = el.d_type;', 'd.type = L.d_type;')
    span('        // NVFP4 scale tails', '        mmq::Product d;', '''        if (nd && !stage_ok(cudaStreamWaitEvent(st, B.copied, 0), err)) return false;
        mmq::swiglu_clamped_quantize(gu_, nullptr, xq2_, L.d_type, rows, g_.n_ff_exp, g_.clamp_exp[(size_t) il], st);
''')
    replace('        b0 += (size_t) nb;', r'''        if (bhcheck::enabled()) {
            std::fprintf(stderr, "HY15 MMQ L=%d T=%d pos=%lld gu=%d down=%d experts=%d rows=%lld "
                         "gu_bytes=%zu down_bytes=%zu bytes=%zu ptrs=%d\n",
                         il, T, (long long) pos, p.type, d.type, p.n, (long long) p.total_rows,
                         nb * L.down_off, nb * (L.bytes - L.down_off), nb * L.bytes,
                         int(p.w_ptrs && d.w_ptrs));
        }
        b0 += (size_t) nb;''')
    return text
