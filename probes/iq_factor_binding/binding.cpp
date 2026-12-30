// Only translation unit for the link proof. No runner or queue submissions.
#include "../iq_factor_preflight/adapter.cpp"
#include "llrt/tt_memory.h"
#include "images.hpp"

namespace binding {
using Device=preflight::d::MeshDevice;
struct Retained {
    diag::Work work;
    preflight::Handles handles;
};
// Exact pinned T112 function body with handle retention; see build.py.
#include "retained.inc"

struct Evidence {
    Retained retained;
    preflight::Snapshot snapshot;
    Images images;
};
static Images export_images(const Retained& run,const preflight::Snapshot& s) {
    preflight::verify(s);
    require(run.work.launch && run.work.launch->get_programs().size()==1 &&
            preflight::ptr(run.work.launch.get())==s.workload,"workload identity");
    auto& impl=run.work.launch->get_programs().begin()->second.impl();
    require(preflight::ptr(&impl)==s.program,"program identity");
    return capture(s.kernels,s.build_key,run.handles,[&](auto h){return impl.get_kernel(h);});
}
Evidence prepare_and_export(Device& dev,const preflight::Policy& policy) {
    auto run=build_retained(dev,policy.kernel_dir,policy.rows);
    auto s=preflight::prepare_once(dev,run.work,policy,run.handles);
    auto images=export_images(run,s);
    return {std::move(run),std::move(s),std::move(images)};
}
void recheck(Device& dev,Evidence& e) {
    preflight::recheck(dev,e.retained.work,e.snapshot,e.retained.handles);
    unchanged(e.images,export_images(e.retained,e.snapshot));
}
} // namespace binding
