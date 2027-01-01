// Offline shader and moving-cube lifetime checks. No EQ2 process or add-on host required.
#include "addon.cpp"
#include <stdexcept>

namespace lamp_test
{
using Microsoft::WRL::ComPtr;
void Require(bool result, const char *message)
{
    if (!result) throw std::runtime_error(message);
}

void Compile(const std::string &source, const char *entry, const char *target, const D3D_SHADER_MACRO *macros=nullptr)
{
    ComPtr<ID3DBlob> code, errors;
    HRESULT result=D3DCompile(source.c_str(),source.size(),entry,macros,nullptr,entry,target,
        D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code,&errors);
    if (errors) printf("%s\n",static_cast<const char *>(errors->GetBufferPointer()));
    Require(SUCCEEDED(result),entry);
}

void CheckFilter(ID3D11Device *device,ID3D11DeviceContext *ctx,UINT size)
{
    using namespace shadowmaps;
    std::string source=std::string(LAMP_FILTER)+R"(
TextureCubeArray<float> Maps : register(t0);
SamplerState PointMap : register(s0);
SamplerComparisonState Compare : register(s1);
RWTexture2D<float> Result : register(u0);
[numthreads(64,1,1)]
void main(uint3 id : SV_DispatchThreadID)
{
    float3 axis=normalize(float3(((int)id.x-128)*.0005,0,1));
    float3 t,b;
    LampFrame(axis,t,b);
    Result[id.xy]=LampPCSS(Maps,PointMap,Compare,axis,t,b,0,.99,4,.05,10,.04,false,true);
}
)";
    ComPtr<ID3DBlob> code,errors;
    Require(SUCCEEDED(D3DCompile(source.c_str(),source.size(),"filter",nullptr,nullptr,"main","cs_5_0",
        D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code,&errors)),"filter compile");
    ComPtr<ID3D11ComputeShader> shader;
    Require(SUCCEEDED(device->CreateComputeShader(code->GetBufferPointer(),code->GetBufferSize(),nullptr,&shader)),"filter CS");
    D3D11_TEXTURE2D_DESC td={256,1,1,1,DXGI_FORMAT_R32_FLOAT,{1,0},D3D11_USAGE_DEFAULT,D3D11_BIND_UNORDERED_ACCESS};
    ComPtr<ID3D11Texture2D> target,read;
    ComPtr<ID3D11UnorderedAccessView> uav;
    Require(SUCCEEDED(device->CreateTexture2D(&td,nullptr,&target)),"target");
    Require(SUCCEEDED(device->CreateUnorderedAccessView(target.Get(),nullptr,&uav)),"UAV");
    td.Usage=D3D11_USAGE_STAGING;
    td.BindFlags=0;
    td.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
    Require(SUCCEEDED(device->CreateTexture2D(&td,nullptr,&read)),"staging");
    D3D11_SAMPLER_DESC sd={};
    sd.AddressU=sd.AddressV=sd.AddressW=D3D11_TEXTURE_ADDRESS_CLAMP;
    sd.ComparisonFunc=D3D11_COMPARISON_LESS_EQUAL;
    ComPtr<ID3D11SamplerState> point,compare;
    Require(SUCCEEDED(device->CreateSamplerState(&sd,&point)),"point sampler");
    sd.Filter=D3D11_FILTER_COMPARISON_MIN_MAG_LINEAR_MIP_POINT;
    Require(SUCCEEDED(device->CreateSamplerState(&sd,&compare)),"comparison sampler");
    std::vector<float> depth(size*size,1);
    for (UINT y=0;y<size;++y) std::fill_n(&depth[y*size],size/2,.98f);
    ctx->UpdateSubresource(MovingTexture.Get(),4,nullptr,depth.data(),size*4,0);
    ctx->CSSetShader(shader.Get(),nullptr,0);
    ctx->CSSetShaderResources(0,1,MovingView.GetAddressOf());
    ctx->CSSetUnorderedAccessViews(0,1,uav.GetAddressOf(),nullptr);
    ctx->CSSetSamplers(0,1,point.GetAddressOf());
    ctx->CSSetSamplers(1,1,compare.GetAddressOf());
    ctx->Dispatch(4,1,1);
    ctx->ClearState();
    ctx->CopyResource(read.Get(),target.Get());
    D3D11_MAPPED_SUBRESOURCE data{};
    Require(SUCCEEDED(ctx->Map(read.Get(),0,D3D11_MAP_READ,0,&data)),"readback");
    const auto *v=static_cast<const float *>(data.pData);
    printf("%u shadow %.3f middle %.3f lit %.3f\n",size,v[0],v[128],v[255]);
    Require(v[0]==0 && std::abs(v[128]-.5f)<.01f && v[255]==1,"visibility");
    for(int i=1;i<256;++i)
        Require(v[i]>=v[i-1]-.001f && v[i]-v[i-1]<.08f,"smooth edge");
    ctx->Unmap(read.Get(),0);
}

void Test(bool hardware)
{
    using namespace shadowmaps;
    std::string maxLights=std::to_string(MAX_LIGHTS), reach=std::to_string(LIGHT_REACH),
        culled=std::to_string(shadows::MAX_CULLED_LAMPS);
    const D3D_SHADER_MACRO macros[] = { {"MAX_LIGHTS",maxLights.c_str()}, {"MIDDLE_START","16"},
        {"FAR_START","64"}, {"EXTRA_START","256"}, {"MIDDLE_FACE_SIZE","512"}, {"FAR_FACE_SIZE","256"},
        {"LIGHT_REACH",reach.c_str()}, {"MAX_CULLED_LAMPS",culled.c_str()}, {nullptr,nullptr} };
    for(const auto &s:shadows::ListShaders()) Compile(shadows::SHADOW_SHADER,s.Entry,s.Target,macros);
    std::string pixel,compute,independent;
    Require(glow_transport::Sources(glow::LIGHT_SHADER,pixel,compute),"transport sources");
    Require(glow_transport::IndependentSources(glow::LIGHT_SHADER,independent),"independent sources");
    Compile(pixel,"ps_reduced_light","ps_5_0");
    Compile(compute,"cs_transport","cs_5_0");
    Compile(independent,"ps_reduced_light","ps_5_0");
    Compile(glow::LIGHT_SHADER,"ps_upsample","ps_5_0");
    Compile(glow::LIGHT_SHADER,"ps_upsample_smooth","ps_5_0");
    printf("Compiled %zu lamp and glow shader entries\n",shadows::ListShaders().size()+5);
    ComPtr<ID3D11Device> dev;
    ComPtr<ID3D11DeviceContext> ctx;
    Require(SUCCEEDED(D3D11CreateDevice(nullptr,hardware ? D3D_DRIVER_TYPE_HARDWARE : D3D_DRIVER_TYPE_WARP,
        nullptr,0,nullptr,0,D3D11_SDK_VERSION,&dev,nullptr,&ctx)),"D3D11 device");
    printf("Adapter %s\n",hardware ? "hardware" : "WARP");
    for (UINT size : { PREFERRED_MOVING_FACE_SIZE,FALLBACK_MOVING_FACE_SIZE })
    {
        Require(CreateMovingArray(dev.Get(),size),"moving array");
        D3D11_TEXTURE2D_DESC desc{};
        MovingTexture->GetDesc(&desc);
        Require(desc.Width==size && desc.Height==size && desc.ArraySize==96 && MOVING_FACE_SIZE==size,"dimensions");
        for (UINT i=0;i<96;++i)
        {
            D3D11_DEPTH_STENCIL_VIEW_DESC face{};
            MovingFaceViews[i]->GetDesc(&face);
            Require(face.Texture2DArray.FirstArraySlice==i && face.Format==DXGI_FORMAT_D32_FLOAT,"face index");
        }
        CheckFilter(dev.Get(),ctx.Get(),size);
        auto *previous=MovingTexture.Get();
        Require(!CreateMovingArray(dev.Get(),0) && MovingTexture.Get()==previous && MOVING_FACE_SIZE==size,"failed allocation");
        printf("Verified %u x %u x 96 faces and failed allocation\n",size,size);
    }
    Require(SUCCEEDED(dev->GetDeviceRemovedReason()),"device lost");
    ctx->ClearState();
    printf("PASS moving lamp shadows\n");
}
}
int main(int argc, char **argv)
{
    if(argc>2 || (argc==2 && std::string(argv[1])!="--hardware")) return 2;
    try { lamp_test::Test(argc==2); return 0; }
    catch(const std::exception &error) { printf("FAILED %s\n",error.what()); return 1; }
}
