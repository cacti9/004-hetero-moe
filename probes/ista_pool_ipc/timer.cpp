#include "basalt/kernels/cpu/pool.hpp"
#define GGML_COMMON_DECL_CPP
#include "basalt/ggml/ggml_common.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <sched.h>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
using namespace basalt::kernels::cpu;
using Clock = std::chrono::steady_clock;
static void ck(bool b, const char *s) {
  if (!b)
    throw std::runtime_error(s);
}
static uint32_t rng(uint32_t &s) {
  s ^= s << 13;
  s ^= s >> 17;
  s ^= s << 5;
  return s;
}
static uint64_t hash(const void *p, size_t n) {
  auto b = (const uint8_t *)p;
  uint64_t h = 14695981039346656037ULL;
  while (n--)
    h = (h ^ *b++) * 1099511628211ULL;
  return h;
}
static long long ns(Clock::time_point a, Clock::time_point b) {
  return std::chrono::duration_cast<std::chrono::nanoseconds>(b - a).count();
}
#include "echo.hpp"
struct Row {
  int trace, sole, tt;
  std::vector<int> w;
  size_t offset;
};
static std::vector<Row> parse(const char *path) {
  std::ifstream in(path);
  ck(bool(in), "cannot open shapes");
  std::vector<Row> rows;
  std::string line;
  size_t off = 0;
  while (std::getline(in, line)) {
    ck(rows.size() < 512, "too many rows");
    std::istringstream s(line);
    int index, trace, sole, tt, n;
    ck(bool(s >> index >> trace >> sole >> tt >> n), "malformed row");
    ck(index == (int)rows.size() && (trace == 99 || trace == 73) &&
           (sole == 0 || sole == 1) && tt >= 1 && tt <= 8 && n >= 0 && n <= 47,
       "invalid row fields");
    Row r{trace, sole, tt, {}, off};
    for (int i = 0; i < n; i++) {
      int w;
      ck(bool(s >> w) && w >= 1 && w <= 8, "invalid RAM width");
      r.w.push_back(w);
    }
    int total = tt;
    for (auto v : r.w)
      total += v;
    ck(total <= 48, "row limit");
    std::string extra;
    ck(!(s >> extra), "extra row field");
    off += n;
    rows.push_back(r);
  }
  ck(!in.bad() && rows.size() == 512, "expected exactly 512 rows");
  return rows;
}
int main(int argc, char **argv) {
  try {
    bool test = argc == 3 && std::string(argv[1]) == "--test";
    bool full = argc == 4 && std::string(argv[1]) == "--full";
    ck(test || full,
       "usage: timer --test OUTPUTDIR | --full shapes.txt OUTPUTDIR");
    std::vector<Row> rows;
    if (full)
      rows = parse(argv[2]);
    else {
      size_t off = 0;
      for (int i = 0; i < 4; i++) {
        Row r{99, i % 2, 1 + i, {}, off};
        if (i == 1)
          r.w = {1};
        if (i == 2)
          r.w = {2, 1};
        if (i == 3)
          r.w = {2};
        off += r.w.size();
        rows.push_back(r);
      }
    }
    std::string root = argv[full ? 3 : 2];
    ck(std::filesystem::is_directory(root) && std::filesystem::is_empty(root),
       "output directory must exist and be empty");
    cpu_set_t cpus;
    ck(sched_getaffinity(0, sizeof(cpus), &cpus) == 0, "affinity");
    for (int i = 0; i < CPU_SETSIZE; i++)
      ck(bool(CPU_ISSET(i, &cpus)) == (i < 16),
         "affinity must be exactly CPUs 0-15");
    if (test)
      ipc::tests();
    ipc::Sidecar child;
    child.mode(ipc::Sleep);
    NativeFmt f;
    std::string err;
    ck(native_fmt(19, 19, 5120, 2304, f, err, 10), "native_fmt");
    ck(f.bytes == 6912000 && f.up_off == 2304000 && f.down_off == 4608000,
       "layout");
    std::ofstream csv(root + "/raw.csv"), meta(root + "/metadata.txt");
    ck(csv && meta, "output open");
    csv << "sequence,pass,arm,phase,row,trace,sole,tt_width,n_ram,ids,widths,"
           "post_ns,cpu_ns,retire_ns,total_ns,visible,wake_ns,work_ns,hashes\n";
    meta << "mode=" << (test ? "test" : "full")
         << "\nworkers=15 caller=1\nblob_count=" << (test ? 4 : 96)
         << "\nblob_bytes=" << f.bytes << "\ntarget_delay_ns=400000\n";
    int count = test ? 4 : 96;
    std::vector<std::vector<uint8_t>> blobs(count);
    uint32_t s = 1234567;
    for (auto &b : blobs) {
      b.resize(f.bytes);
      for (size_t p = 0; p < b.size(); p += 50) {
        unsigned d = 0x0a00 + (rng(s) % 0x400);
        b[p] = d & 255;
        b[p + 1] = d >> 8;
        for (int j = 2; j < 50; j++)
          b[p + j] = uint8_t(rng(s));
      }
    }
    std::vector<uint64_t> bh;
    for (auto &b : blobs)
      bh.push_back(hash(b.data(), b.size()));
    std::vector<std::vector<uint64_t>> expected(rows.size());
    std::vector<bool> seen(rows.size());
    uint64_t seq = 0;
    {
      ExpertPool pool(15, PoolAffinity::All);
      ck(pool.workers() == 15 && pool.active_workers() == 15, "pool geometry");
      for (const auto &e :
           std::filesystem::directory_iterator("/proc/self/task")) {
        std::ifstream st(e.path() / "status");
        std::string line;
        meta << "task=" << e.path().filename().string() << "\n";
        while (std::getline(st, line))
          if (line.rfind("Cpus_allowed_list:", 0) == 0)
            meta << line << "\n";
      }
      std::vector<float> input(8 * ipc::width), result(8 * ipc::width + 2);
      auto visit = [&](int pass, char arm, bool warm, int ri) {
        const Row &r = rows[ri];
        int n = r.w.size();
        std::array<std::array<std::vector<block_q8_K>, 8>, 8> acts;
        std::vector<float> x(5120);
        for (int w = 1; w <= 8; w++) {
          if (std::find(r.w.begin(), r.w.end(), w) == r.w.end())
            continue;
          for (int t = 0; t < w; t++) {
            uint32_t seed = 0x1234567u + ri * 1009u + w * 83u + t * 13u;
            for (auto &v : x)
              v = (int(rng(seed) % 2001) - 1000) / 1000.f;
            acts[w - 1][t].resize(20);
            native_quant_act(f, x.data(), acts[w - 1][t].data());
          }
        }
        std::vector<uint64_t> act_hashes;
        for (auto &by_width : acts)
          for (auto &act : by_width)
            if (!act.empty())
              act_hashes.push_back(
                  hash(act.data(), act.size() * sizeof(block_q8_K)));
        std::vector<ExpertJobMulti> jobs(n);
        std::vector<std::vector<std::vector<float>>> out(n);
        std::string ids, widths;
        for (int j = 0; j < n; j++) {
          int id = (r.offset + j) % count, w = r.w[j];
          if (j) {
            ids += ':';
            widths += ':';
          }
          ids += std::to_string(id);
          widths += std::to_string(w);
          jobs[j].blob = blobs[id].data();
          jobs[j].nt = w;
          out[j].resize(w);
          for (int t = 0; t < w; t++) {
            out[j][t].assign(5122, 123456.f);
            jobs[j].nact[t] = acts[w - 1][t].data();
            jobs[j].out[t] = out[j][t].data() + 1;
          }
        }
        const int len = r.tt * ipc::width;
        for (int k = 0; k < len; k++)
          input[k] = float(k + 1 + seq);
        std::fill_n(result.begin(), len + 2, 123456.f);
        const bool echo = arm == 'C';
        auto a = Clock::now();
        if (echo)
          child.post(ipc::Echo, r.tt, input.data());
        auto b = Clock::now();
        bool held = n && pool.start_split_multi_native(f, jobs.data(), n);
        if (held)
          pool.finish_split_multi_native();
        bool visible = echo && child.visible();
        auto c = Clock::now();
        if (echo)
          child.take(result.data() + 1);
        auto d = Clock::now();
        ck(!n || held, "start did not hold gate");
        long long wake = 0, work = 0;
        if (echo) {
          wake = child.s->acquire - child.start;
          work = child.s->ready - child.s->acquire;
          ck(result[0] == 123456.f && result[len + 1] == 123456.f,
             "scatter guard");
          for (int k = 0; k < len; k++)
            ck(result[k + 1] == -input[k], "echo data");
        }
        size_t ai = 0;
        for (auto &by_width : acts)
          for (auto &act : by_width)
            if (!act.empty())
              ck(hash(act.data(), act.size() * sizeof(block_q8_K)) ==
                     act_hashes[ai++],
                 "activation modified");
        std::vector<uint64_t> hashes;
        std::string hs;
        for (int j = 0; j < n; j++)
          for (auto &o : out[j]) {
            ck(o.front() == 123456.f && o.back() == 123456.f, "output guard");
            for (int k = 1; k <= 5120; k++)
              ck(std::isfinite(o[k]), "nonfinite output");
            auto h = hash(o.data() + 1, 5120 * sizeof(float));
            hashes.push_back(h);
            if (!hs.empty())
              hs += ':';
            hs += std::to_string(h);
          }
        if (seen[ri])
          ck(expected[ri] == hashes, "output mismatch across visits");
        else {
          expected[ri] = hashes;
          seen[ri] = true;
        }
        csv << seq++ << ',' << pass << ',' << arm << ','
            << (warm ? "warm" : "measure") << ',' << ri << ',' << r.trace << ','
            << r.sole << ',' << r.tt << ',' << n << ',' << ids << ',' << widths
            << ',' << ns(a, b) << ',' << ns(b, c) << ',' << ns(c, d) << ','
            << ns(a, d) << ',' << visible << ',' << wake << ',' << work << ','
            << hs << '\n';
        ck(bool(csv), "csv write");
      };
      const char arms[] = {'A', 'B', 'C', 'C', 'B', 'A'};
      for (int p = 0; p < 6; p++) {
        child.mode(arms[p] == 'A' ? ipc::Sleep : ipc::Poll);
        int warm = test ? 2 : 16;
        for (int i = 0; i < warm; i++)
          visit(p, arms[p], true, i % rows.size());
        for (int i = 0; i < (int)rows.size(); i++)
          visit(p, arms[p], false, i);
      }
    }
    child.close();
    for (int i = 0; i < count; i++)
      ck(hash(blobs[i].data(), blobs[i].size()) == bh[i], "blob modified");
    meta << "status=PASS\n";
    ck(bool(meta), "metadata write");
    return 0;
  } catch (const std::exception &e) {
    fprintf(stderr, "FAIL: %s\n", e.what());
    return 1;
  }
}
