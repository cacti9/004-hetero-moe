#pragma once

namespace expert {
template <class F> void rejected(F f, std::string_view reason) {
    try { f(); }
    catch (const std::exception& e) {
        need(std::string_view(e.what()).find(reason) != std::string_view::npos, e.what());
        return;
    }
    throw std::runtime_error("expected rejection: " + std::string(reason));
}

struct MockBackend {
    std::string fail_at, more_fail_at;
    std::vector<std::string> log;
    bool opened = false, live = false, pending = false;
    void step(std::string event) {
        log.push_back(event);
        if (event == fail_at || event == more_fail_at) throw std::runtime_error(event);
    }
    void open() { step("open"); opened = true; }
    bool has_device() const { return opened; }
    void build() { live = true; step("build"); }
    void submit() {
        pending = true;
        for (auto s : {"upload-x", "upload-gate", "upload-up", "upload-down", "enqueue-gate", "enqueue-up",
                       "enqueue-activation", "enqueue-down0", "enqueue-down1", "read-gate", "read-up", "read-hidden", "read-output"}) {
            need(opened && live, "submission lifetime violation");
            step(s);
        }
    }
    void drain() { need(opened && live && pending, "drain lifetime violation"); step("drain"); pending = false; }
    void release_work() { need(!pending, "released pending work"); step("release_work"); live = false; }
    bool close() {
        need(opened && (!pending || live), "close lifetime violation");
        step("close");
        if (fail_at == "close-false" || more_fail_at == "close-false") return false;
        pending = false;
        return true;
    }
    void release_wrapper() { need(!pending && !live, "released live wrapper"); step("release_wrapper"); opened = false; }
    [[noreturn]] void fatal_close_failure(std::exception_ptr failure) {
        log.emplace_back("fatal_close_failure");
        std::rethrow_exception(failure); // production exits without unwinding; fake verifies no more backend actions
    }
};
void check_suffix(const MockBackend& mock, const std::vector<std::string>& events) {
    need(mock.log.size() >= events.size() && std::equal(events.rbegin(), events.rend(), mock.log.rbegin()),
         "lifecycle event ordering mismatch");
}
void run_self_tests() {
    verify_plan();
    rejected([] { full_expert::validate_projection(72, 160, 110, 51); }, "bad projection");
    rejected([] { rows_arg("01"); }, "unsupported row count");
    // A numbered multi-page layout catches face-order and tile-stride errors even when r1 fixtures zero most rows.
    Bf16 logical(32*64);
    for (size_t i = 0; i < logical.size(); ++i) logical[i] = uint16_t(i + 1);
    const auto raw = tilize(logical, 64);
    constexpr size_t index[] = {0, 128, 256, 384, 512, 640, 768, 896};
    constexpr unsigned lo[] = {1, 17, 1025, 1041, 33, 49, 1057, 1073};
    for (unsigned i = 0; i < 8; ++i)
        need(raw[index[i]] == (lo[i] | ((lo[i]+1) << 16)), "explicit face/word boundary mismatch");
    need(untilize(raw, 64) == logical, "layout not invertible");
    rejected([&] { untilize(raw, 32); }, "bad readback word count");
    Bf16 input(tile * model);
    input[0] = 0x7fc1;
    rejected([&] { input_logical(input, 1); }, "nonfinite BF16 input");
    input[0] = 0;
    input[32] = 1;
    rejected([&] { input_logical(input, 1); }, "nonzero input padding");
    Bytes page(bfp_page);
    page[64] = 2;
    rejected([&] { packed_weights(page, 1); }, "reserved code");
    page[64] = 1;
    rejected([&] { packed_weights(page, 1); }, "zero exponent");
    page[0] = 255;
    rejected([&] { packed_weights(page, 1); }, "nonfinite exponent");
    page[0] = 127;
    need(packed_weights(page, 1).front() == 127 && packed_weights(page, 1)[16] == 1, "weight word packing");

    Bf16 ref(tile * 32);
    std::fill_n(ref.begin(), 64, 0x3f80);
    validate_ref(ref, 32, 2);
    rejected([&] { validate_ref(ref, 32, 1); }, "nonzero packed oracle padding");
    rejected([&] { validate_ref(ref, 32, 3); }, "zero norm");
    Bf16 got = ref;
    const auto s = stages.front();
    need(measure(got, ref, 32, 2).pass(s), "exact readback rejected");
    got[0] = 0x7f80;
    need(!measure(got, ref, 32, 2).pass(s) && measure(got, ref, 32, 2).nonfinite == 1, "Inf missed");
    got = ref; got[64] = 0x8000;
    need(measure(got, ref, 32, 2).pass(s), "signed zero padding rejected");
    got[64] = 1;
    need(!measure(got, ref, 32, 2).pass(s) && measure(got, ref, 32, 2).nonzero_padding == 1, "padding missed");
    got = ref;
    std::fill_n(got.begin() + 32, 32, 0x3f84);
    auto m = measure(got, ref, 32, 2);
    need(!m.pass(s) && m.min_row_cosine == 1 && m.max_abs < s.abs, "scaled row missed");
    got = ref;
    std::fill_n(got.begin(), 32, 0);
    m = measure(got, ref, 32, 2);
    need(!m.pass(s) && m.min_row_cosine < 0, "zeroed active row missed");

    MockBackend good;
    run_session(good);
    check_suffix(good, {"read-output", "drain", "release_work", "close", "release_wrapper"});
    for (const auto& event : good.log) {
        if (event == "drain" || event == "close" || event.starts_with("release")) continue;
        MockBackend mock{event, {}, {}};
        rejected([&] { run_session(mock); }, event);
        if (event == "open") check_suffix(mock, {"open", "release_work", "release_wrapper"});
        else if (event == "build") check_suffix(mock, {"build", "release_work", "close", "release_wrapper"});
        else check_suffix(mock, {event, "drain", "release_work", "close", "release_wrapper"});
    }
    MockBackend drain_fail{"drain", {}, {}};
    rejected([&] { run_session(drain_fail); }, "drain");
    check_suffix(drain_fail, {"drain", "close", "release_work", "release_wrapper"});
    MockBackend submit_drain_fail{"read-hidden", "drain", {}};
    rejected([&] { run_session(submit_drain_fail); }, "read-hidden");
    check_suffix(submit_drain_fail, {"read-hidden", "drain", "close", "release_work", "release_wrapper"});
    MockBackend close_fail{"close", {}, {}};
    rejected([&] { run_session(close_fail); }, "close");
    check_suffix(close_fail, {"drain", "release_work", "close", "fatal_close_failure"});
    MockBackend both_fail{"drain", "close-false", {}};
    rejected([&] { run_session(both_fail); }, "explicit mesh close returned false");
    check_suffix(both_fail, {"drain", "close", "fatal_close_failure"});
    need(both_fail.live && both_fail.pending && both_fail.opened, "fault path released pending resources");
    std::cout << "PASS: layout/format/comparator negatives and lifecycle fault injection\n";
}
int run_offline(const Fixture& f, const fs::path& input_dir, const fs::path& readback, unsigned rows) {
    need(readback.is_absolute(), "CPU readback path must be absolute");
    verify_upload_layout(f, input_dir, rows);
    Readback raw;
    for (size_t i = 0; i < raw.size(); ++i) {
        const auto path = readback / (std::string(stages[i].name) + "-r" + std::to_string(rows) + ".face");
        need(fs::is_regular_file(path), "missing offline readback: " + path.string());
        Bytes bytes(tile * stages[i].width * 2);
        std::ifstream file(path, std::ios::binary | std::ios::ate);
        need(file && file.tellg() == std::streamoff(bytes.size()), "wrong offline readback size: " + path.string());
        file.seekg(0);
        need(bool(file.read(reinterpret_cast<char*>(bytes.data()), bytes.size())), "short offline readback");
        const auto halves = bf16_le(bytes);
        raw[i].resize(halves.size() / 2);
        for (size_t j = 0; j < raw[i].size(); ++j) raw[i][j] = halves[2*j] | uint32_t(halves[2*j+1]) << 16;
    }
    const bool ok = compare(raw, f, rows);
    std::cout << "offline: independent CPU readback comparisons " << (ok ? "passed" : "failed") << " rows=" << rows << '\n';
    return ok ? 0 : 1;
}
} // namespace expert
