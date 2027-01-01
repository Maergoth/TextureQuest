#pragma once
#include "dds_reader.hpp"
#include <d3d11.h>
#include <wrl/client.h>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <shared_mutex>
#include <thread>

namespace tq {

// The game always owns its stock resource. A request belongs to one lifetime
// of one DX11 view. Workers never touch source pixels or the immediate context.
class TextureStream {
    using View = Microsoft::WRL::ComPtr<ID3D11ShaderResourceView>;
    struct Request {
        uintptr_t Owner;
        uint64_t Handle;
        const MapRow* Row;
        D3D11_SHADER_RESOURCE_VIEW_DESC Desc;
        bool Packed;
        std::atomic<bool> Cancelled{false};
        Request(uintptr_t owner, uint64_t handle, const MapRow* row,
                D3D11_SHADER_RESOURCE_VIEW_DESC desc, bool packed)
            : Owner(owner), Handle(handle), Row(row), Desc(desc), Packed(packed) {}
    };
    using Ticket = std::shared_ptr<Request>;
    struct Slot { Ticket Job; View Replacement; };
    struct Ready {
        Ticket Job;
        DDSReader::Pixels Pixels;
        std::vector<unsigned char> Compact;
        View Created;
        uint64_t Cost = 0;
    };
    static constexpr uint64_t ReadyLimit = 64ull << 20, UploadLimit = 16ull << 20;
    static constexpr size_t QueueLimit = 8192, ReadyCount = 64, PerFrame = 8;
    const TextureMap& Map;
    DDSReader& Reader;
    std::mutex Lock;
    std::shared_mutex DeviceGate;
    std::unordered_map<uintptr_t, ID3D11Device*> Concurrent;
    std::unordered_map<uint64_t, Slot> Views;
    std::deque<Ticket> Waiting;
    std::deque<Ready> Prepared;
    std::condition_variable Wake, Space;
    uint64_t ReadyBytes = 0;
    unsigned Working = 0;
    uint64_t Uploaded = 0, Failed = 0, Cancelled = 0, Overflow = 0, UploadedBytes = 0;
    uint64_t MaxUploadUs = 0, WorkerUploads = 0;
    bool Stopping = false;
    std::array<std::thread, 2> Threads;

    static bool LayoutValid(const MapRow& row) {
        if (!row.TargetWidth || !row.TargetHeight || row.TargetWidth > D3D11_REQ_TEXTURE2D_U_OR_V_DIMENSION ||
            row.TargetHeight > D3D11_REQ_TEXTURE2D_U_OR_V_DIMENSION || !row.TargetMips || row.TargetMips > 15)
            return false;
        uint64_t bytes = 0;
        for (uint32_t m = 0; m < row.TargetMips; ++m) {
            uint32_t pitch, rows;
            LevelSize(row.Family, row.TargetWidth, row.TargetHeight, m, pitch, rows);
            bytes += uint64_t(pitch) * rows;
        }
        return bytes == row.PixelBytes;
    }

    bool Prepare(Ready& out) {
        const auto& row = *out.Job->Row;
        if (!LayoutValid(row)) return false;
        out.Pixels = Reader.Acquire(row);
        if (!out.Pixels) return false;
        out.Cost = row.PixelBytes;
        if (out.Job->Packed) {
            if (!PackGloss(out.Pixels.get(), row.PixelBytes, out.Compact)) return false;
            out.Pixels.reset();
            out.Cost /= 2;
        }
        return true;
    }

    void Worker() {
        for (;;) {
            Ready out;
            {
                std::unique_lock lock(Lock);
                Wake.wait(lock, [&] { return Stopping || !Waiting.empty(); });
                if (Stopping) return;
                out.Job = std::move(Waiting.front());
                Waiting.pop_front();
                if (out.Job->Cancelled) continue;
                ++Working;
            }
            bool ok = Prepare(out);
            if (ok && !out.Job->Cancelled) {
                // Device destruction waits only for the Create calls, never a
                // file read, queue drain or free space in the completion list.
                std::shared_lock deviceLock(DeviceGate);
                auto it = Concurrent.find(out.Job->Owner);
                if (it != Concurrent.end() && !out.Job->Cancelled) {
                    out.Created = Upload(it->second, out);
                    ok = bool(out.Created);
                    out.Pixels.reset();
                    std::vector<unsigned char>().swap(out.Compact);
                }
            }
            std::unique_lock lock(Lock);
            if (ok) {
                Space.wait(lock, [&] {
                    return Stopping || out.Job->Cancelled || (Prepared.size() < ReadyCount &&
                        (Prepared.empty() || ReadyBytes + out.Cost <= ReadyLimit));
                });
            }
            --Working;
            if (Stopping) return;
            if (out.Job->Cancelled) continue;
            if (!ok) { ++Failed; continue; }
            try {
                Prepared.push_back(std::move(out));
                ReadyBytes += Prepared.back().Cost;
            } catch (const std::bad_alloc&) { ++Failed; }
        }
    }

    static View Upload(ID3D11Device* device, const Ready& ready) {
        struct Scope {
            Scope() { Creating = true; }
            ~Scope() { Creating = false; }
        } scope;
        const auto& job = *ready.Job;
        const auto& r = *job.Row;
        const auto* pixels = job.Packed ? ready.Compact.data() : ready.Pixels.get();
        D3D11_TEXTURE2D_DESC desc{};
        desc.Width = r.TargetWidth;
        desc.Height = r.TargetHeight;
        desc.MipLevels = r.TargetMips;
        desc.ArraySize = 1;
        desc.Format = job.Desc.Format;
        desc.SampleDesc.Count = 1;
        desc.Usage = D3D11_USAGE_IMMUTABLE;
        desc.BindFlags = D3D11_BIND_SHADER_RESOURCE;
        D3D11_SUBRESOURCE_DATA data[16]{};
        uint64_t offset = 0;
        for (UINT mip = 0; mip < desc.MipLevels; ++mip) {
            uint32_t pitch, rows;
            LevelSize(r.Family, r.TargetWidth, r.TargetHeight, mip, pitch, rows);
            if (job.Packed) pitch /= 2;
            const auto size = uint64_t(pitch) * rows;
            if (offset + size > ready.Cost) return {};
            data[mip] = {pixels + offset, pitch, UINT(size)};
            offset += size;
        }
        Microsoft::WRL::ComPtr<ID3D11Texture2D> texture;
        View view;
        if (offset != ready.Cost ||
            FAILED(device->CreateTexture2D(&desc, data, &texture)) ||
            FAILED(device->CreateShaderResourceView(texture.Get(), &job.Desc, &view))) return {};
        return view;
    }

public:
    inline static thread_local bool Creating = false;
    bool RegisterDevice(uintptr_t owner, ID3D11Device* device) {
        D3D11_FEATURE_DATA_THREADING caps{};
        if (!device || (device->GetCreationFlags() & D3D11_CREATE_DEVICE_SINGLETHREADED) ||
            FAILED(device->CheckFeatureSupport(D3D11_FEATURE_THREADING, &caps, sizeof(caps))) ||
            !caps.DriverConcurrentCreates) return false;
        std::unique_lock gate(DeviceGate);
        try { Concurrent.insert_or_assign(owner, device); }
        catch (const std::bad_alloc&) { return false; }
        return true;
    }
    TextureStream(const TextureMap& map, DDSReader& reader) : Map(map), Reader(reader) {}
    ~TextureStream() { Stop(); }
    bool Start() {
        try {
            for (auto& thread : Threads) thread = std::thread([this] { Worker(); });
            return true;
        } catch (...) { Stop(); return false; }
    }
    void Stop() {
        {
            std::lock_guard lock(Lock);
            Stopping = true;
            for (auto& item : Views) item.second.Job->Cancelled = true;
        }
        Wake.notify_all();
        Space.notify_all();
        for (auto& thread : Threads) if (thread.joinable()) thread.join();
        Waiting.clear();
        Prepared.clear();
        Concurrent.clear();
        ReadyBytes = 0;
        Views.clear(); // No lock across COM release. Owner has unregistered callbacks.
    }

    bool Enqueue(uintptr_t owner, uint64_t handle, const MapRow& row, D3D11_SHADER_RESOURCE_VIEW_DESC desc) {
        if (!owner || !handle || desc.ViewDimension != D3D11_SRV_DIMENSION_TEXTURE2D ||
            desc.Texture2D.MostDetailedMip >= row.Mips) return false;
        const bool packed = desc.Format == DXGI_FORMAT_B4G4R4A4_UNORM;
        const bool material = IsMaterial(Map, row);
        if (packed) {
            const auto kind = RegularMaterial(Map, row);
            if (kind != MaterialKind::Gloss &&
                !(kind == MaterialKind::None && material && row.Width == 256)) return false;
        } else if (FamilyOf(uint32_t(desc.Format)) != row.Family) return false;
        // Preserve explicitly restricted mip views. A full palette view keeps
        // the same number of visible levels as the original material upload.
        const auto top = desc.Texture2D.MostDetailedMip;
        const auto levels = desc.Texture2D.MipLevels;
        if (levels == UINT_MAX || levels == row.Mips - top)
            desc.Texture2D.MipLevels = (material ? row.Mips : row.TargetMips) - top;
        if (!desc.Texture2D.MipLevels || desc.Texture2D.MipLevels > row.TargetMips - top) return false;
        Forget(handle);
        try {
            auto req = std::make_shared<Request>(owner, handle, &row, desc, packed);
            {
                std::lock_guard lock(Lock);
                if (Stopping) return false;
                if (Waiting.size() >= QueueLimit) {
                    std::erase_if(Waiting, [](const Ticket& t) { return t->Cancelled.load(); });
                    if (Waiting.size() >= QueueLimit) { ++Overflow; return false; }
                }
                if (!Views.emplace(handle, Slot{req, {}}).second) return false;
                try { Waiting.push_back(req); }
                catch (...) { Views.erase(handle); throw; }
            }
            Wake.notify_one();
            return true;
        } catch (const std::bad_alloc&) {
            std::lock_guard lock(Lock);
            ++Failed;
            return false;
        }
    }

    void Forget(uint64_t handle) {
        View retired;
        {
            std::lock_guard lock(Lock);
            const auto it = Views.find(handle);
            if (it == Views.end()) return;
            it->second.Job->Cancelled = true;
            if (!it->second.Replacement) ++Cancelled;
            retired = std::move(it->second.Replacement);
            Views.erase(it);
        }
        Space.notify_all();
    }

    void ForgetDevice(uintptr_t owner) {
        {
            std::unique_lock gate(DeviceGate);
            Concurrent.erase(owner);
        }
        // Extract nodes one at a time to release views outside the table lock.
        std::unique_lock lock(Lock);
        for (auto it = Views.begin(); it != Views.end();) {
            if (it->second.Job->Owner != owner) { ++it; continue; }
            it->second.Job->Cancelled = true;
            auto node = Views.extract(it);
            lock.unlock();
            node.mapped().Replacement.Reset();
            lock.lock();
            it = Views.begin();
        }
        std::erase_if(Waiting, [owner](const Ticket& t) { return t->Owner == owner; });
        for (;;) {
            auto it = std::find_if(Prepared.begin(), Prepared.end(),
                [owner](const Ready& item) { return item.Job->Owner == owner; });
            if (it == Prepared.end()) break;
            ReadyBytes -= it->Cost;
            auto retired = std::move(*it);
            Prepared.erase(it);
            lock.unlock();
            retired.Created.Reset();
            lock.lock();
        }
        lock.unlock();
        Space.notify_all();
    }

    // Publish between frames. Drivers without concurrent creation get a
    // fallback bounded by time, count and bytes; one large object may run alone.
    void Present(uintptr_t owner, ID3D11Device* device) {
        if (!device) return;
        using Clock = std::chrono::steady_clock;
        const auto start = Clock::now();
        uint64_t bytes = 0;
        size_t fallback = 0;
        for (size_t n = 0; n < ReadyCount; ++n) {
            if (n && Clock::now() - start >= std::chrono::milliseconds(1)) break;
            Ready next;
            {
                std::lock_guard lock(Lock);
                auto it = std::find_if(Prepared.begin(), Prepared.end(), [owner](const Ready& item) {
                    return item.Job->Owner == owner;
                });
                if (it == Prepared.end() || (!it->Created &&
                    (fallback >= PerFrame || (bytes && bytes + it->Cost > UploadLimit)))) break;
                next = std::move(*it);
                Prepared.erase(it);
                ReadyBytes -= next.Cost;
            }
            Space.notify_all();
            if (next.Job->Cancelled) continue;
            const bool worker = bool(next.Created);
            if (!worker) { ++fallback; bytes += next.Cost; }
            auto view = worker ? std::move(next.Created) : Upload(device, next);
            const auto elapsed = Clock::now() - start;
            {
                std::lock_guard lock(Lock);
                const auto it = Views.find(next.Job->Handle);
                if (it != Views.end() && it->second.Job == next.Job && !next.Job->Cancelled) {
                    if (view) {
                        it->second.Replacement = std::move(view);
                        ++Uploaded;
                        if (worker) ++WorkerUploads;
                        UploadedBytes += next.Cost;
                    } else ++Failed;
                }
                MaxUploadUs = std::max(MaxUploadUs, uint64_t(std::chrono::duration_cast<std::chrono::microseconds>(elapsed).count()));
            }
            if (elapsed >= std::chrono::milliseconds(1)) break;
        }
    }

    // Pin only the matching views until the draw binding has been issued.
    // Do not call the graphics API under the table lock.
    template<class Handle, class Bind>
    bool Resolve(uintptr_t owner, bool original, const Handle* input, uint32_t count, Bind bind) {
        if (original || !count || !input || count > 128) return false;
        // Clearing SRVs is frequent between render passes. No cleared slot needs a lookup or a
        // reference. Preserve leading and trailing nulls if we actually replace something.
        uint32_t first = 0, last = count;
        while (first < count && !input[first].handle) ++first;
        if (first == count) return false;
        while (!input[last - 1].handle) --last;
        Handle output[128];
        ID3D11ShaderResourceView* pins[128];
        unsigned used = 0;
        {
            std::lock_guard lock(Lock);
            for (uint32_t i = first; i < last; ++i) {
                if (!input[i].handle) continue;
                const auto it = Views.find(input[i].handle);
                if (it == Views.end() || !it->second.Replacement || it->second.Job->Owner != owner) continue;
                if (!used) std::copy_n(input, count, output);
                auto* view = it->second.Replacement.Get();
                view->AddRef();
                pins[used++] = view;
                output[i].handle = reinterpret_cast<uintptr_t>(view);
            }
        }
        if (used) bind(output);
        for (unsigned i = 0; i < used; ++i) pins[i]->Release();
        return used != 0;
    }

    struct Stats {
        uint64_t Uploaded, Failed, Cancelled, Overflow, UploadedBytes, MaxUploadUs, WorkerUploads;
        size_t Waiting, Working, Ready, Views;
        uint64_t ReadyBytes;
    };
    Stats Snapshot() {
        std::lock_guard lock(Lock);
        return {Uploaded, Failed, Cancelled, Overflow, UploadedBytes, MaxUploadUs, WorkerUploads,
                Waiting.size(), Working, Prepared.size(), Views.size(), ReadyBytes};
    }
};

} // namespace tq
