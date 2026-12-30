#ifndef ISTA_VARIABLE_CAPS_HPP
#define ISTA_VARIABLE_CAPS_HPP

#include <array>
#include <cstdint>
#include <limits>
#include <stdexcept>

// Offline arithmetic only. Rank is a position in a caller-supplied ordering,
// not an expert ID; the caller must independently validate that ordering.
namespace ista_variable_caps {
constexpr std::size_t layers = 40, experts = 384;
constexpr std::uint64_t mib = 1024ULL * 1024, alignment = 2 * mib;
using Caps = std::array<int, layers>;
using Sizes = std::array<std::uint64_t, layers>;
inline constexpr Sizes pinned_blob_bytes = {
  6912000,6912000,6912000,6912000,6912000,7188480,7649280,7649280,
  8386560,7649280,7649280,8386560,7649280,7649280,6912000,6912000,
  7649280,6912000,7649280,6912000,8386560,6912000,6912000,7188480,
  8017920,9123840,7649280,7649280,7649280,7649280,7649280,6912000,
  7188480,6912000,6912000,6912000,6912000,7188480,8202240,9861120
};
inline std::uint64_t add(std::uint64_t a, std::uint64_t b) {
  if (b > std::numeric_limits<std::uint64_t>::max() - a) throw std::overflow_error("addition");
  return a + b;
}
inline std::uint64_t multiply(std::uint64_t a, std::uint64_t b) {
  if (a && b > std::numeric_limits<std::uint64_t>::max() / a) throw std::overflow_error("multiplication");
  return a * b;
}
inline std::uint64_t round_up(std::uint64_t n, std::uint64_t unit) {
  if (!unit) throw std::invalid_argument("zero alignment");
  auto r = n % unit;
  return r ? add(n, unit-r) : n;
}
struct Charge { std::uint64_t raw, padded; };
inline Charge charge(std::uint64_t count, std::uint64_t size) {
  auto raw = multiply(add(count, 1), size); // one spare per layer
  return {raw, round_up(raw, alignment)};
}
// Also testable with synthetic values. Both dimensions must fit and be tight.
inline void check_budget(Charge candidate, Charge baseline, std::uint64_t slack = 16*mib) {
  if (candidate.raw > baseline.raw || candidate.padded > baseline.padded)
    throw std::invalid_argument("over baseline");
  if (baseline.raw-candidate.raw > slack || baseline.padded-candidate.padded > slack)
    throw std::invalid_argument("excess slack");
}
enum class Placement { primary, ram, file };
class Plan {
 public:
  Plan(const Sizes& blob_bytes, int primary, int uniform_ram, int peer, const Caps& caps)
      : caps_(caps), primary_(primary) {
    if (blob_bytes != pinned_blob_bytes || primary < 30 || primary > 33 || uniform_ram != 204 || peer != 0)
      throw std::invalid_argument("unsupported geometry or baseline");
    for (std::size_t l=0; l<layers; ++l) {
      if (caps[l] < 150 || caps[l] > 222 || primary + caps[l] > static_cast<int>(experts))
        throw std::invalid_argument("invalid cap");
      files_[l] = static_cast<int>(experts) - primary - caps[l];
      auto c = charge(static_cast<std::uint64_t>(caps[l]), blob_bytes[l]);
      auto b = charge(204, blob_bytes[l]);
      raw_[l] = c.raw; padded_[l] = c.padded;
      total_.raw = add(total_.raw,c.raw); total_.padded = add(total_.padded,c.padded);
      baseline_.raw = add(baseline_.raw,b.raw); baseline_.padded = add(baseline_.padded,b.padded);
    }
    check_budget(total_, baseline_);
  }
  const Caps& caps() const noexcept { return caps_; }
  const Caps& file_counts() const noexcept { return files_; }
  const Sizes& raw_by_layer() const noexcept { return raw_; }
  const Sizes& padded_by_layer() const noexcept { return padded_; }
  const Charge& total() const noexcept { return total_; }
  const Charge& baseline() const noexcept { return baseline_; }
  int primary_count() const noexcept { return primary_; }
  static constexpr int spare_per_layer() noexcept { return 1; }
  Placement placement(std::size_t layer, std::size_t rank) const {
    if (layer >= layers || rank >= experts) throw std::out_of_range("layer or rank");
    if (rank < static_cast<std::size_t>(primary_)) return Placement::primary;
    if (rank < static_cast<std::size_t>(primary_ + caps_[layer])) return Placement::ram;
    return Placement::file;
  }
 private:
  Caps caps_{}, files_{};
  Sizes raw_{}, padded_{};
  Charge total_{0,0}, baseline_{0,0};
  int primary_;
};
} // namespace ista_variable_caps
#endif
