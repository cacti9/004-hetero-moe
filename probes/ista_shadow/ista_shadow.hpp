#pragma once
// T094. Single serving thread only. No callbacks, worker access, I/O or allocation per visit.
#include "basalt/core/ista_trace.hpp"
#include <cstring>

namespace ista_shadow {
namespace tr = ista_trace;
constexpr int experts = 384;
constexpr int limit = tr::groups;
inline uint64_t bit(int i) noexcept { return uint64_t{1} << i; }

// Lookup order is not expert order. A repeated lookup index can alias an earlier blob.
struct Preview {
    int count = 0, n = 0, order[limit]{}, index[limit]{};
    uint64_t read = 0, mapped = 0, bytes = 0;
    bool predict(const int32_t* ids, int k, const int32_t* res, const int32_t* ram,
                 size_t vacant, uint64_t unit) noexcept {
        if (k < 1 || k > limit || vacant > experts || !unit || unit > 16777216) return false;
        bool busy[experts]{};
        count = k;
        bool cold = false;
        for (int i = 0; i < k; ++i) {
            const int e = ids[i];
            if (e < 0 || e >= experts) return false;
            busy[e] = true;
            cold |= res[e] < 0 && ram[e] < 0;
        }
        if (!cold) return true;
        // Each allocation protects its new arrival, consuming exactly one available place.
        int room = int(vacant);
        for (int e = 0; e < experts; ++e) room += ram[e] >= 0 && !busy[e];
        for (int i = 0; i < k; ++i) {
            const int e = ids[i];
            if (res[e] >= 0 || ram[e] >= 0) continue;
            int j = 0;
            while (j < n && order[j] != e) ++j;
            if (j == n) {
                if (n >= room) { mapped |= bit(i); continue; }
                order[n++] = e;
                bytes += unit;
            }
            index[i] = j;
            read |= bit(i);
        }
        return true;
    }
    template<class Blobs>
    bool check(const int32_t* ids, const int32_t* res, const int32_t* ram, const bool* reading,
               const int* read_index, const int* read_experts, const Blobs& blobs, uint64_t unit) const noexcept {
        if (blobs.size() != size_t(n)) return false;
        uint64_t actual = 0;
        for (int j = 0; j < n; ++j) {
            if (read_experts[j] != order[j] || blobs[j].bytes != unit) return false;
            actual += blobs[j].bytes;
        }
        if (actual != bytes) return false;
        for (int i = 0; i < count; ++i) {
            const int e = ids[i];
            if (reading[i] != bool(read & bit(i)) || (reading[i] && read_index[i] != index[i])) return false;
            if ((res[e] < 0 && ram[e] < 0) != bool(mapped & bit(i))) return false;
        }
        return true;
    }
};

// Written after the array of v2 records. Victims are private membership bits; never print IDs.
struct Extra {
    uint64_t read, mapped, uses, threshold, claimed, victim[6];
    uint32_t unit, bytes, ordinal, vacancies;
};
static_assert(sizeof(Extra) == 104);
inline thread_local Extra* extras = nullptr;
inline Extra* row() noexcept {
    return tr::current && extras && tr::state.used ? &extras[tr::state.used-1] : nullptr;
}
inline void start(size_t slots) noexcept {
    const char* mode = std::getenv("BASALT_ISTA_SHADOW");
    if (slots != 1 || !mode || std::strcmp(mode, "synthetic-v1") || tr::state.data) return;
    tr::start(); // private directory, O_EXCL + no symlinks; patched basename
    if (!tr::state.data) return;
    extras = new (std::nothrow) Extra[tr::capacity]{};
    if (!extras) {
        close(tr::state.fd);
        delete[] tr::state.data;
        tr::state = {nullptr,-1,0,0};
    }
}
inline void stop() noexcept {
    auto& s = tr::state;
    if (!s.data || !extras) return;
    if (tr::current || tr::active) tr::reject();
    const size_t len = s.used * sizeof(tr::Record), more = s.used * sizeof(Extra);
    uint32_t check = 2166136261u;
    auto hash = [&](const void* data, size_t size) {
        const auto* p = static_cast<const unsigned char*>(data);
        for (size_t j = 0; j < size; ++j) check = (check ^ p[j]) * 16777619u;
    };
    hash(s.data, len);
    hash(extras, more);
    const tr::Header h{"ISTA094", sizeof(tr::Record), s.used, tr::capacity, s.rejected, check, sizeof(Extra)};
    if (tr::write_all(s.fd, &h, sizeof(h)) && tr::write_all(s.fd, s.data, len) && tr::write_all(s.fd, extras, more))
        (void) tr::write_all(s.fd, "END094\r\n", 8);
    close(s.fd);
    delete[] s.data;
    delete[] extras;
    extras = nullptr;
    s = {nullptr,-1,0,0};
    tr::current = nullptr;
}

inline thread_local Preview scratch{};
inline void before(bool supported, int layer, const int32_t* ids, int k, const int32_t* res,
                   const int32_t* ram, size_t vacant, uint64_t unit) noexcept {
    Extra* x = row();
    if (!x) return;
    scratch = {};
    if (!supported || layer != tr::current->layer || x->unit ||
        !scratch.predict(ids, k, res, ram, vacant, unit)) { tr::reject(); return; }
    x->unit = uint32_t(unit);
    x->bytes = uint32_t(scratch.bytes);
    x->read = scratch.read;
    x->mapped = scratch.mapped;
}
inline void evict(int v) noexcept {
    if (Extra* x = row()) {
        if (v < 0 || v >= experts || (x->victim[v/64] & bit(v%64))) tr::reject();
        else x->victim[v/64] |= bit(v%64);
    }
}
template<class Blobs>
inline void after(const int32_t* ids, const int32_t* res, const int32_t* ram, const bool* reading,
                  const int* indices, const int* order, const Blobs& blobs) noexcept {
    Extra* x = row();
    if (!x) return;
    if (!x->unit || !scratch.check(ids, res, ram, reading, indices, order, blobs, x->unit)) tr::reject();
    else x->ordinal = tr::state.used;
}
// Only file arrivals can be hypothetical diversions. A bit means the stock gate actually ran.
inline void promotion(int i, uint64_t Extra::*field) noexcept {
    Extra* x = row();
    if (x && i >= 0 && i < limit && (x->read & bit(i))) x->*field |= bit(i);
}
} // namespace ista_shadow
