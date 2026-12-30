// Offline link check only. Both arms select this probe's compute kernel.
#include "../down_reuse/factory.cpp"

namespace down_handoff {
down_reuse::Pair build(d::MeshDevice& dev, const std::string& lab_root) {
    return down_reuse::build(dev,lab_root+"/probes/down_handoff/kernels");
}
} // namespace down_handoff
