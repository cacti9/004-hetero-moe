#pragma once
#include "serial.hpp"
#include "provider.hpp"   // original inert T158 verified_binding
namespace t166 {
// Separate keys-only trust root, never a successful empty subset. Future
// implementation must authenticate the opened pack and ordered selection.
inline Selection verified_keys(const basalt::models::deepseek41::Pack&) noexcept { return {}; }
inline bool bind(const basalt::models::deepseek41::Pack& pack, std::string& err) {
    if (!run.claim()) { err="T166: process already claimed"; return false; }
    if constexpr (mode==Mode::StepStock) return run.open(mode,verified_keys(pack),{},err);
    constexpr Arm arm=mode==Mode::ShadowI ? Arm::I : Arm(int(mode));
    return run.open(mode,{},verified_binding(pack,arm),err);
}
}
