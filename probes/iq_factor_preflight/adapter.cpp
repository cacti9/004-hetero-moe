// Compile/link proof only. No entry point, mesh creation, queue submission or dispatch.
#include "verify.hpp"
#include "../iq_factor_diag/factory.hpp"
#include <tt-metalium/experimental/program_preparation.hpp>
#include <tt-metalium/execution/mesh_command_queue.hpp>
#include <internal/service/service_core_manager.hpp>
#include "impl/internal/service/service_core_manager_impl.hpp"
#include "impl/context/metal_env_impl.hpp"
#include "impl/context/metal_context.hpp"
#include "distributed/mesh_device_impl.hpp"
#include "distributed/mesh_workload_impl.hpp"
#include "impl/program/program_impl.hpp"
#include "impl/kernels/kernel.hpp"
#include "impl/buffers/circular_buffer.hpp"
#include "impl/allocator/allocator.hpp"
#include "jit_build/build_env_manager.hpp"
#include "llrt/rtoptions.hpp"

namespace preflight {
namespace m=tt::tt_metal;
namespace d=m::distributed;
using Handles=std::array<m::KernelHandle,3>; // retained CreateKernel results, in factory order
static U ptr(const void* p) {return reinterpret_cast<uintptr_t>(p);}
static m::Program& check(d::MeshDevice& dev,diag::Work& w,const Policy& p) {
    auto& opt=dev.impl().metal_env().get_rtoptions();
    guard(p,{opt.get_sanitizer_settings().enabled,opt.get_watcher_enabled(),opt.get_lightweight_kernel_asserts(),
             opt.get_llk_asserts(),opt.get_watcher_noc_sanitize_linked_transaction(),opt.get_watcher_hash(),
             opt.get_sanitizer_hash(),opt.get_watcher_disabled_features()});
    require(opt.get_fast_dispatch() && !opt.get_mock_enabled() && opt.get_target_device()==tt::TargetDevice::Silicon,
            "dispatch/backend");
    require(dev.is_initialized() && dev.shape().mesh_size()==1 && dev.num_devices()==1 &&
            dev.get_device_ids()==d::DeviceIds{p.chip} && dev.arch()==tt::ARCH::BLACKHOLE && dev.num_hw_cqs()==1,
            "inactive/wrong target");
    auto& ctx=dev.impl().metal_context();
    require(!ctx.get_service_core_manager().impl().has_any_claims(),"service claims");
    auto& q=dev.mesh_command_queue();
    require(q.device()==&dev && q.id()==0 && !q.trace_id() && !dev.get_trace_buffers_size(),"queue/trace");
    const auto& env=ctx.build_env_manager().get_device_build_env(dev.build_id());
    require(env.build_env.get_out_kernel_root_path()==p.cache_root,"wrong JIT root");
    require(w.launch && w.launch->get_programs().size()==1,"workload count");
    auto& [range,prog]=*w.launch->get_programs().begin();
    require(range==d::MeshCoordinateRange(dev.shape()) && prog.impl().get_context_id()==dev.impl().get_context_id(),"program scope");
    return prog;
}

Snapshot inspect(d::MeshDevice& dev,diag::Work& w,const Policy& p,const Handles& handles) {
    using namespace tt;
    using namespace tt::tt_metal;
    auto& prog=check(dev,w,p);
    auto& impl=prog.impl();
    require(w.launch->impl().fits_kernel_config_window() && dev.allocator(),"allocator/window");
    const auto& a=dev.allocator()->impl().get_config();
    require(a.worker_l1_size>a.l1_small_size && a.compute_grid.contains(CoreCoord{0,0}),"worker allocation");
    auto& ctx=dev.impl().metal_context();
    const auto& env=ctx.build_env_manager().get_device_build_env(dev.build_id());
    Snapshot s{p,ptr(&dev),ptr(&dev.mesh_command_queue()),ptr(w.launch.get()),ptr(&impl),
               U(impl.get_context_id().get()),env.build_key(),a.l1_unreserved_base,a.worker_l1_size-a.l1_small_size};
    CoreCoord core{0,0}; CoreRangeSet only{CoreRange{core}};
    const diag::Buffer buffers[]={w.x,w.v,w.side,w.trace,w.y};
    require(impl.circular_buffers().size()==5,"CB count");
    for(const auto& cb:impl.circular_buffers()) {
        require(cb && cb->buffer_indices().size()==1,"CB indices");
        auto id=*cb->buffer_indices().begin();
        unsigned i=0;
        while(i<5 && spec[i].id!=id) ++i;
        require(i<5 && !s.bindings[i].cb_ptr && cb->tile(id).has_value(),"duplicate/unknown CB or missing tile");
        require(cb->config().page_sizes().at(id)==spec[i].page,"CB page missing/invalid");
        const auto& t=cb->tile(id).value();
        const auto& b=buffers[i];
        require(b && b->device()==&dev && b->is_allocated(),"buffer missing");
        auto* local=b->get_reference_buffer();
        const auto& cfg=b->device_local_config();
        s.bindings[i]={id,cb->id(),cb->config_generation(),ptr(cb.get()),cb->address(),cb->size(),cb->page_size(id),
            cb->num_pages(id),U(cb->data_format(id)),t.get_height(),t.get_width(),t.get_num_faces(),t.get_face_shape()[0],
            t.get_face_shape()[1],t.get_partial_face(),ptr(b.get()),b->unique_id().value(),b->address(),b->size(),b->page_size(),b->num_pages(),
            cb->core_ranges()==only && !cb->globally_allocated() && !cb->is_global_circular_buffer() &&
            cb->remote_buffer_indices().empty() && cb->local_buffer_indices()==cb->buffer_indices(),
            !cb->unpack_face_geometry(id) && !t.get_narrow_tile() && !t.get_transpose_within_face() && !t.get_transpose_of_faces(),
            b->replicated_config().size==b->size() && b->size()==b->device_local_size() && cfg.buffer_type==BufferType::DRAM &&
            cfg.sharding_args.buffer_layout()==TensorMemoryLayout::INTERLEAVED && !cfg.sharding_args.shard_spec() &&
            !cfg.sharding_args.buffer_distribution_spec() && !cfg.sub_device_id && local && local->is_allocated() &&
            local->address()==b->address() && local->size()==b->size() && local->page_size()==b->page_size() &&
            local->buffer_type()==BufferType::DRAM && local->buffer_layout()==TensorMemoryLayout::INTERLEAVED};
    }
    const auto index=ctx.hal().get_programmable_core_type_index(HalProgrammableCoreType::TENSIX);
    auto& map=impl.get_kernels(index);
    require(impl.num_kernels()==3 && map.size()==3,"kernel count");
    for(unsigned i=0;i<3;++i) {
        auto h=handles[i];
        require(map.contains(h) && map.at(h) && map.at(h)==impl.get_kernel(h),"kernel handle");
        auto& k=*map.at(h);
        require(k.core_range_set()==only && k.get_context_id()==impl.get_context_id() &&
                k.get_kernel_programmable_core_type()==HalProgrammableCoreType::TENSIX &&
                k.get_kernel_processor_class()==(i==2?HalProcessorClassType::COMPUTE:HalProcessorClassType::DM),"kernel scope");
        auto& r=GetRuntimeArgs(prog,h,core);
        auto n=i==0?3u:i==1?2u:0u;
        require(k.logical_runtime_arg_count(core)==n && r.size()==n && (!n || r.data()) &&
                !k.logical_common_runtime_arg_count() && !k.common_runtime_args_data().size(),"RTA count");
        auto& rec=s.kernels[i];
        rec={h,ptr(&k),k.kernel_source().path_.string(),k.get_full_kernel_name(),k.compile_time_args(),{}, {},
             !k.precompiled_config() && !k.is_metal2_kernel() && k.named_compile_time_args().empty() &&
             k.defines().empty() && k.kernel_source().source_type_==KernelSource::FILE_PATH,
             k.cores_with_runtime_args()==(n?std::set<CoreCoord>{core}:std::set<CoreCoord>{}),false};
        if(n) rec.rta.assign(r.data(),r.data()+n);
        auto cfg=k.config();
        auto plain=[&](const auto& c){return c.compile_args==rec.cta && c.named_compile_args.empty() &&
            c.defines.empty() && c.compiler_include_paths.empty();};
        if(i==2) {
            auto& c=std::get<ComputeConfig>(cfg);
            std::vector<UnpackToDestMode> modes(64,UnpackToDestMode::Default);
            modes[2]=UnpackToDestMode::UnpackToDestFp32;
            rec.correct_role=plain(c) && c.opt_level==KernelBuildOptLevel::O3 && c.math_fidelity==MathFidelity::HiFi4 &&
                c.fp32_dest_acc_en && !c.dst_full_sync_en && !c.math_approx_mode && !c.bfp8_pack_precise &&
                !c.enable_trisc2_rvv && c.unpack_to_dest_mode==modes;
        } else {
            auto& c=std::get<DataMovementConfig>(cfg);
            rec.correct_role=plain(c) && c.opt_level==KernelBuildOptLevel::O2 && c.noc_mode==NOC_MODE::DM_DEDICATED_NOC &&
                c.processor==(i?DataMovementProcessor::RISCV_0:DataMovementProcessor::RISCV_1) &&
                c.noc==(i?NOC::RISCV_0_default:NOC::RISCV_1_default);
        }
        const auto& bins=k.binaries(s.build_key);
        require(bins.size()==(i==2?3:1) && bins.size()==k.expected_num_binaries(),"missing binaries");
        for(unsigned j=0;j<bins.size();++j) {
            require(bins[j] && k.get_kernel_processor_type(j)==(i==2?j:1-i),"processor");
            rec.text.push_back(k.get_binary_text_size(&dev,j));
        }
    }
    verify(s);
    return s;
}
Snapshot prepare_once(d::MeshDevice& dev,diag::Work& w,const Policy& p,const Handles& handles) {
    auto* prog=&check(dev,w,p).impl();
    auto* launch=w.launch.get();
    m::experimental::program_preparation::prepare(dev,*w.launch);
    auto s=inspect(dev,w,p,handles);
    require(s.program==ptr(prog) && s.workload==ptr(launch),"program changed");
    return s;
}
void recheck(d::MeshDevice& dev,diag::Work& w,const Snapshot& s,const Handles& handles) {
    unchanged(s,inspect(dev,w,s.policy,handles));
}
} // namespace preflight
