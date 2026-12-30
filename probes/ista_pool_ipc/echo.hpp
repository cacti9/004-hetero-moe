#pragma once
// Linux x86-64, private anonymous synthetic fixture. One producer, one child.
#include <atomic>
#include <cerrno>
#include <csignal>
#include <cstring>
#include <new>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <unistd.h>

namespace ipc {
using Word = std::atomic<uint64_t>;
static_assert(Word::is_always_lock_free);
constexpr int width = 5120;
struct alignas(64) Slot {
  alignas(64) Word post{0};
  alignas(64) Word done{0};
  alignas(64) uint64_t generation = 0;
  int op = 0, rows = 0;
  alignas(64) float in[8 * width]{};
  alignas(64) float out[8 * width]{};
  uint64_t reply = 0;
  long long acquire = 0, ready = 0;
};
enum { Sleep = 1, Poll, Echo, Quit };
static long long now() { return ns(Clock::time_point{}, Clock::now()); }
static bool valid(const Slot &s, uint64_t seq) {
  return s.generation == seq &&
         ((s.op == Echo && s.rows > 0 && s.rows <= 8) ||
          ((s.op == Sleep || s.op == Poll || s.op == Quit) && s.rows == 0));
}
static int run(Slot &s, pid_t parent) {
  if (prctl(PR_SET_PDEATHSIG, SIGKILL) != 0 || getppid() != parent)
    return 10;
  cpu_set_t mask;
  CPU_ZERO(&mask);
  CPU_SET(31, &mask);
  if (sched_setaffinity(0, sizeof(mask), &mask) != 0 || sched_getcpu() != 31)
    return 11;
  alignas(64) float buffer[8 * width]{};
  bool idle = true;
  for (uint64_t i = 1;; ++i) {
    for (;;) {
      uint64_t n = s.post.load(std::memory_order_acquire);
      if (n == i)
        break;
      if (n != i - 1)
        return 12;
      if (idle)
        usleep(1000);
      else
        __builtin_ia32_pause();
    }
    auto t = now();
    if (!valid(s, i))
      return 13;
    int op = s.op;
    if (op == Echo) {
      if (idle)
        return 14;
      int len = s.rows * width;
      for (int j = 0; j < len; j++)
        buffer[j] = -s.in[j];
      // Opaque service proxy, not a simulation of kernel throughput.
      const auto until = now() + 400000;
      while (now() < until)
        __builtin_ia32_pause();
      std::memcpy(s.out, buffer, len * sizeof(float));
    } else
      idle = op == Sleep;
    s.acquire = t;
    s.ready = now();
    s.reply = i;
    s.done.store(i, std::memory_order_release);
    if (op == Quit)
      return 0;
  }
}

struct Sidecar {
  Slot *s = nullptr;
  pid_t pid = -1;
  uint64_t seq = 0;
  bool busy = false;
  long long start = 0;
  Sidecar() {
    auto mem = mmap(nullptr, sizeof(Slot), PROT_READ | PROT_WRITE,
                    MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    ck(mem != MAP_FAILED, "mapping");
    s = new (mem) Slot{};
    auto parent = getpid();
    pid = fork();
    if (pid == 0)
      _exit(run(*s, parent));
    ck(pid > 0, "fork");
  }
  Sidecar(const Sidecar &) = delete;
  ~Sidecar() {
    if (pid > 0) {
      kill(pid, SIGKILL);
      while (waitpid(pid, nullptr, 0) < 0 && errno == EINTR) {
      }
    }
    munmap(s, sizeof(Slot));
  }
  void post(int op, int rows = 0, const float *input = nullptr) {
    ck(!busy && s->done.load(std::memory_order_acquire) == seq, "credit");
    ck(op != Echo || (rows > 0 && rows <= 8 && input), "bad input");
    s->op = op;
    s->rows = rows;
    s->generation = ++seq;
    ck(valid(*s, seq), "command");
    if (op == Echo)
      std::memcpy(s->in, input, rows * width * sizeof(float));
    busy = true;
    start = now();
    s->post.store(seq, std::memory_order_release);
  }
  bool visible() {
    ck(busy, "no pending");
    auto n = s->done.load(std::memory_order_acquire);
    ck(n == seq || n == seq - 1, "bad completion");
    return n == seq;
  }
  void take(float *output = nullptr) {
    while (!visible()) {
      ck(now() - start < 2000000000LL, "reply timeout");
      __builtin_ia32_pause();
    }
    ck(s->reply == seq && valid(*s, seq) && s->acquire >= start &&
           s->ready >= s->acquire && s->ready <= now(),
       "stale result");
    if (s->op == Echo) {
      ck(output && s->ready - s->acquire >= 400000, "short echo");
      std::memcpy(output, s->out, s->rows * width * sizeof(float));
    }
    busy = false;
  }
  void mode(int op) {
    post(op);
    take();
  }
  void close() {
    mode(Quit);
    int status = 0;
    auto ret = waitpid(pid, &status, 0);
    ck(ret == pid, "waitpid");
    pid = -1;
    ck(WIFEXITED(status) && WEXITSTATUS(status) == 0, "failed child");
  }
};
static void tests() {
  auto rejects = [](auto f) {
    try {
      f();
    } catch (const std::runtime_error &) {
      return;
    }
    ck(false, "negative control");
  };
  Slot bad{};
  bad.generation = 1;
  bad.op = Echo;
  bad.rows = 9;
  ck(!valid(bad, 1), "bad width");
  bad.rows = 1;
  ck(!valid(bad, 2), "bad seq");
  Sidecar q;
  q.mode(Poll);
  std::vector<float> x(8 * width, 42.f), y(8 * width);
  rejects([&] { q.post(Echo, 9, x.data()); });
  for (int i = 1; i <= 8; i++) {
    x[0] = float(i);
    q.post(Echo, i, x.data());
    rejects([&] { q.post(Echo, 1, x.data()); });
    q.take(y.data());
    ck(y[0] == -x[0] && y[i * width - 1] == -42.f, "echo");
    rejects([&] { q.take(y.data()); });
  }
  q.close();
  {
    Sidecar r;
    r.mode(Poll);
    r.post(Echo, 1, x.data());
    const auto end = now() + 1000000000;
    while (!r.visible())
      ck(now() < end, "late");
    r.s->reply--;
    rejects([&] { r.take(y.data()); });
  }
  {
    Sidecar r;
    r.mode(Poll);
    ck(kill(r.pid, SIGKILL) == 0, "fault injection");
    int status = 0;
    ck(waitpid(r.pid, &status, 0) == r.pid && WIFSIGNALED(status),
       "child death");
    r.pid = -1;
    r.post(Echo, 1, x.data());
    r.start -= 2000000001LL;
    rejects([&] { r.take(y.data()); });
  }
}
} // namespace ipc
