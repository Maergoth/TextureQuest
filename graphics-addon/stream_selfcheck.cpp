// Local, read-only checks: stream_selfcheck.exe <TQMAP002> <objects>.
// Uses the Windows software device; no game, window or add-on is loaded.
#include "texture_stream.hpp"
#include <barrier>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <filesystem>

using Clock = std::chrono::steady_clock;
using Microsoft::WRL::ComPtr;
static void Check(bool ok, const char* what) {
    if (!ok) throw std::runtime_error(what);
}
static void CheckGloss() {
    // Exercise a complete chain, including an unaligned input, all 256 levels
    // and the 4-pixel mip that falls through to the scalar path.
    constexpr unsigned pixels = 16*16 + 8*8 + 4*4;
    unsigned char raw[pixels*4+1], expected[pixels*4];
    for (unsigned i=0; i<pixels; ++i) {
        const int level = i%256;
        std::memset(raw+1+i*4,level,4);
        std::memset(expected+i*4,((level+8)/17)*17,4);
    }
    std::vector<unsigned char> packed;
    Check(tq::PackGloss(raw+1,pixels*4,packed) && packed.size()==pixels*2,"pack gloss");
    const tq::Subresource levels[] = {{packed.data(),32}, {packed.data()+512,16}, {packed.data()+640,8}};
    const auto reference = XXH3_128bits(expected,sizeof(expected));
    XXH128_hash_t key;
    Check(tq::GlossKey({16,16,3,4},levels,key) && key.low64==reference.low64 &&
          key.high64==reference.high64,"gloss fingerprint");
    for (unsigned i=0; i<32; ++i) {
        packed[i]^=1;
        Check(!tq::GlossKey({16,16,3,4},levels,key),"invalid packed gloss");
        packed[i]^=1;
    }
    for (unsigned i=1; i<=32; ++i) {
        raw[i]^=1;
        Check(!tq::PackGloss(raw+1,pixels*4,packed),"non-scalar gloss");
        raw[i]^=1;
    }
}
static void Bench(const std::wstring& path, const tq::TextureMap& map,
                  const std::vector<const tq::MapRow*>& route, bool legacyLimit) {
    tq::DDSReader reader(path, map, legacyLimit ? 64ull << 20 : tq::DDSReader::DefaultBytes,
                         legacyLimit ? 16 : tq::DDSReader::DefaultEntries);
    for (unsigned pass=0; pass<2; ++pass) {
        const auto before=reader.Snapshot();
        const auto t=Clock::now();
        for (auto* row:route) Check(bool(reader.Acquire(*row)), "bench load");
        const double ms=std::chrono::duration<double,std::milli>(Clock::now()-t).count();
        const auto after=reader.Snapshot();
        Check(after.Bytes <= (legacyLimit ? 64ull << 20 : tq::DDSReader::DefaultBytes), "cache overflow");
        if (pass==1) Check(after.Hits-before.Hits==(legacyLimit?0:route.size()),"second pass reuse");
        std::cout<<(legacyLimit?"64 MiB":"1 GiB")<<" pass "<<pass+1<<": "<<ms<<" ms, "
                 <<after.Loads-before.Loads<<" loads, "<<after.Hits-before.Hits<<" hits, "
                 <<(after.Bytes>>20)<<" MiB cached\n";
    }
}
struct Handle { uint64_t handle; };
int wmain(int argc, wchar_t** argv) {
    if (argc!=3) return 2;
    SetErrorMode(SEM_FAILCRITICALERRORS|SEM_NOGPFAULTERRORBOX);
    std::cout << std::unitbuf;
    CheckGloss();
    std::ifstream file(argv[1],std::ios::binary);
    const std::vector<unsigned char> raw(std::istreambuf_iterator<char>(file),{});
    tq::TextureMap map;
    Check(map.Load(raw)&&map.Loose,"map");
    const std::wstring path=std::wstring(argv[2])+L"\\";
    std::vector<const tq::MapRow*> route;
    for (const auto& row:map.Rows) {
        if (row.TargetWidth!=1024 || tq::RegularMaterial(map,row)==tq::MaterialKind::None) continue;
        if (std::none_of(route.begin(), route.end(), [&](const auto* item){return item->Archive==row.Archive;}))
            route.push_back(&row);
        if (route.size()==96) break;
    }
    Check(route.size()==96,"real fixture count");
    Bench(path,map,route,true);
    Bench(path,map,route,false);

    tq::DDSReader reader(path,map,6ull<<20,1);
    std::barrier start(9);
    std::thread threads[8];
    tq::DDSReader::Pixels pins[8];
    for (unsigned i=0;i<8;++i) threads[i]=std::thread([&,i] {
        start.arrive_and_wait();
        pins[i]=reader.Acquire(*route[0]);
    });
    start.arrive_and_wait();
    for (auto& t:threads) t.join();
    Check(reader.Snapshot().Loads==1 && reader.Snapshot().Hits==7, "duplicate load");
    for (auto& pin:pins) Check(pin && pin==pins[0],"shared lifetime");
    auto changed=*route[0];++changed.TargetWidth;
    Check(!reader.Acquire(changed),"mismatched geometry hit");
    Check(bool(reader.Acquire(*route[1])) && reader.Snapshot().Evictions==1,"eviction");
    const auto again=reader.Acquire(*route[0]);
    Check(again && again!=pins[0] && std::memcmp(again.get(),pins[0].get(),route[0]->PixelBytes)==0,
          "pin across eviction");
    const auto id=route[2]->Archive;
    map.Archives[id].Digest[1]^=1;
    Check(!reader.Acquire(*route[2]),"incorrect file hash");
    map.Archives[id].Digest[1]^=1;
    Check(bool(reader.Acquire(*route[2])),"retry after invalid digest");
    std::cout<<"PASS duplicate loads, eviction, cross-thread pins, invalid geometry and invalid digest\n";

    ComPtr<ID3D11Device> dev;
    Check(SUCCEEDED(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_WARP,nullptr,0,nullptr,0,D3D11_SDK_VERSION,
                                     &dev,nullptr,nullptr)), "WARP");
    tq::DDSReader cache(path,map);
    tq::TextureStream stream(map,cache);
    Check(stream.Start(),"start");
    const tq::MapRow* row=nullptr;
    for (auto* r:route) if(tq::RegularMaterial(map,*r)==tq::MaterialKind::Normal){row=r;break;}
    Check(row!=nullptr,"normal");
    D3D11_SHADER_RESOURCE_VIEW_DESC desc{};
    desc.Format=DXGI_FORMAT_B8G8R8A8_UNORM;
    desc.ViewDimension=D3D11_SRV_DIMENSION_TEXTURE2D;desc.Texture2D.MipLevels=UINT_MAX;
    constexpr uintptr_t owner=42;
    const Handle handles[]={{0},{7},{0},{64}};
    const Handle cleared[128]{};
    Check(!stream.Resolve(owner,false,cleared,128,[](Handle*){Check(false,"null SRVs invoked binder");}),
          "null SRV range must bypass lookup");
    bool observed=false;
    auto checkView=[&](bool original,uintptr_t device) {
        const Handle padded[128]={{0},{7},{0},{64},{7}};
        bool wide=stream.Resolve(device,original,padded,128,[&](Handle* views) {
            Check(views[1].handle && views[1].handle!=7 && views[1].handle==views[4].handle,
                  "repeat binding lost");
            for(unsigned i=0;i<128;++i)
                if(i!=1&&i!=4)Check(views[i].handle==padded[i].handle,"trailing slots changed");
        });
        observed=false;
        bool ok=stream.Resolve(device,original,handles,4,[&](Handle* views) {
            Check(!views[0].handle && views[1].handle!=7 && !views[2].handle && views[3].handle==64,
                "unrelated bindings changed");
            observed=true;
        });
        Check(ok==observed,"callback");
        Check(wide==ok,"wide binding mismatch");
        return ok;
    };
    auto finish=[&] {
        const auto until=Clock::now()+std::chrono::seconds(10);
        for (;;) {
            stream.Present(owner,dev.Get());
            const auto info=stream.Snapshot();
            if (!info.Working&&!info.Waiting&&!info.Ready)break;
            Check(Clock::now()<until,"timeout");
            Sleep(1);
        }
    };
    auto wrong=desc;wrong.Format=DXGI_FORMAT_B4G4R4A4_UNORM;
    Check(!stream.Enqueue(owner,7,*row,wrong),"packed normal accepted");
    Check(stream.Enqueue(owner,7,*row,desc)&&!checkView(false,owner),"cold original");
    stream.Forget(7);
    Check(stream.Enqueue(owner,7,*row,desc),"handle reuse");
    finish();
    Check(stream.Snapshot().Uploaded==1 && stream.Snapshot().WorkerUploads==0,"stale upload");
    Check(checkView(false,owner)&&!checkView(true,owner)&&checkView(false,owner)&&!checkView(false,owner+1),
        "original toggle or device isolation");
    Check(cache.Snapshot().Loads==1,"toggle read disk");
    stream.Forget(7);
    Check(!checkView(false,owner),"destroyed view bound");
    auto bad=*row;bad.PixelBytes-=1;
    Check(stream.Enqueue(owner,7,bad,desc),"bad layout test");
    finish();
    Check(stream.Snapshot().Failed==1&&!checkView(false,owner),"bad file didn't stay stock");
    for(unsigned i=0;i<256;++i) Check(stream.Enqueue(owner,i+1,*row,desc),"enqueue");
    Sleep(80);
    Check(stream.Snapshot().ReadyBytes<=64ull<<20 && stream.Snapshot().Waiting>0,"backpressure");
    stream.ForgetDevice(owner);
    finish();
    Check(!stream.Snapshot().Views&&!stream.Snapshot().Ready&&!checkView(false,owner),"device cleanup");
    for(unsigned i=0;i<256;++i) Check(stream.Enqueue(owner,i+1,*row,desc),"stop fixture");
    Sleep(50);
    stream.Stop();
    Check(!stream.Enqueue(owner,7,*row,desc) && !stream.Snapshot().Working, "shutdown");
    std::cout<<"PASS frame-budgeted fallback, cancellation, handle reuse, original toggle, rollback to stock, "
                "device isolation, queue backpressure, shutdown\n";
}
