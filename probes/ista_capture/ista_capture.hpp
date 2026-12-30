#pragma once
// T090: Linux only, one request thread. Never ship in the normal engine.
#include <bit>
#include <cerrno>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <linux/magic.h>
#include <linux/openat2.h>
#include <new>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <unistd.h>

namespace ista_capture {
constexpr int N = 5120, K = 6, windows = 12, layers[] = {0,4,14,21,31,36};
constexpr int per = sizeof(layers)/sizeof(int), count = windows * per;
struct Record {
    uint32_t window, layer, width, gpu_mask;
    int32_t ids[K];
    float weights[K], x[N], y[K][N];
};
struct Header { char magic[8]; uint32_t size, records, checksum, reserved; };
static_assert(std::endian::native == std::endian::little && sizeof(Header) == 24 && sizeof(Record) == 143424);
static_assert(count * sizeof(Record) < 16*1024*1024);
struct State {
    Record* data = nullptr;
    int dir = -1, used = 0, ordinal = 0, width = 0, visits = 0;
    bool active = false, bad = false;
};
inline thread_local State s{};
constexpr char name[] = "ista-anchors-v1.bin";
inline bool private_dir(int d) noexcept {
    struct stat st{};
    struct statfs fs{};
    if (fstat(d,&st) || st.st_uid != geteuid() || (st.st_mode & 07777) != 0700 ||
        !S_ISDIR(st.st_mode) || fstatfs(d,&fs)) return false;
    switch (fs.f_type) {
        case EXT4_SUPER_MAGIC: case XFS_SUPER_MAGIC: case BTRFS_SUPER_MAGIC: case TMPFS_MAGIC: return true;
        default: return false;
    }
}
inline bool start() noexcept {
    const char* path = std::getenv("BASALT_ISTA_CAPTURE_DIR");
    if (!path) return true;
    if (*path != '/' || s.data) return false;
    open_how how{};
    how.flags = O_DIRECTORY | O_PATH | O_CLOEXEC;
    how.resolve = RESOLVE_NO_SYMLINKS;
    const int d = (int)syscall(SYS_openat2,AT_FDCWD,path,&how,sizeof(how));
    if (d < 0) return false;
    struct stat st{};
    if (!private_dir(d) || !fstatat(d,name,&st,AT_SYMLINK_NOFOLLOW) || errno != ENOENT) { close(d); return false; }
    s.data = new (std::nothrow) Record[count]{};
    if (!s.data) { close(d); return false; }
    s.dir = d;
    return true;
}
inline bool write_all(int fd, const void* data, size_t len) noexcept {
    auto* p = static_cast<const unsigned char*>(data);
    while (len) {
        const ssize_t n = write(fd,p,len);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return false;
        len -= (size_t)n; p += n;
    }
    return true;
}
inline bool stop(bool clean) noexcept {
    if (!s.data) return true;
    bool ok = false;
    if (clean && !s.bad && !s.active && s.used == count && s.ordinal == windows && private_dir(s.dir)) {
        const int f = openat(s.dir,name,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        if (f >= 0) {
            struct stat st{};
            const size_t len = sizeof(Record)*count;
            const auto* p = reinterpret_cast<const unsigned char*>(s.data);
            uint32_t a = 1, b = 0; // Adler-32: integrity against accidental damage only
            for (size_t i=0; i<len; ++i) { a=(a+p[i])%65521; b=(b+a)%65521; }
            Header h{"ISTA090",sizeof(Record),count,(b<<16)|a,0};
            ok = !fstat(f,&st) && st.st_uid == geteuid() && S_ISREG(st.st_mode) && st.st_nlink == 1 &&
                (st.st_mode & 07777) == 0600 && write_all(f,&h,sizeof h) && write_all(f,p,len) &&
                write_all(f,"END090\r\n",8) && !fsync(f);
            if (close(f)) ok = false;
        }
    }
    close(s.dir);
    // A failed CUDA drain may leave DMA outstanding; quarantine until process teardown.
    if (!s.bad) delete[] s.data;
    s = {};
    return ok;
}
struct Window {
    template<class Slots,class Win> Window(const Slots& slots, const Win& w) noexcept {
        if (!s.data || s.bad || s.ordinal == windows || w.reading) return;
        if (slots.size()!=1 || slots[0].windows != s.ordinal || w.d.n_tokens<1 || w.d.n_tokens>8 ||
            (w.d.n_tokens>1 && !w.d.row_tokens)) { s.bad=true; return; }
        ++s.ordinal;
        s.width = w.d.n_tokens;
        s.visits = 0;
        s.active = true;
    }
    ~Window() {
        if (s.active && (s.visits!=40 || s.used!=s.ordinal*per)) s.bad=true;
        s.active=false;
    }
};
// Called *after* host word release and before staging is recycled. Select CPU/GPU by
// the exact row pointers consumed by the reduction, not original lookup placement.
template<class Geo, class Layer, class Transfer>
bool visit(int il, int width, bool solo, const Geo& g, const Layer& el,
           const int32_t* ids, const float* x, const float* weights, const float* const* rp,
           const float* gpu, const float* mapped, const float* host, Transfer transfer) noexcept {
    if (!s.active || s.bad || il != s.visits++ || width != s.width || !solo) return false;
    if (s.used == s.ordinal*per || il != layers[s.used%per]) return true;
    if (g.n_layers!=40 || g.n_used!=K || g.n_expert!=384 || g.n_embd!=N || g.n_ff_exp!=2304 ||
        g.weight_scale!=1.5f || g.clamp_exp[il]!=10.f || el.has_per_expert() || el.gu_type!=19 ||
        el.d_type!=19 || el.blob_bytes!=6912000 || !gpu || !mapped || !host) return false;
    auto& r = s.data[s.used];
    r.window=s.ordinal; r.layer=il; r.width=width;
    std::memcpy(r.x,x,sizeof r.x);
    for (int k=0; k<K; ++k) {
        if (ids[k]<0 || ids[k]>=384) return false;
        for (int j=0; j<k; ++j) if (ids[j]==ids[k]) return false;
        r.ids[k]=ids[k];
        if (rp[k]==gpu+k*N) r.gpu_mask |= 1u<<k;
        else if (rp[k]==mapped+k*N) std::memcpy(r.y[k],host+k*N,sizeof r.y[k]);
        else return false;
    }
    if (!transfer(r,weights,gpu)) return false;
    ++s.used;
    return true;
}
} // namespace ista_capture
