#pragma once
#include <atomic>
#include <cstdint>
#include <chrono>

namespace tq_world {

// The lighting pass is paused in Original. Reuse the scene for as long as
// EQ2 still draws into its native light buffer. Ignore brief missing binds
// (UI and occlusion) but never resume onto an unconfirmed target.
class LightingComparison {
    std::atomic<uintptr_t> target_{0};
    std::atomic<bool> observed_{false};
    uint64_t settings_=0;
    uint32_t missed_=0;
public:
    enum class Decision { Idle, Hold, Resume, LostScene, Changed };
    bool Active() const noexcept { return target_.load(std::memory_order_acquire)!=0; }
    bool Begin(uintptr_t target, uint64_t settings, bool stable) noexcept {
        Cancel();
        if (!target || !stable) return false;
        settings_=settings;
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
        missed_=0;
    }
    Decision Advance(uintptr_t current, uint64_t settings, bool resume, bool eligible,
                     uint32_t loadingFrames) noexcept {
        const auto target=target_.load(std::memory_order_acquire);
        if (!target) return Decision::Idle;
        const bool seen=observed_.exchange(false,std::memory_order_acq_rel);
        if (!eligible || settings!=settings_) { Cancel(); return Decision::Changed; }
        if (current!=target || (!seen && ++missed_>=loadingFrames)) {
            Cancel(); return Decision::LostScene;
        }
        if (seen) missed_=0;
        if (!resume || !seen) return Decision::Hold;
        Cancel();
        return Decision::Resume;
    }
};
inline LightingComparison Comparison;

// Only observation history uses this clock. Real GPU readback deadlines,
// profiling and presentation timestamps always use unadjusted wall time.
class ObservationClock {
    using Clock = std::chrono::steady_clock;
    Clock::duration excluded_{};
    Clock::time_point pausedAt_{};
    bool paused_=false;
public:
    double Seconds(Clock::time_point time) const noexcept {
        const auto stamp=paused_ ? pausedAt_ : time;
        return std::chrono::duration<double>(stamp.time_since_epoch()-excluded_).count();
    }
    void Pause(Clock::time_point now) noexcept {
        if (!paused_) { pausedAt_=now; paused_=true; }
    }
    void Resume(Clock::time_point now) noexcept {
        if (paused_ && now>pausedAt_) excluded_+=now-pausedAt_;
        paused_=false;
    }
};
}
