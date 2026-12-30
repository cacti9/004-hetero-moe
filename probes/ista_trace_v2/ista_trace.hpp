#pragma once
// T071 Linux-only. Single serve command thread; no callbacks, CUDA calls or worker coordination.
#include <bit>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <fcntl.h>
#include <linux/openat2.h>
#include <new>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

namespace ista_trace {
constexpr uint32_t capacity = 163840;  // 4096 whole windows; 48.75 MiB
constexpr int layers = 40, max_rows = 8, groups = max_rows * 6;
enum Stamp { before_ids, ids_ready, lookup_begin, lookup_end, fetched, before_cpu, published,
             sum_queued, drain_begin, drained, file_done, released, wait_ns };
enum Tier : uint8_t { main_gpu=1, peer_gpu, bus_main, bus_peer, ram, mapped, refill, first_ready };
struct Group { uint16_t expert; uint8_t rows, tier; };
struct Record {
    uint64_t time[13];
    uint16_t window;
    uint8_t accepted, emitted; // populated only on layer 39
    uint8_t layer, rows, count, flags; // bits: window path, host join, peer join, peer deferred, shared
    Group group[groups];
    // Layer 39 only: count within current request and generated count before this window.
    // bit 5 of flags marks terminal window (which can emit fewer than accepted + 1).
    uint32_t request_window, produced_before;
};
static_assert(sizeof(Record) == 312 && sizeof(Group) == 4 && std::endian::native == std::endian::little);
struct Header { char magic[8]; uint32_t size, count, limit, rejected, checksum, reserved; };
static_assert(sizeof(Header) == 32);
struct State {
    Record* data;
    int fd;
    uint32_t used, rejected;
};
inline thread_local State state{nullptr, -1, 0, 0};
inline thread_local Record* current = nullptr;
inline thread_local bool active = false;
inline uint64_t now() noexcept {
    return (uint64_t) std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}
inline void start() noexcept {
    const char* dir = std::getenv("BASALT_ISTA_TRACE_DIR");
    if (!dir || *dir != '/' || state.data) return;
    open_how how{};
    how.flags = O_PATH | O_DIRECTORY | O_CLOEXEC;
    how.resolve = RESOLVE_NO_SYMLINKS;
    const int d = (int) syscall(SYS_openat2, AT_FDCWD, dir, &how, sizeof(how));
    if (d < 0) return;
    struct stat st{};
    int fd = -1;
    if (fstat(d, &st) == 0 && st.st_uid == geteuid() && (st.st_mode & 0777) == 0700)
        fd = openat(d, "ista-v2.bin", O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
    close(d);
    if (fd < 0) return;
    auto* data = new (std::nothrow) Record[capacity]{}; // private, pre-zeroed, no layer-time allocation
    if (!data) { close(fd); return; }
    state = {data, fd, 0, 0};
}
inline bool write_all(int fd, const void* data, size_t len) noexcept {
    auto* p = static_cast<const unsigned char*>(data);
    while (len) {
        const ssize_t n = write(fd, p, len);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return false;
        p += n;
        len -= (size_t) n;
    }
    return true;
}
inline void stop() noexcept {
    if (!state.data) return;
    const size_t len = state.used * sizeof(Record);
    auto* p = reinterpret_cast<const unsigned char*>(state.data);
    uint32_t check = 2166136261u;
    for (size_t j = 0; j < len; ++j) check = (check ^ p[j]) * 16777619u;
    const Header h{"ISTA071", sizeof(Record), state.used, capacity, state.rejected, check, 0};
    if (write_all(state.fd, &h, sizeof(h)) && write_all(state.fd, state.data, len))
        (void) write_all(state.fd, "END071\r\n", 8);
    close(state.fd);
    delete[] state.data;
    state = {nullptr, -1, 0, 0};
    current = nullptr;
}
inline void reject() noexcept { if (state.rejected != UINT32_MAX) ++state.rejected; }
// Scope only the singleton decode_window submission (never prompt folding, admission, or draft).
struct Window {
    explicit Window(bool reading) noexcept { active = state.data && !reading; }
    ~Window() { active = false; }
};
inline void accept(int rows, int accepted, int emitted, int64_t ordinal, int64_t sent0, bool terminal) noexcept {
    if (!state.data) return;
    if (!state.used) { reject(); return; }
    Record& r = state.data[state.used - 1];
    if (state.used % layers || r.emitted || rows != r.rows || accepted < 0 || accepted >= rows ||
        emitted < 1 || emitted > accepted + 1 || (!terminal && emitted != accepted + 1) ||
        ordinal < 1 || ordinal > (int64_t) capacity / layers || sent0 < 0 || sent0 > UINT32_MAX - emitted) {
        reject(); return;
    }
    r.accepted = (uint8_t) accepted;
    r.emitted = (uint8_t) emitted;
    r.request_window = (uint32_t) ordinal;
    r.produced_before = (uint32_t) sent0;
    if (terminal) r.flags |= 32;
}
struct Visit {
    Record* r = nullptr;
    Visit(int il, int rows, int k, bool window) noexcept {
        if (!active) return;
        if (state.used >= capacity || il != (int) (state.used % layers) || rows < 1 || rows > max_rows || k != 6) {
            reject();
            return;
        }
        current = r = &state.data[state.used];
        r->window = (uint16_t) (state.used++ / layers);
        r->layer = (uint8_t) il;
        r->rows = (uint8_t) rows;
        r->flags = (uint8_t) window;
        stamp(before_ids);
    }
    void stamp(Stamp s) const noexcept { if (r) r->time[s] = now(); }
    template<class Lookup>
    void finish(const Lookup& lk, const int* start_rows, bool host, bool peer, bool deferred, bool shared) noexcept {
        if (!r) return;
        stamp(released);
        r->flags |= (uint8_t) ((host << 1) | (peer << 2) | (deferred << 3) | (shared << 4));
        if (lk.k < 1 || lk.k > groups) { reject(); return; }
        r->count = (uint8_t) lk.k;
        for (int i = 0; i < lk.k; ++i) {
            Group& g = r->group[i];
            const int rows = start_rows ? start_rows[i+1] - start_rows[i] : 1;
            if (lk.dropped[i] || lk.experts[i] < 0 || lk.experts[i] >= 384 || rows < 1 || rows > r->rows) {
                reject();
                return;
            }
            g.expert = (uint16_t) lk.experts[i];
            g.rows = (uint8_t) rows;
            if (lk.dev[i]) g.tier = lk.fetched[i] ? bus_main : main_gpu;
            else if (lk.peer[i]) g.tier = lk.fetched[i] ? bus_peer : peer_gpu;
            else if (lk.reading[i]) { if (!g.tier) g.tier = refill; }
            else if (!g.tier) g.tier = ram;
        }
    }
    ~Visit() { if (r) { if (!r->count) reject(); current = nullptr; } }
};
inline void note(int i, Tier tier) noexcept {
    if (current && i >= 0 && i < groups) current->group[i].tier = tier;
}
} // namespace ista_trace
