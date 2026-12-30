// SPDX-License-Identifier: Apache-2.0
// Device indices in the peer are logical slots, never Linux minors.
#pragma once
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include "ioctl.h"

namespace p150_serial {
namespace fs = std::filesystem;
inline constexpr auto A = "0000040331924050";
inline constexpr auto B = "000004033192413D";
inline void ensure(bool ok, const std::string &msg) {
    if (!ok) throw std::runtime_error("P150 binding: " + msg);
}
inline std::vector<std::string> requested() {
    const char *value = std::getenv("BASALT_BH_SERIALS");
    ensure(value && *value, "BASALT_BH_SERIALS required");
    std::string s(value);
    if (s == A) return {A};
#ifdef P150_QUALIFY_B
    if (s == B) return {B};
#endif
#if defined(P150_QUALIFY_B) || defined(P150_DUAL)
    if (s == std::string(A) + "," + B) return {A,B};
#endif
    throw std::runtime_error("P150 binding: unapproved, malformed or duplicate serial list");
}
inline std::string attr(const fs::path &p) {
    std::string line;
    std::ifstream in(p);
    ensure(bool(std::getline(in,line)) && !line.empty(), "cannot read " + p.string());
    return line;
}
struct Binding {
    std::string serial, path, bdf;
    dev_t rdev, dev;
    ino_t ino;
    bool operator==(const Binding &) const = default;
};
inline Binding find(const std::string &serial) {
    fs::path card;
    for (const auto &entry : fs::directory_iterator("/sys/class/tenstorrent")) {
        auto name = entry.path().filename().string();
        if (!name.starts_with("tenstorrent!")) continue;
        if (attr(entry.path()/"tt_serial") != serial) continue;
        ensure(card.empty(), "duplicate " + serial);
        card = entry.path();
    }
    ensure(!card.empty() && attr(card/"tt_card_type") == "p150a", "missing or wrong type " + serial);
    auto idx = card.filename().string().substr(sizeof("tenstorrent!")-1);
    ensure(!idx.empty() && idx.find_first_not_of("0123456789") == std::string::npos, "bad minor");
    const std::string path = "/dev/tenstorrent/" + idx;
    struct stat st{};
    ensure(!::lstat(path.c_str(), &st) && S_ISCHR(st.st_mode), "not a device " + path);
    const auto num = std::to_string(major(st.st_rdev)) + ":" + std::to_string(minor(st.st_rdev));
    ensure(attr(card/"dev") == num && fs::equivalent(card,"/sys/dev/char/"+num), "dev mismatch " + path);
    return {serial,path,fs::canonical(card/"device").filename().string(),st.st_rdev,st.st_dev,st.st_ino};
}
inline Binding resolve(unsigned slot) {
    auto ids = requested();
    ensure(slot < ids.size(), "unrequested slot");
    // Validate the complete set before opening even the first device.
    std::vector<Binding> nodes;
    for (auto &id : ids) nodes.push_back(find(id));
    if (nodes.size()==2) ensure(nodes[0].rdev!=nodes[1].rdev && nodes[0].bdf!=nodes[1].bdf, "aliased cards");
    return nodes.at(slot);
}
struct File {
    int fd;
    ~File() { if (fd>=0) ::close(fd); }
    bool matches(const Binding &b) const {
        struct stat st{};
        return fd>=0 && !::fstat(fd,&st) && S_ISCHR(st.st_mode) && st.st_rdev==b.rdev && st.st_dev==b.dev && st.st_ino==b.ino;
    }
};
inline int open_slot(unsigned slot) {
    const auto b = resolve(slot);
    // Pin the validated dentry without invoking the driver. Re-check the live mapping
    // on both sides of open, then match the KMD-reported PCI address before any writes.
    File anchor{::open(b.path.c_str(),O_PATH|O_CLOEXEC|O_NOFOLLOW)};
    ensure(anchor.matches(b) && resolve(slot)==b, "changed before open");
    File handle{::open(("/proc/self/fd/"+std::to_string(anchor.fd)).c_str(),O_RDWR|O_CLOEXEC|O_EXCL|O_NONBLOCK)};
    ensure(handle.matches(b) && resolve(slot)==b, "open failed or device changed");
    tenstorrent_get_device_info info{};
    info.in.output_size_bytes=sizeof(info.out);
    ensure(!::ioctl(handle.fd,TENSTORRENT_IOCTL_GET_DEVICE_INFO,&info) && info.out.device_id==0xb140, "not Blackhole");
    char bdf[32];
    const auto bus=info.out.bus_dev_fn;
    std::snprintf(bdf,sizeof(bdf),"%04x:%02x:%02x.%x",info.out.pci_domain,bus>>8,(bus>>3)&31,bus&7);
    ensure(b.bdf==bdf && resolve(slot)==b, "PCI identity changed");
    std::fprintf(stderr,"BH bound slot=%u serial=%s node=%s pci=%s\n",slot,b.serial.c_str(),b.path.c_str(),bdf);
    int fd=handle.fd; handle.fd=-1;
    return fd;
}
} // namespace p150_serial
