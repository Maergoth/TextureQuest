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
    const auto epoch=particle_emission::Epoch;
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
    Require(hold.Begin(handle,settings,1000,lightbuffer::CanCompareLights()),"enter comparison");
    Managed.Commit(false);
    shadows::CommitWorldWork(0,true);
    Require(!Work.Tracking()&&!Work.Point()&&!Managed.Enabled(),"disabled draws");
    Require(!shadowmaps::MovingMapUsed[1]&&!shadowmaps::particle_moving::Maps[0].valid,"moving maps invalidated");
    Require(shadowmaps::Lights.size()==1 && lightbuffer::LightBuffer==target,"original mode hold");
    auto observe=[&](){
        ComPtr<ID3D11Resource> bound;
        hold.Observe(reinterpret_cast<uintptr_t>(lightbuffer::GetResource(reinterpret_cast<uintptr_t>(rtv.Get()),bound)));
    };
    for(unsigned t=8;t<duration && t<3000;t+=8) {
        observe();
        Require(hold.Advance(handle,settings,1000+t,false,true)==Decision::Hold,"dropped matching frame");
    }
    if(problem!=1)observe();
    Managed.Request(1);
    auto result=hold.Advance(problem==2?handle+1:handle,problem==3?settings+1:settings,1000+duration,true,problem!=4);
    const bool success=!problem && duration<3000;
    Require(result==(success?Decision::Resume:Decision::Discard)&&!hold.Active(),"comparison decision");
    Managed.Commit(true);
    shadows::CommitWorldWork(PointWork|AOWork|SunWork,result==Decision::Resume);
    if(success) {
        Require(shadowmaps::Lights.at(17).BuiltFrame==77&&shadowmaps::Casters.contains(11)&&
                shadowmaps::Lights.at(17).CasterKeys.contains(11) && glow::Emitters.contains(21),"light and caster history");
        Require(particle_emission::Epoch==epoch&&particle_emission::Retained.Size()==4,"retained particles");
        Require(particle_emission::Retained.Keys(epoch,10+duration*.001).size()==4,"retention before expiry");
        Require(particle_emission::Retained.Keys(epoch,13.0).empty(),"expiry unchanged");
    } else {
        Require(shadowmaps::Lights.empty()&&shadowmaps::Casters.empty()&&glow::Emitters.empty()&&
            particle_emission::Retained.Size()==0&&particle_emission::Epoch!=epoch&&!lightbuffer::LightBuffer,"stale scene");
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
    for(auto duration : {844u,1955u,2999u,3000u,7100u})Scenario(d.Get(),duration,0);
    for(int failure=1;failure<=4;++failure)Scenario(d.Get(),844,failure);
    tq_world::Comparison.Begin(1,1,10,true);tq_world::Comparison.Cancel();
    Require(tq_world::Comparison.Advance(1,1,11,true,true)==Decision::Idle,"device change");
    std::cout<<"PASS "<<checks<<" checks, 9 DX11 scenarios. Preserved the light, caster and four particle sources at 844/1955 ms, "
        "dropped history on timeout, missed target, replacement, settings change and capture."<<std::endl;
}
