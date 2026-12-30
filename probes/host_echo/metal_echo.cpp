// Transfer-only TT-Metal adapter. Never launches a device kernel.
#include <tt-metalium/discovery/cluster.hpp>
#include <tt-metalium/execution/mesh_command_queue.hpp>
#include <tt-metalium/memory/buffer/mesh_buffer.hpp>
#include <tt-metalium/mesh/mesh_device.hpp>

#include <cstdio>
#include <exception>
#include <memory>
#include <stdexcept>
#include <string>

namespace metal = tt::tt_metal;
namespace dist = metal::distributed;

namespace {
thread_local char error[2048];
struct Session {
    std::shared_ptr<dist::MeshDevice> device;
    std::shared_ptr<dist::MeshBuffer> buffer;
    size_t bytes = 0;
};
template <typename F>
int guarded(F fn) noexcept {
    try {
        fn();
        return 0;
    } catch (const std::exception& e) {
        std::snprintf(error, sizeof(error), "%s", e.what());
    } catch (...) {
        std::snprintf(error, sizeof(error), "unknown TT exception");
    }
    return -1;
}
}  // namespace

extern "C" {
const char* he_error() { return error; }

int he_describe(char* out, size_t len) {
    return guarded([&] {
        if (metal::GetNumAvailableDevices() != 1 || metal::GetNumPCIeDevices() != 1) {
            throw std::runtime_error("expected exactly one visible, PCIe-local TT device");
        }
        std::string path = metal::SerializeClusterDescriptor();
        if (path.size() >= len) {
            throw std::runtime_error("cluster descriptor path too long");
        }
        std::snprintf(out, len, "%s", path.c_str());
    });
}

int he_open(int logical, Session** out) {
    return guarded([&] {
        if (metal::GetPCIeDeviceID(logical) != logical) {
            throw std::runtime_error("descriptor chip is not its own MMIO device");
        }
        auto session = std::make_unique<Session>();
        session->device = dist::MeshDevice::create_unit_mesh(logical);
        if (session->device->arch() != tt::ARCH::BLACKHOLE || session->device->num_devices() != 1 ||
            session->device->get_device_ids() != dist::DeviceIds{logical}) {
            throw std::runtime_error("opened mesh does not match requested Blackhole chip");
        }
        *out = session.release();
    });
}

int he_alloc(Session* s, size_t bytes) {
    return guarded([&] {
        if (s->buffer || !bytes || bytes > 128 * 10240 || bytes % 10240) {
            throw std::runtime_error("bad TT echo buffer size or lifetime");
        }
        s->buffer = dist::MeshBuffer::create(
            dist::ReplicatedBufferConfig{.size = bytes},
            dist::DeviceLocalBufferConfig{.page_size = 2048, .buffer_type = metal::BufferType::DRAM},
            s->device.get());
        s->bytes = bytes;
    });
}

int he_write(Session* s, const void* src, size_t bytes) {
    return guarded([&] {
        if (!src || !s->buffer || bytes != s->bytes) {
            throw std::runtime_error("invalid TT write buffer or length");
        }
        s->device->mesh_command_queue().enqueue_write_mesh_buffer(s->buffer, src, /*blocking=*/true);
    });
}

int he_read(Session* s, void* dst, size_t bytes) {
    return guarded([&] {
        if (!dst || !s->buffer || bytes != s->bytes) {
            throw std::runtime_error("invalid TT read buffer or length");
        }
        s->device->mesh_command_queue().enqueue_read_mesh_buffer(dst, s->buffer, /*blocking=*/true);
    });
}

int he_free(Session* s) {
    return guarded([&] {
        s->device->mesh_command_queue().finish();
        s->buffer.reset();
        s->bytes = 0;
    });
}

int he_close(Session* ptr) {
    return guarded([&] {
        std::unique_ptr<Session> s(ptr);
        s->buffer.reset();
        if (!s->device->close()) {
            throw std::runtime_error("TT mesh close returned false");
        }
        s->device.reset();
    });
}
}  // extern "C"
