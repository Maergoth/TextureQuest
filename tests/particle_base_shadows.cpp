// Standalone DX11 regression fixture. Build with the renderer's normal
// include paths, d3d11.lib and user32.lib. Optional arg: XYZ float32 points.
#include "addon.cpp"
#include <stdexcept>
#include <cstdio>

namespace particle_test {
using namespace shadowmaps;
static void expect(bool ok, const char *why) { if (!ok) throw std::runtime_error(why); }
static void check(HRESULT hr) { expect(SUCCEEDED(hr), "Direct3D call failed"); }

static std::vector<XMFLOAT3> vertices(const char *file)
{
    std::vector<XMFLOAT3> data;
    if (!file)
        return {{-.35f,0,0},{.35f,0,0},{0,2,0},{-.35f,0,0},{0,2,0},{.35f,0,0}};
    FILE *input=nullptr;
    expect(!fopen_s(&input,file,"rb"),"points");
    XMFLOAT3 p;
    while (fread(&p,sizeof(p),1,input)==1)
    {
        // Tiny double-sided triangles on the points. The optional capture
        // contains vertices only, without original triangle connectivity.
        const XMFLOAT3 a={p.x-.008f,p.y,p.z}, b={p.x+.008f,p.y,p.z}, c={p.x,p.y+.016f,p.z+.004f};
        data.insert(data.end(),{a,b,c,c,b,a});
    }
    fclose(input);
    expect(!data.empty(),"empty point set");
    return data;
}

static void test(const char *points)
{
    ComPtr<ID3D11Device> dev;
    ComPtr<ID3D11DeviceContext> c;
    ComPtr<ID3D11DeviceContext1> ctx;
    check(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_HARDWARE,nullptr,0,nullptr,0,D3D11_SDK_VERSION,&dev,nullptr,&c));
    check(c.As(&ctx));
    LightLimit=512;
    CameraFound=OffsetKnown=MovingShadows=true;
    expect(CreateObjects(dev.Get()),"renderer resources");
    CurrentOffset={9.90417f,-6.93644f,-5.33829f};
    UploadOffset(ctx.Get());
    Geometry mesh{};
    const auto v=vertices(points);
    D3D11_BUFFER_DESC vb{UINT(v.size()*sizeof(XMFLOAT3)),D3D11_USAGE_IMMUTABLE,D3D11_BIND_VERTEX_BUFFER};
    D3D11_SUBRESOURCE_DATA data{v.data()};
    check(dev->CreateBuffer(&vb,&data,&mesh.VertexBuffer));
    ComPtr<ID3DBlob> code;
    expect(CompileShader(MOVING_CASTER_SHADER,"vs_5_0",code),"caster shader");
    D3D11_INPUT_ELEMENT_DESC input{"POSITION",0,DXGI_FORMAT_R32G32B32_FLOAT,0,0,D3D11_INPUT_PER_VERTEX_DATA,0};
    check(dev->CreateInputLayout(&input,1,code->GetBufferPointer(),code->GetBufferSize(),&mesh.Layout));
    mesh.Dynamic=true; mesh.Stride=12; mesh.Call.Count=UINT(v.size());
    mesh.Topology=D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST; mesh.IndexFormat=DXGI_FORMAT_R32_UINT;
    auto record=[&](UINT key,float x,bool dynamic=true){
        mesh.Key=key; mesh.Dynamic=dynamic;
        XMFLOAT4 rows[ROW_COUNT]{};
        rows[4]={1,0,0,CurrentOffset.x+x};
        rows[5]={0,1,0,CurrentOffset.y};
        rows[6]={0,0,1,CurrentOffset.z};
        auto &frame=CurrentFrame;
        frame.Rows.insert(frame.Rows.end(),rows,rows+ROW_COUNT);
        frame.Records.push_back(mesh);frame.Lamp.push_back(false);++frame.BaseRecords;
    };
    auto add=[](int slot,const XMFLOAT3 &p,bool particle) {
        SlotActive[slot]=true;SlotLights[slot]=1000+slot;
        auto &l=Lights[1000+slot];l.BuiltPosition=l.Position=p;l.Radius=256;l.Slot=slot;
        l.Particle=particle;l.GlowShown=true;l.LastSeen=l.BuiltFrame=FrameNumber;l.GlowColour={2,6,4};
    };
    constexpr int slots[]={0,2,3,5,6};
    constexpr XMFLOAT3 pos[]={{-.573f,2.193f,-1.811f},{-.624f,5.541f,-1.825f},{-.473f,8.422f,-2.008f},
                              {-.650f,9.740f,-.185f},{.451f,10.749f,-3.682f}};
    for(int i=0;i<5;++i)add(slots[i],pos[i],true);
    add(1,pos[0],false);
    record(1,0);record(1,0);record(2,0,false);record(3,0);record(4,500);
    SeeThroughMeshes.insert(3);
    DrawMovingMaps(ctx.Get());
    expect(!MovingMapUsed[0],"disabled pass");
    particle_moving::Request(true,7);
    MovingShadows=false;DrawMovingMaps(ctx.Get());expect(!MovingMapUsed[0],"disabled characters");
    MovingShadows=true;
    for(int slot:slots)Lights[1000+slot].LastSeen=FrameNumber-1;
    DrawMovingMaps(ctx.Get());expect(!MovingMapUsed[0],"stale lights");
    for(int slot:slots)Lights[1000+slot].LastSeen=FrameNumber;
    AppendParticleMovers(CurrentFrame);AppendParticleMovers(CurrentFrame);
    expect(MovingCasters.size()==1 && MovingCasters[0].Mesh.Key==1,"moving selection and deduplication");
    MovingCasters.clear();MovingWorlds.clear();MovingThisFrame.clear();
    DrawMovingMaps(ctx.Get());
    expect(!MovingMapUsed[1],"base-only casters leaked into an ordinary lamp");
    D3D11_TEXTURE2D_DESC td{};MovingTexture->GetDesc(&td);
    td.BindFlags=td.MiscFlags=0;td.CPUAccessFlags=D3D11_CPU_ACCESS_READ;td.Usage=D3D11_USAGE_STAGING;td.ArraySize=1;
    ComPtr<ID3D11Texture2D> stage;check(dev->CreateTexture2D(&td,nullptr,&stage));
    printf("vertices %u, face size %u\n",UINT(v.size()),td.Width);
    for(int slot:slots)
    {
        expect(MovingMapUsed[slot],"inactive native particle map");
        UINT pixels=0;
        for(UINT face=0;face<6;++face)
        {
            ctx->CopySubresourceRegion(stage.Get(),0,0,0,0,MovingTexture.Get(),UINT(slot)*6+face,nullptr);
            D3D11_MAPPED_SUBRESOURCE ms{};check(ctx->Map(stage.Get(),0,D3D11_MAP_READ,0,&ms));
            for(UINT y=0;y<td.Height;++y){
                auto row=reinterpret_cast<const float*>(static_cast<BYTE*>(ms.pData)+y*ms.RowPitch);
                for(UINT x=0;x<td.Width;++x) pixels+=row[x]<1.f;
            }
            ctx->Unmap(stage.Get(),0);
        }
        printf("slot %d, occupied depth pixels %u\n",slot,pixels);
        expect(pixels>0,"empty character shadow");
    }
    std::fill(std::begin(SlotActive),std::end(SlotActive),false);
    add(20,pos[0],true);DrawMovingMaps(ctx.Get());
    expect(particle_moving::Ready==1 && particle_moving::MeshesDrawn>0,"overflow map");
    CurrentFrame={};
    for(UINT i=0;i<MAX_MOVING+15;++i)record(500+i,100);
    record(10000,0);AppendParticleMovers(CurrentFrame);
    expect(MovingCasters.size()==MAX_MOVING && MovingCasters[0].Mesh.Key==10000,"priority and capacity");
    Reset();
    printf("PASS particle-only moving casters\n");
}
}
int main(int argc,char **argv)
{
    try { particle_test::test(argc>1?argv[1]:nullptr);return 0; }
    catch(const std::exception &e){printf("FAIL %s\n",e.what());return 1;}
}
