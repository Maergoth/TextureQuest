// Offline renderer state test. Hardware integration is checked separately.
#include "addon.cpp"
#include <iostream>
#include <stdexcept>
static unsigned checks=0;
static void Require(bool good,const char* what)
{
    ++checks;
    if(!good) throw std::runtime_error(what);
}
using Decision=tq_world::LightingComparison::Decision;
using Microsoft::WRL::ComPtr;
static void Scenario(ID3D11Device* dev, UINT duration, int problem)
{
    using namespace tq_world;
    D3D11_TEXTURE2D_DESC d{};
    d.Width=128;d.Height=64;d.MipLevels=d.ArraySize=1;
    d.Format=DXGI_FORMAT_B8G8R8A8_UNORM;d.SampleDesc.Count=1;
    d.BindFlags=D3D11_BIND_RENDER_TARGET|D3D11_BIND_SHADER_RESOURCE;
    ComPtr<ID3D11Texture2D> target;
    ComPtr<ID3D11RenderTargetView> rtv;
    Require(SUCCEEDED(dev->CreateTexture2D(&d,nullptr,&target)) &&
            SUCCEEDED(dev->CreateRenderTargetView(target.Get(),nullptr,&rtv)),"test RT");
    auto& hold=Comparison;
    const auto handle=reinterpret_cast<uintptr_t>(target.Get());
    const auto settings=TQLightingSettingsIdentity(true);
    const auto pauseAt=std::chrono::steady_clock::time_point{}+std::chrono::seconds(10);
    const auto resumeAt=pauseAt+std::chrono::milliseconds(duration);
    constexpr auto loading=shadowmaps::LOADING_FRAMES;
    Managed.Request(1);
    Managed.Commit(true);
    shadows::CommitWorldWork(PointWork|SunWork|AOWork);
    lightbuffer::LightBuffer=target;
    auto& last=lightbuffer::History[0];
    last={};last.Drawn=true;last.WorldToClipKnown=true;last.LightBuffer=target.Get();lightbuffer::HistoryCount=1;
    shadowmaps::LastCameraKnown=true;shadowmaps::FramesWithoutCamera=0;
    shadowmaps::MovingMapUsed[1]=true;
    shadowmaps::particle_moving::Maps[0].valid=true;
    shadowmaps::Casters[11].LastSeen=80;
    shadowmaps::Lights[17].BuiltFrame=77;
    shadowmaps::Lights[17].CasterKeys.insert(11);
    glow::Emitters[21].LastSeen=79;
    ComPtr<ID3D11Buffer> projected;
    D3D11_BUFFER_DESC bd{};bd.ByteWidth=64;bd.BindFlags=D3D11_BIND_CONSTANT_BUFFER;
    Require(SUCCEEDED(dev->CreateBuffer(&bd,nullptr,&projected)),"projected shadow resource");
    projected_shadows::Buffer=projected;
    const auto epoch=particle_emission::Epoch;
    shadowmaps::ShadowSlots.emplace_back();
    particle_emission::Frame.ledger.Begin(77,epoch);
    particle_emission::Frame.busy=true;
    std::vector<particle_field_policy::Cell> cells(4);
    for(int i=0;i<4;++i) {
        auto& c=cells[i];c.key={i,0,0};c.power={0.3,0.4,0.5};c.weight=1;c.mx=4.0*i;
    }
    Require(particle_emission::Retained.Observe(cells,epoch,10.0,10.0,{0,0,0}),"seed four sources");
    Managed.Request(0);
    Require(TQLightingSettingsIdentity(true)==settings,"master is excluded from scene signature");
    last.LightBufferReleased=1;
    Require(!lightbuffer::CanCompareLights(),"unstable scene");
    last.LightBufferReleased=0;
    Require(hold.Begin(handle,settings,lightbuffer::CanCompareLights()),"enter comparison");
    Managed.Commit(false);
    shadows::CommitWorldWork(0,true,pauseAt);
    Require(!particle_emission::Frame.ledger.CanPublish(epoch,0.01),"stale packet rejected");
    particle_emission::Frame.busy=false;
    Require(!Work.Tracking()&&!Work.Point()&&!Managed.Enabled(),"disabled draws");
    Require(!shadowmaps::MovingMapUsed[1]&&!shadowmaps::particle_moving::Maps[0].valid,"moving maps invalidated");
    Require(shadowmaps::Lights.size()==1 && lightbuffer::LightBuffer==target,"original mode hold");
    auto observe=[&](){
        ComPtr<ID3D11Resource> bound;
        hold.Observe(reinterpret_cast<uintptr_t>(lightbuffer::GetResource(reinterpret_cast<uintptr_t>(rtv.Get()),bound)));
    };
    for(unsigned t=8;t<duration;t+=8) {
        observe();
        Require(hold.Advance(handle,settings,false,true,loading)==Decision::Hold,"dropped matching frame");
    }
    Require(particle_emission::Seconds(resumeAt)==10.0,"hold observation clock");
    if(problem==1 || problem==5) {
        for(unsigned i=1;i<loading;++i)
            Require(hold.Advance(handle,settings,true,true,loading)==Decision::Hold,"wait for target confirmation");
    }
    if(problem!=1)observe();
    Managed.Request(1);
    auto result=hold.Advance(problem==2?handle+1:handle,problem==3?settings+1:settings,true,problem!=4,loading);
    const bool success=problem==0 || problem==5;
    const auto expected=success ? Decision::Resume : (problem<=2 ? Decision::LostScene : Decision::Changed);
    Require(result==expected&&!hold.Active(),"comparison decision");
    Managed.Commit(true);
    shadows::CommitWorldWork(PointWork|AOWork|SunWork,result==Decision::Resume,resumeAt);
    if(success) {
        Require(shadowmaps::Lights.at(17).BuiltFrame==77&&shadowmaps::Casters.contains(11)&&
                shadowmaps::Lights.at(17).CasterKeys.contains(11) && glow::Emitters.contains(21),"light and caster history");
        Require(particle_emission::Epoch==epoch&&particle_emission::Retained.Size()==4,"retained particles");
        Require(projected_shadows::Buffer==projected,"reused projected shadow resources");
        Require(shadowmaps::ShadowSlots.size()==1,"retained shadow map slot");
        Require(particle_emission::Retained.Keys(epoch,particle_emission::Seconds(resumeAt)).size()==4,"retained on resume");
        auto now=resumeAt;
        if(!problem && duration==6136) {
            for(int toggle=0;toggle<32;++toggle) {
                now+=std::chrono::milliseconds(25);
                Require(hold.Begin(handle,settings,true),"repeat pause");
                shadows::CommitWorldWork(0,true,now);
                now+=std::chrono::seconds(30);
                observe();
                Require(hold.Advance(handle,settings,true,true,loading)==Decision::Resume,"repeat resume");
                shadows::CommitWorldWork(PointWork|SunWork|AOWork,true,now);
                Require(shadowmaps::ShadowSlots.size()==1 && shadowmaps::Lights.at(17).BuiltFrame==77 &&
                    projected_shadows::Buffer==projected && particle_emission::Retained.Keys(epoch,particle_emission::Seconds(now)).size()==4,
                    "repeat retained resources");
            }
            Require(std::abs(particle_emission::Seconds(now)-10.8)<0.00001,"only active time accumulates");
        }
        Require(particle_emission::Retained.Keys(epoch,particle_emission::Seconds(now+std::chrono::seconds(3))).empty(),"active expiry");
    } else {
        Require(shadowmaps::Lights.empty()&&shadowmaps::Casters.empty()&&glow::Emitters.empty()&&
            particle_emission::Retained.Size()==0&&particle_emission::Epoch!=epoch&&!lightbuffer::LightBuffer&&
            !projected_shadows::Buffer,"stale scene");
    }
    shadows::CommitWorldWork(0);
    Managed.Commit(false);Managed.Request(0);
    Require(!hold.Active()&&shadowmaps::Lights.empty(),"teardown");
}
int main() {
    SetErrorMode(SEM_FAILCRITICALERRORS|SEM_NOGPFAULTERRORBOX);
    ComPtr<ID3D11Device> d;
    Require(SUCCEEDED(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_WARP,nullptr,0,nullptr,0,D3D11_SDK_VERSION,
        &d,nullptr,nullptr)),"software DX11");
    for(auto duration : {502u,606u,1111u,1955u,2999u,3000u,6136u,7100u,60000u,600000u,3600000u})Scenario(d.Get(),duration,0);
    for(int problem=1;problem<=5;++problem)Scenario(d.Get(),6136,problem);
    tq_world::Comparison.Begin(1,1,true);tq_world::Comparison.Cancel();
    Require(tq_world::Comparison.Advance(1,1,true,true,shadowmaps::LOADING_FRAMES)==Decision::Idle,"device change");
    std::cout<<"PASS "<<checks<<" checks, 16 DX11 scenarios. Same scene retained up to one simulated hour, "
        "including 6136 ms and brief gaps. Cleared on loss, replacement, settings change and capture."<<std::endl;
}
