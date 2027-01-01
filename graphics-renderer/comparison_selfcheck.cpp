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
static void RotatingHolder(ID3D11Device *dev)
{
    using namespace shadowmaps;
    using DirectX::XMFLOAT3;
    // Pose and native lamp centre from the Tower. Small synthetic triangles
    // exercise the real staging buffer, latency checks and holder classifier.
    const float pose[12]={.762643f,-.17607f,-.589724f,-.15395f,.220452f,.954883f,0,17.9095f,
        .57461f,-.132659f,.782704f,7.38114f};
    const XMFLOAT3 local[]={{-1,-1,0},{1,-1,0},{0,1,0},{0,-1,-1},{0,1,0},{0,-1,1}};
    ComPtr<ID3D11DeviceContext> ctx; dev->GetImmediateContext(&ctx);
    D3D11_BUFFER_DESC desc{};desc.ByteWidth=sizeof(local);desc.Usage=D3D11_USAGE_STAGING;
    desc.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
    D3D11_SUBRESOURCE_DATA initial{};initial.pSysMem=local;
    ComPtr<ID3D11Buffer> staging;
    Require(SUCCEEDED(dev->CreateBuffer(&desc,&initial,&staging)),"fixture readback");
    FrameNumber=100;
    auto &caster=Casters[9];caster.FramesSeen=CONFIRM_FRAMES;
    auto &lamp=Lights[66];lamp.Position={.003f,18.199f,7.570f};lamp.Radius=17.73f;
    lamp.CasterKeys.insert(9);
    caster.BoundsAskedFrame=FrameNumber-1;
    std::copy_n(WORLD_IDENTITY,12,caster.World);
    ParticleCasterTransformChanged(caster);
    caster.World[3]=.01f;
    Require(ParticleCasterTransformChanged(caster),"fixture first motion");
    InvalidateCasterPose(caster);
    Require(!caster.BoundsAskedFrame&&caster.ModelSpaceRead&&caster.BoundsStale,"obsolete world read rejected");
    caster.BoundsRequested=true;caster.BoundsStale=false;caster.BoundsAskedFrame=FrameNumber;
    glow::ShapeReads.push_back({9,staging,2,FrameNumber,true,false});
    for(UINT i=0;i<READ_LATENCY;++i) {
        ++FrameNumber;
        std::copy_n(pose,12,caster.World);
        caster.World[3]+=float(READ_LATENCY-i-1)*.01f;
        Require(ParticleCasterTransformChanged(caster),"fixture moving every frame");
        InvalidateCasterPose(caster);
        Require(caster.BoundsAskedFrame==100&&!caster.BoundsStale,"local request still in flight");
        glow::ReadShapes(ctx.Get());
        if(i+1<READ_LATENCY)Require(!caster.BoundsKnown&&caster.ParticleBoundsInvalid,"premature bounds");
    }
    Require(caster.BoundsKnown&&!caster.BoundsAskedFrame&&!caster.ParticleBoundsInvalid,"globe measured in motion");
    Require(HoldsLight(caster,lamp.Position)&&lamp.RedrawNow,"native lamp can shine through its own fixture");
    Require(!HoldsLight(caster,{6,18,7}),"nearby unrelated light keeps its occluders");
    Require(std::abs(caster.High.y-(17.9095f+.954883f))<.0001f,"latest pose applied");
    const auto saved=caster.High.y;
    caster.BoundsAskedFrame=0;caster.ParticleBoundsInvalid=true;caster.World[7]=100;
    glow::ShapeReads.push_back({9,staging,2,FrameNumber-READ_LATENCY,true,false});
    glow::ReadShapes(ctx.Get());
    Require(caster.High.y==saved&&caster.ParticleBoundsInvalid&&glow::ShapeReads.empty(),"rewritten geometry discarded");
    Lights.clear();Casters.clear();
}

static void FairMapUpdates()
{
    using namespace shadowmaps;
    // Four unbuilt maps among 17 selected lights. Keep offering the nearest
    // lamp first and dirty every map continually to stress the one-map budget.
    std::array<Light,17> lights{};
    for(auto &light:lights)light.BuiltFrame=1;
    for(auto i:{3,9,12,16})lights[i].BuiltFrame=0;
    for(unsigned frame=0;frame<1200;++frame) {
        ++FrameNumber;
        MapUpdateQueue queue;
        for(auto &light:lights)queue.Offer(light,&light==&lights[16]);
        Require(queue.Next&&queue.Gather==(queue.Next==&lights[16]),"matching caster gather");
        if(frame<4)Require(!queue.Next->BuiltFrame,"missing map on tie");
        queue.Next->BuiltFrame=FrameNumber;queue.Next->WaitingSince=0;
        if(frame>=16)for(auto &light:lights)Require(FrameNumber-light.BuiltFrame<17,"starved shadow map");
    }
}

static void ShaderLifetime(ID3D11Device *dev)
{
    using namespace glow;
    Require(CreateObjects(dev)&&ReducedLightShader==glow_transport::IndependentShader,"independent shader shared");
    const auto pixel=ReducedLightShader;
    std::string independent;
    ComPtr<ID3DBlob> legacy;
    Require(glow_transport::IndependentSources(LIGHT_SHADER, independent)&&
        glow_transport::Compile(independent,"ps_reduced_light","ps_5_0",legacy),"baseline light compiler");
    const auto shared=lightbuffer::CompileShader("ps_reduced_light","ps_5_0",independent.c_str());
    Require(shared&&legacy->GetBufferSize()==shared->GetBufferSize()&&
        !memcmp(legacy->GetBufferPointer(),shared->GetBufferPointer(),legacy->GetBufferSize()),"unchanged shader bytecode");
    Require(glow_transport::Prepare(dev,LIGHT_SHADER,960,514,48),"large list");
    const auto list=glow_transport::ListShader;
    Emitters[31].LastSeen=shadowmaps::FrameNumber;
    Reset(true);
    Require(Emitters.empty()&&!glow_transport::Indices&&!glow_transport::Parameters,"zone drops observations and tile resources");
    Require(CreateObjects(dev)&&pixel==ReducedLightShader&&list==glow_transport::ListShader&&
        pixel==glow_transport::IndependentShader,"zone retains device shaders");
    Require(glow_transport::Prepare(dev,LIGHT_SHADER,640,360,48)&&glow_transport::Parameters,"different size after zone");
    Reset();
    Require(!glow_transport::ListShader&&!glow_transport::IndependentShader&&!ReducedLightShader&&!UpsampleShader,
        "device teardown releases shaders");
}

static bool HarborLamp(ID3D11Device *dev)
{
    using namespace shadowmaps;
    // Camera, light, shade position and both projections from the Harbor
    // captures. The shade was drawn off its anchor before it left the screen.
    const uint64_t shade=0xc113f8be4185e42bull;
    FrameNumber=125374;
    Camera={936.242f,-22.762f,12.385f};
    CurrentOffset={-Camera.x,-Camera.y,-Camera.z};
    const XMFLOAT3 origin{938.822f,-20.566f,15.268f};
    const XMFLOAT3 lamp{938.790f,-22.467f,15.296f};
    const auto first=XMMatrixSet(.658606f,0,-.757572f,0,.237022f,1.85022f,.206058f,0,
        .744038f,-.167353f,.646839f,-.1f,.744038f,-.167353f,.646839f,0);
    const auto second=XMMatrixSet(-.168908f,0,-.989519f,0,.734531f,1.72241f,-.125382f,0,
        .904707f,-.397059f,-.154431f,-.1f,.904707f,-.397059f,-.154431f,0);
    D3D11_TEXTURE2D_DESC d{};d.Width=4;d.Height=4;d.MipLevels=d.ArraySize=d.SampleDesc.Count=1;
    d.Format=DXGI_FORMAT_R32_FLOAT;d.BindFlags=D3D11_BIND_SHADER_RESOURCE;
    ComPtr<ID3D11Texture2D> depth;
    Require(SUCCEEDED(dev->CreateTexture2D(&d,nullptr,&depth))&&
        SUCCEEDED(dev->CreateShaderResourceView(depth.Get(),nullptr,&ProbeDepth)),"Harbor depth view");
    const auto seed=[&](uint64_t key) {
        auto &held=HeldMeshes[key];held.Mesh.Key=key;held.Anchor=origin;
        held.Worlds={0,0,-1,origin.x,0,1,0,origin.y,1,0,0,origin.z};
        held.LastDrawn=FrameNumber-8187;held.InPlaceSince=held.LastDrawn-650;
    };
    const auto clearDraws=[](){MovingCasters.clear();MovingWorlds.clear();DrawnMeshes.clear();MovingThisFrame.clear();};
    auto &caster=Casters[9];caster.Mesh.Key=shade;caster.BoundsKnown=true;caster.FramesSeen=7745;
    caster.Low={938.398f,-23.051f,14.824f};caster.High={939.247f,-20.552f,15.712f};
    Require(HoldsLight(caster,lamp),"shade excluded by the static lamp map");
    ProbeWorldToClip=first;
    Require(IsOnScreen(lamp)&&!IsOnScreen(origin),"on-screen lamp with high anchor");
    seed(shade);
    DrawnMeshes.insert(shade);
    HoldMovingMeshes();
    Require(MovingCasters.empty(),"no duplicate while drawn");
    clearDraws();
    FrameNumber+=771;
    ProbeWorldToClip=second;
    Require(!IsOnScreen(lamp)&&!IsOnScreen(origin),"turned away from fixture");
    HoldMovingMeshes();
    const bool replayed=!MovingCasters.empty();
    std::cout<<"Harbor lamp offscreen duplicate casters: "<<MovingCasters.size()<<std::endl;
    clearDraws();
    HeldMeshes.clear();
    // A genuine moving fixture with a stable anchor still casts offscreen.
    MovingMeshes.insert(shade);
    seed(shade);
    HoldMovingMeshes();
    Require(MovingCasters.size()==1&&MovingCasters[0].Mesh.Key==shade&&MovingWorlds.size()==12,
        "preserve a real offscreen moving caster");
    clearDraws();
    // The final moving draw is collected before the classification boundary.
    // It must not recreate a held copy when the mesh settles later that frame.
    shadowmaps::Frame f{};Geometry g{};g.Key=shade;f.Records.push_back(g);
    XMFLOAT4 rows[ROW_COUNT]{};
    rows[4]={0,0,-1,origin.x+CurrentOffset.x};
    rows[5]={0,1,0,origin.y+CurrentOffset.y};
    rows[6]={1,0,0,origin.z+CurrentOffset.z};
    FindMovingMeshes(f,rows,CurrentOffset);
    for(unsigned i=0;i<20;++i) {
        FrameNumber+=30;
        if(i==19) {
            MovingCasters.push_back({g,0});DrawnMeshes.insert(shade);
            const float *world=&rows[4].x;MovingWorlds.assign(world,world+12);
        }
        FindMovingMeshes(f,rows,CurrentOffset);
    }
    Require(!MovingMeshes.contains(shade),"fixture settled");
    const bool retired=!HeldMeshes.contains(shade);
    HoldMovingMeshes();
    const bool clean=retired&&!HeldMeshes.contains(shade);
    clearDraws();
    ++FrameNumber;
    HoldMovingMeshes();
    const bool restored=!MovingCasters.empty();
    std::cout<<"Harbor duplicate after moving-to-static handoff: "<<restored<<std::endl;
    clearDraws();HeldMeshes.clear();Casters.clear();Anchors.clear();ProbeDepth.Reset();
    return !replayed&&clean&&!restored;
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
    unsigned background=0;
    for (unsigned frame=0; frame<52; ++frame) {
        shadowmaps::NextGpuSample(false);
        background+=shadowmaps::MeasureGpu;
    }
    Require(background==4,"sparse background GPU sampling");
    shadowmaps::NextGpuSample(true);
    Require(shadowmaps::MeasureGpu,"full GPU logging");
    shadowmaps::GpuStatsVisible=true;
    shadowmaps::NextGpuSample(false);
    Require(shadowmaps::MeasureGpu,"visible GPU statistics");
    shadowmaps::NextGpuSample(false);
    Require(!shadowmaps::MeasureGpu,"resume sparse sampling after overlay closes");
    RotatingHolder(d.Get());
    FairMapUpdates();
    if(!HarborLamp(d.Get()))return 5;
    ShaderLifetime(d.Get());
    lighting_diagnostics::CsvWriter log;
    Require(log.Open(),"open test timing log");
    log.Flush(true);
    FILE *reader=_fsopen(log.Path.c_str(),"rb",_SH_DENYNO);
    Require(reader!=nullptr && fgetc(reader)!=EOF,"flushed timing log readable during recording");
    fclose(reader);
    FILE *writer=_fsopen(log.Path.c_str(),"ab",_SH_DENYNO);
    Require(writer==nullptr,"simultaneous writer rejected");
    log.Close();
    std::cout<<"PASS rotating holder, fair map updates and scene shader lifetime. "<<checks<<" checks including 16 DX11 comparisons. Same scene retained up to one simulated hour, "
        "including 6136 ms and brief gaps. Cleared on loss, replacement, settings change and capture."<<std::endl;
}
