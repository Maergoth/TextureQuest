// Read-only verification of all active rows, plus any unmapped archives.
// Usage: compact_selfcheck <map> <objects directory> <unmatched rows> [compact reads]
#include "dds_reader.hpp"
#include <thread>
#include <atomic>
#include <fstream>
#include <iostream>
#include <chrono>
#include <filesystem>
#include <algorithm>
#include <string>
using namespace tq;
using std::chrono::duration;
using std::chrono::steady_clock;
static bool native(const TextureMap& map, const MapRow& r, const unsigned char* data) {
    const auto kind=RegularMaterial(map,r);
    if(!IsMaterial(map,r)) return true;
    const bool gloss=kind==MaterialKind::Gloss || (kind==MaterialKind::None && r.Width==256);
    std::vector<unsigned char> scalar;
    if(gloss && !PackGloss(data,r.PixelBytes,scalar)) return false;
    uint64_t offset=0;
    Layout layout{r.Width,r.Height,r.Mips,r.Family};
    Subresource levels[16]{}, packed[16]{};
    for(uint32_t m=0;m<r.TargetMips;m++) {
        uint32_t pitch,lines;LevelSize(r.Family,r.TargetWidth,r.TargetHeight,m,pitch,lines);
        if(offset+uint64_t(pitch)*lines>r.PixelBytes) return false;
        if(m>=r.TargetMips-r.Mips){
            const auto i=m+r.Mips-r.TargetMips;
            levels[i]={data+offset,pitch};
            if(gloss) packed[i]={scalar.data()+offset/2,pitch/2};
        }
        offset+=uint64_t(pitch)*lines;
    }
    XXH128_hash_t key{};
    auto same=[&](const MapRow* target){return target && !std::memcmp(target,&r,sizeof(r));};
    return offset==r.PixelBytes && same(map.Find(Fingerprint(layout,levels),layout)) &&
      (!gloss || (GlossKey(layout,packed,key) && same(map.Find(key,layout))));
}

int wmain(int argc,wchar_t** argv) {
    if (argc==2 && std::wstring_view(argv[1])==L"--index")
        return compact::Resource() ? 0 : 8;
    if(argc!=4 && argc!=5)return 2;
    std::ifstream f(argv[1],std::ios::binary);
    std::vector<unsigned char> raw(std::istreambuf_iterator<char>(f),{});
    TextureMap map;
    if(!map.Load(raw)||!map.Loose)return 3;
    std::vector<MapRow> rows=map.Rows;
    // Unmatched archives can be listed separately to check their decoded hashes.
    std::ifstream extra{std::filesystem::path(argv[3])};
    MapRow r{};
    while(extra>>r.Archive>>r.TargetWidth>>r.TargetHeight>>r.TargetMips>>r.TargetFamily>>r.PixelBytes){
        if(r.Archive>=map.Archives.size())return 4;
        r.Family=r.TargetFamily;r.PixelOffset=128;
        rows.push_back(r);
    }
    if (!extra.eof() || !compact::Resource() || rows.empty()) return 6;
    size_t expected = 0;
    if (argc==5) {
        const std::wstring input(argv[4]);
        if (input.empty() || input.find_first_not_of(L"0123456789")!=std::wstring::npos ||
            input.size()>8) return 7;
        expected = std::stoul(input);
    }
    DDSReader reader(std::wstring(argv[2])+L"\\",map,0,0);
    std::atomic<size_t> cursor{},fail{},materials{};
    std::mutex log;
    auto worker=[&]{
        for(;;){
            size_t i=cursor.fetch_add(1);
            if(i>=rows.size())return;
            const auto& row=rows[i];
            auto px=reader.Acquire(row);
            const bool ok=px && native(map,row,px.get());
            if(!ok) {
                ++fail;
                std::lock_guard guard(log);
                std::cerr<<"FAIL index "<<i<<" archive "<<row.Archive<<" sha_read="<<bool(px)<<std::endl;
            } else if(IsMaterial(map,row)) ++materials;
            if(i && !(i%5000)){std::lock_guard guard(log);std::cout<<i<<std::endl;}
        }
    };
    const auto start=steady_clock::now();
    std::vector<std::thread> pool;
    for(int i=0;i<6;++i) pool.emplace_back(worker);
    for(auto& thread:pool)thread.join();
    std::cout<<"rows "<<rows.size()<<" material/native checks "<<materials<<" compact reads "<<reader.CompactLoads
             <<" failures "<<fail<<" seconds "<<duration<double>(steady_clock::now()-start).count()<<std::endl;
    return fail || reader.Snapshot().Loads!=rows.size() || (argc==5 && expected!=reader.CompactLoads.load()) ? 1:0;
}
