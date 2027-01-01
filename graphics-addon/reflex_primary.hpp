#pragma once
#include "reflex_driver.hpp"
#include "aio_controller.hpp"
#include <d3d11.h>
#include <dxgi.h>
#include <mutex>

namespace tq::reflex {
// Use effective output and advancing generated-frame counts, not just the
// checkbox. Worker completion can lag a source Present or briefly stall.
class Generation {
    uint64_t Last = 0, Tick = 0, Epoch = 0, Applied = 0;
    bool Live = false;
public:
    bool Active(const AioSnapshot& aio, bool enabled, uint64_t now) {
        const auto& s = aio.Status;
        const auto& c = aio.Controls;
        constexpr uint32_t required = TQAIO_UserEnabled | TQAIO_MasterRequested | TQAIO_MasterAdmitted;
        constexpr uint32_t output = TQAIO_Effective2x | TQAIO_Effective3x | TQAIO_Effective4x;
        const bool ready = enabled && aio.Present && aio.Compatible && aio.ControlsCompatible &&
            (s.Flags & required) == required && !(s.Flags & (TQAIO_Failed | TQAIO_Draining)) &&
            (c.Flags & TQAIO_ControlsLoaded) && !(c.Flags & TQAIO_ControlsPending) &&
            c.RequestedGeneration == c.AppliedGeneration &&
            (c.Requested.EnabledMask & c.Applied.EnabledMask & TQAIO_FG);
        if (!ready || s.MasterEpoch != Epoch || c.AppliedGeneration != Applied ||
            s.FgFrames < Last || now < Tick) Live = false;
        else if (s.FgFrames > Last && (c.Flags & output)) {
            Live = true;
            Tick = now;
        }
        if (now - Tick > 500) Live = false;
        Epoch = s.MasterEpoch;
        Applied = c.AppliedGeneration;
        Last = s.FgFrames;
        return Live && (c.Flags & output);
    }
};
// Bind one foreground game surface until it or its device is destroyed.
// No secondary output may take over the driver's request.
class Primary {
    mutable std::mutex Lock;
    Controller Driver;
    void* Owner = nullptr;
    IUnknown* Native = nullptr; // Borrowed until the matching destroy_device.
    HWND Window = nullptr;
    IDXGISwapChain* Source = nullptr; // Identity only. Never retain a device reference.
    Generation Activity;

    static bool SameDevice(IDXGISwapChain* surface, IUnknown* native, HWND window) {
        DXGI_SWAP_CHAIN_DESC desc{};
        DWORD process = 0;
        if (!surface || !native || !window || FAILED(surface->GetDesc(&desc)) ||
            desc.OutputWindow != window || !GetWindowThreadProcessId(window, &process) ||
            process != GetCurrentProcessId()) return false;
        IUnknown *surfaceDevice = nullptr, *identity = nullptr;
        ID3D11Device* d3d11 = nullptr;
        if (FAILED(native->QueryInterface(IID_PPV_ARGS(&d3d11)))) return false;
        d3d11->Release();
        const HRESULT fromSurface = surface->GetDevice(IID_PPV_ARGS(&surfaceDevice));
        const HRESULT fromNative = native->QueryInterface(IID_PPV_ARGS(&identity));
        const bool same = SUCCEEDED(fromSurface) && SUCCEEDED(fromNative) &&
            surfaceDevice == identity;
        if (surfaceDevice) surfaceDevice->Release();
        if (identity) identity->Release();
        return same;
    }
public:
    Primary() = default;
    explicit Primary(Api& injected) : Driver(injected) {}
    void Finish(void* owner, IUnknown* native, IDXGISwapChain* surface, HWND window,
                const AioSnapshot& aio, bool enabled, bool foreground, uint64_t now) {
        const std::lock_guard guard(Lock);
        if (!owner || !native || !surface || !window || (Window && Window != window)) return;
        if (!Owner) {
            if (!foreground || !SameDevice(surface, native, window)) return;
            Window = window;
            Owner = owner;
            Native = native;
            Source = surface;
        }
        if (Owner != owner || Native != native || Source != surface) return;
        const bool active = Activity.Active(aio, enabled && foreground, now);
        Driver.Service(owner, native, window, active, foreground, now);
    }
    void Drop(IDXGISwapChain* surface) {
        const std::lock_guard guard(Lock);
        if (Source && Source == surface) Reset();
    }
    void Destroy(void* owner) {
        const std::lock_guard guard(Lock);
        if (Owner && Owner == owner) Reset();
    }
    void Shutdown() {
        const std::lock_guard guard(Lock);
        Driver.Shutdown(); // AddonUninit, outside loader lock and device callbacks.
        Owner = Native = nullptr;
        Source = nullptr;
        Window = nullptr;
        Activity = {};
    }
    reflex::Snapshot Snapshot() const {
        const std::lock_guard guard(Lock);
        return Driver.Snapshot();
    }
private:
    void Reset() {
        Driver.Destroy(Owner);
        Owner = Native = nullptr;
        Source = nullptr;
        Window = nullptr;
        Activity = {};
    }
};
}
