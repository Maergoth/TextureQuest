// Run with cl /std:c++20 /EHsc /W4 /WX /permissive- reflex_selfcheck.cpp
// No driver calls. The injected API models delayed NVAPI status and errors.
#define NOMINMAX
#include "reflex_primary.hpp"
#include <cstdio>
#include <cstdlib>
using namespace tq::reflex;
#define EXPECT(test) do { if (!(test)) { std::fprintf(stderr,"Failed line %d: %s\n",__LINE__,#test); std::exit(1); } } while(false)

struct Fake final : Api {
    SleepStatus Status = EmptyStatus();
    int Opens=0, Sets=0, Clears=0, Calls=0;
    NvStatus SleepCode=Ok, GetCode=Ok, OpenCode=Ok;
    bool FailOff=false;
    NvStatus Open() override { ++Opens; return OpenCode; }
    NvStatus Close() override { return Ok; }
    NvStatus Set(void*, const SleepMode& m) override {
        EXPECT(m.version==SleepModeVersion && !m.minimumIntervalUs && !m.bLowLatencyBoost &&
               !m.bUseMinQueueTime && !m.bUseMarkersToOptimize);
        if(m.bLowLatencyMode) ++Sets;
        else { ++Clears; if(FailOff) return Error; Status.bLowLatencyMode=0; }
        return Ok;
    }
    NvStatus Get(void*, SleepStatus& out) override { out=Status; return GetCode; }
    NvStatus Pace(void*) override { ++Calls; return SleepCode; }
};
int main() {
    for (uint32_t output : {TQAIO_Effective2x, TQAIO_Effective3x, TQAIO_Effective4x}) {
        tq::AioSnapshot a{};
        a.Present=a.Compatible=a.ControlsCompatible=true;
        a.Status.Flags=TQAIO_UserEnabled|TQAIO_MasterAdmitted|TQAIO_MasterRequested;
        a.Controls.Flags=TQAIO_ControlsLoaded|output;
        a.Controls.Applied.EnabledMask=a.Controls.Requested.EnabledMask=TQAIO_FG;
        a.Status.MasterEpoch=1;
        Generation g;
        EXPECT(!g.Active(a,true,1));
        a.Status.FgFrames=5;
        EXPECT(g.Active(a,true,10));
        EXPECT(g.Active(a,true,100));
        EXPECT(!g.Active(a,true,511));  // stalled worker
        ++a.Status.FgFrames;
        EXPECT(g.Active(a,true,520));
        EXPECT(!g.Active(a,false,521)); // Original, unfocused or disabled
        EXPECT(!g.Active(a,true,522));
        a.Controls.Flags|=TQAIO_ControlsPending;
        ++a.Status.FgFrames;
        EXPECT(!g.Active(a,true,523));
        a.Controls.Flags=TQAIO_ControlsLoaded;
        ++a.Status.FgFrames;
        EXPECT(!g.Active(a,true,524));
        a.Controls.Flags|=output;
        ++a.Status.MasterEpoch;
        EXPECT(!g.Active(a,true,525));
        ++a.Status.FgFrames;
        EXPECT(g.Active(a,true,526));
        a.Status.Flags|=TQAIO_Draining;
        EXPECT(!g.Active(a,true,527));
    }
    for(int scenario=0;scenario<7;scenario++) {
        Fake api;
        Policy p(api);
        auto frame=[&](uint64_t ms,bool fg=true){p.Service(&api,&api,1,fg,true,ms);};
        if(scenario<4) {
            if(scenario==0) api.Status.bLowLatencyMode=1;
            if(scenario==1) api.Status.bUseGameSleep=1;
            if(scenario==2) api.Status.sleepIntervalUs=20000;
            if(scenario==3) api.OpenCode=LibraryMissing;
            for(int n=0;n<50;n++) frame(n);
            p.Destroy(&api);
            EXPECT(api.Opens==1 && !api.Calls && !api.Sets && !api.Clears);
            continue;
        }
        frame(1,false);
        EXPECT(!api.Opens);
        if(scenario==4) api.SleepCode=Error;
        frame(10);
        EXPECT(api.Calls==1 && api.Sets==1);
        if(scenario==4) {
            frame(30);
            EXPECT(api.Calls==1 && api.Clears==1 && p.GetSnapshot().Why==Reason::PaceFailed);
            continue;
        }
        EXPECT(p.GetSnapshot().Status==State::Requested);
        api.Status.bUseGameSleep=api.Status.bLowLatencyMode=1;
        api.Status.sleepIntervalUs=7103; // observed on real, uncapped NVAPI device
        frame(1100);
        EXPECT(p.GetSnapshot().Status==State::On && api.Calls==2 && api.Sets==1);
        p.Service(&p,&api,1,true,true,1101);
        EXPECT(api.Calls==2);
        if(scenario==5) {
            frame(1200,false);
            EXPECT(api.Clears==1 && !p.GetSnapshot().Owned);
            frame(1210);
            EXPECT(api.Sets==1 && api.Calls==2);
            api.Status=EmptyStatus();
            frame(1500);
            EXPECT(api.Sets==2 && api.Calls==3);
            api.FailOff=true;
            frame(1600,false);
            EXPECT(p.GetSnapshot().CleanupPending);
            api.FailOff=false;
            p.Destroy(&api);
            EXPECT(api.Clears==3 && !p.GetSnapshot().Owned);
        } else {
            api.GetCode=Error;
            frame(2200);
            EXPECT(api.Calls==2 && api.Clears==1 && !p.GetSnapshot().Owned);
        }
    }
    std::puts("PASS: generation gates, status, ownership, real-driver interval, errors and teardown");
}
