// Hidden DX11 host. Only reads stock files and the already-installed DDS map.
#include "texture_stream.hpp"
#include "stock_paks.hpp"
#include "config.hpp"
#include <fstream>
#include <iostream>
#include <set>
using Microsoft::WRL::ComPtr;
void check(bool good, const char* reason) {
    if (!good) { std::cerr<<"FAIL "<<reason<<" err "<<GetLastError()<<std::endl; std::exit(2); }
}
void hr(HRESULT value, const char* reason) {
    if (FAILED(value)) std::cerr<<"HRESULT "<<std::hex<<value<<std::dec<<" ";
    check(!FAILED(value),reason);
}
struct Sample {
    ComPtr<ID3D11Texture2D> Original;
    ComPtr<ID3D11ShaderResourceView> View;
    const tq::MapRow* Row;
    DXGI_FORMAT Format;
    bool Packed;
};
int main(int argc,char** argv) {
    SetErrorMode(SEM_FAILCRITICALERRORS|SEM_NOGPFAULTERRORBOX);
    tq::Config cfg; std::string err;
    check(tq::ReadConfig(L"TextureQuest.ini",cfg,err),"config");
    tq::TextureMap map;
    std::ifstream file(cfg.Map,std::ios::binary);
    const std::vector<unsigned char> raw(std::istreambuf_iterator<char>(file),{});
    check(map.Load(raw),"map");
    tq::DDSReader reader(cfg.Downloads,map);
    tq::StockPaks paks(cfg.GamePaks,map);
    auto wnd=CreateWindowExW(WS_EX_NOACTIVATE,L"STATIC",L"TextureQuest lab",WS_OVERLAPPEDWINDOW,
                             0,0,384,320,nullptr,nullptr,nullptr,nullptr);
    check(wnd!=nullptr,"window");
    if(argc>1 && !strcmp(argv[1],"--dxgi")) {
        ComPtr<IDXGIFactory1> factory;
        hr(CreateDXGIFactory1(IID_PPV_ARGS(&factory)),"DXGI test");
    }
    DXGI_SWAP_CHAIN_DESC swap{};
    swap.BufferDesc.Width=320;swap.BufferDesc.Height=240;swap.BufferDesc.Format=DXGI_FORMAT_R8G8B8A8_UNORM;
    swap.SampleDesc.Count=1;swap.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;
    swap.BufferCount=2;swap.OutputWindow=wnd;swap.Windowed=TRUE;
    ComPtr<IDXGISwapChain> chain;
    ComPtr<ID3D11Device> device;ComPtr<ID3D11DeviceContext> ctx;
    hr(D3D11CreateDeviceAndSwapChain(nullptr,D3D_DRIVER_TYPE_HARDWARE,nullptr,0,nullptr,0,D3D11_SDK_VERSION,
        &swap,&chain,&device,nullptr,&ctx),"create D3D11 device");
    std::cout<<"DX11 ready, addon "<<bool(GetModuleHandleW(L"TextureQuest.addon64"))<<std::endl;
    std::set<std::string> seen;
    std::vector<Sample> cases;
    for (const auto& r:map.Rows) {
        const std::string name=map.MemberName(r.StockMember);
        const auto kind=tq::RegularMaterial(map,r);
        std::string id;
        if(kind!=tq::MaterialKind::None) id=name.substr(0,name.find('/',name.find('/')+1));
        else if(tq::IsMaterial(map,r)) id=r.Width==512?"Righteousness normal":"Righteousness gloss";
        else if(r.Family<=3) id="BC"+std::to_string(r.Family);
        else continue;
        if(seen.contains(id))continue;
        auto data=reader.Acquire(r);
        check(bool(data),"DDS read");
        const bool material=tq::IsMaterial(map,r);
        std::vector<unsigned char> bytes;
        uint64_t total=0;
        for(unsigned m=0;m<r.Mips;++m){uint32_t p,h;tq::LevelSize(r.Family,r.Width,r.Height,m,p,h);total+=uint64_t(p)*h;}
        const unsigned char* start=nullptr;
        if(material) start=data.get()+r.PixelBytes-total;
        else {
            const auto pos=paks.Read(r,bytes);
            if(!pos||pos+total>bytes.size()) continue;
            start=bytes.data()+pos;
        }
        const bool gloss=kind==tq::MaterialKind::Gloss || id=="Righteousness gloss";
        for(int variant=0;variant<=(gloss?1:0);++variant) {
            const bool packed=variant!=0;
            std::vector<unsigned char> scalar;
            const auto* ptr=start;
            if(packed){check(tq::PackGloss(start,total,scalar),"pack original");ptr=scalar.data();}
            DXGI_FORMAT fmt=r.Family==1?DXGI_FORMAT_BC1_UNORM_SRGB:r.Family==2?DXGI_FORMAT_BC2_UNORM:
                r.Family==3?DXGI_FORMAT_BC3_UNORM:r.Family==7?DXGI_FORMAT_R8G8B8A8_SNORM:
                packed?DXGI_FORMAT_B4G4R4A4_UNORM:DXGI_FORMAT_B8G8R8A8_UNORM;
            D3D11_TEXTURE2D_DESC desc{};desc.Width=r.Width;desc.Height=r.Height;desc.MipLevels=r.Mips;
            desc.Format=r.Family==1?DXGI_FORMAT_BC1_TYPELESS:fmt;desc.ArraySize=1;desc.SampleDesc.Count=1;
            desc.BindFlags=D3D11_BIND_SHADER_RESOURCE;desc.Usage=D3D11_USAGE_IMMUTABLE;
            D3D11_SUBRESOURCE_DATA source[16]{};
            for(unsigned m=0;m<r.Mips;++m){uint32_t p,h;tq::LevelSize(r.Family,r.Width,r.Height,m,p,h);if(packed)p/=2;source[m]={ptr,p,p*h};ptr+=p*h;}
            Sample item{{},{},&r,fmt,packed};
            hr(device->CreateTexture2D(&desc,source,&item.Original),"stock create");
            D3D11_SHADER_RESOURCE_VIEW_DESC vd{};vd.Format=fmt;vd.ViewDimension=D3D11_SRV_DIMENSION_TEXTURE2D;vd.Texture2D.MipLevels=UINT_MAX;
            hr(device->CreateShaderResourceView(item.Original.Get(),r.Family==1?&vd:nullptr,&item.View),"stock view");
            std::cout<<id<<" packed="<<packed<<" "<<r.Width<<" -> "<<r.TargetWidth<<std::endl;
            cases.push_back(std::move(item));
        }
        seen.insert(id);
        if (seen.size()==11) break;
    }
    std::cout<<cases.size()<<" real DX11 views created"<<std::endl;
    auto observed=[&](Sample& test){
        auto* ptr=test.View.Get();
        ctx->PSSetShaderResources(2,1,&ptr);
        ComPtr<ID3D11ShaderResourceView> actual;
        ctx->PSGetShaderResources(2,1,&actual);
        return actual;
    };
    for(auto& test:cases)check(observed(test)==test.View,"first frame was not stock");
    std::cout<<"first binds were all original"<<std::endl;
    int left=0;
    for(int i=0;i<240;++i){
        Sleep(6);
        hr(chain->Present(0,0),"present");
        left=0;
        for(auto& test:cases) if(observed(test)==test.View) ++left;
        if(!left)break;
    }
    std::cout<<"still stock: "<<left<<std::endl;
    for(auto& test:cases){
        auto actual=observed(test);
        if(actual==test.View){std::cerr<<"miss "<<map.MemberName(test.Row->StockMember)<<" packed="<<test.Packed<<std::endl;continue;}
        const auto& r=*test.Row;
        D3D11_SHADER_RESOURCE_VIEW_DESC vd;actual->GetDesc(&vd);
        check(vd.Format==test.Format&&vd.Texture2D.MipLevels==(tq::IsMaterial(map,r)?r.Mips:r.TargetMips),"format or mip count");
        ComPtr<ID3D11Resource> res;actual->GetResource(&res);
        ComPtr<ID3D11Texture2D> tex;hr(res.As(&tex),"get texture");
        D3D11_TEXTURE2D_DESC desc;tex->GetDesc(&desc);
        check(desc.Width==r.TargetWidth&&desc.Height==r.TargetHeight&&desc.MipLevels==r.TargetMips,"target size");
        desc.Usage=D3D11_USAGE_STAGING;desc.BindFlags=0;desc.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
        ComPtr<ID3D11Texture2D> copy;
        hr(device->CreateTexture2D(&desc,nullptr,&copy),"staging");
        ctx->CopyResource(copy.Get(),tex.Get());
        auto data=reader.Acquire(r);
        std::vector<unsigned char> packed;
        const auto* ptr=data.get();
        if(test.Packed){check(tq::PackGloss(ptr,r.PixelBytes,packed),"quantize");ptr=packed.data();}
        for(unsigned m=0;m<r.TargetMips;++m){
            uint32_t pitch,rows;tq::LevelSize(r.Family,r.TargetWidth,r.TargetHeight,m,pitch,rows);
            if(test.Packed)pitch/=2;
            D3D11_MAPPED_SUBRESOURCE read{};
            hr(ctx->Map(copy.Get(),m,D3D11_MAP_READ,0,&read),"map");
            for(unsigned j=0;j<rows;++j) {
                check(!memcmp(static_cast<unsigned char*>(read.pData)+j*read.RowPitch,ptr,pitch),"GPU bytes");
                ptr+=pitch;
            }
            ctx->Unmap(copy.Get(),m);
        }
    }
    check(!left && cases.size()==14,"pre-stress coverage");
    // Reuse and destroy thousands of SRVs while workers run, then keep one
    // fresh generation per format. The first frame must always stay stock.
    ctx->ClearState();
    for(int pass=0;pass<128;++pass) {
        for(auto& test:cases){
            D3D11_SHADER_RESOURCE_VIEW_DESC vd;
            test.View->GetDesc(&vd);
            test.View.Reset();
            hr(device->CreateShaderResourceView(test.Original.Get(),&vd,&test.View),"replacement generation");
            check(observed(test)==test.View,"stale replacement reached fresh view");
        }
        ctx->ClearState();
        if(pass%12==0)hr(chain->Present(0,0),"stress present");
    }
    for(int i=0;i<240;++i){
        Sleep(4);
        hr(chain->Present(0,0),"rebind present");
        left=0;
        for(auto& test:cases) if(observed(test)==test.View) ++left;
        if(!left)break;
    }
    check(!left,"replacement generation never activated");
    std::cout<<"PASS 1792 creation/destroy cycles and final fresh generation"<<std::endl;
    // Release with work in flight to test add-on shutdown and cancellation.
    for(auto& test:cases){
        D3D11_SHADER_RESOURCE_VIEW_DESC vd;
        test.View->GetDesc(&vd);
        test.View.Reset();
        hr(device->CreateShaderResourceView(test.Original.Get(),&vd,&test.View),"teardown view");
    }
    ctx->ClearState();cases.clear();ctx->Flush();chain.Reset();ctx.Reset();device.Reset();DestroyWindow(wnd);
    check(!left&&seen.size()==11,"coverage");
    std::cout<<"PASS DX11 views, formats and byte-for-byte readback"<<std::endl;
}
