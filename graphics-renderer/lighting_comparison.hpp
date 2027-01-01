#pragma once
#include <atomic>
#include <cstdint>

namespace tq_world {

// One short Original comparison can cross several hundred Presents. Keep
// the scene only while its native lighting target is bound every frame.
// This token owns no COM references. The renderer holds the actual buffer.
class LightingComparison {
    std::atomic<uintptr_t> target_{0};
    std::atomic<bool> observed_{false};
    uint64_t began_=0, settings_=0;
public:
    enum class Decision { Idle, Hold, Resume, Discard };
    static constexpr uint64_t MaxMs=3000; // never extend particle expiry
    bool Active() const noexcept { return target_.load(std::memory_order_acquire)!=0; }
    bool Begin(uintptr_t target, uint64_t settings, uint64_t now, bool stable) noexcept {
        Cancel();
        if (!target || !stable) return false;
        settings_=settings;
        began_=now;
        target_.store(target,std::memory_order_release);
        return true;
    }
    void Observe(uintptr_t target) noexcept {
        if (target && target==target_.load(std::memory_order_acquire))
            observed_.store(true,std::memory_order_release);
    }
    void Cancel() noexcept {
        target_.store(0,std::memory_order_release);
        observed_.store(false,std::memory_order_release);
    }
    Decision Advance(uintptr_t current, uint64_t settings, uint64_t now,
                     bool resume, bool eligible) noexcept {
        const auto target=target_.load(std::memory_order_acquire);
        if (!target) return Decision::Idle;
        const bool valid=observed_.exchange(false,std::memory_order_acq_rel) && current==target &&
            eligible && settings==settings_ && now>=began_ && now-began_<MaxMs;
        if (!valid || resume) Cancel();
        if (!valid) return Decision::Discard;
        return resume?Decision::Resume:Decision::Hold;
    }
};
inline LightingComparison Comparison;
}
