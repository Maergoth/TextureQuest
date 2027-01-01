// Offline test against a launcher-created lookup and its verified local DDS folder.
#include "material_upload.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>

static void Check(bool ok, const char* reason) {
    if (!ok) throw std::runtime_error(reason);
}

static std::vector<unsigned char> Read(const std::filesystem::path& path) {
    std::ifstream in(path,std::ios::binary|std::ios::ate);
    const auto bytes = in.tellg();
    Check(in.good() && bytes>0 && bytes<=(64<<20),"invalid fixture");
    std::vector<unsigned char> data(static_cast<size_t>(bytes));
    in.seekg(0);
    Check(bool(in.read(reinterpret_cast<char*>(data.data()),bytes)),"fixture read failed");
    return data;
}

int main(int argc, char** argv) {
    if (argc!=4) return 2;
    tq::TextureMap map;
    Check(map.Load(Read(argv[1])),"map rejected");
    const std::filesystem::path base(argv[2]);
    unsigned count=0, gloss=0, reflections=0;
    for (const auto& r : map.Rows) {
        const auto kind = tq::RegularMaterial(map,r);
        if (kind==tq::MaterialKind::None) continue;
        Check(tq::IsMaterial(map,r),"toggle omitted");
        auto altered=r;
        altered.TargetMips--;
        Check(tq::RegularMaterial(map,altered)==tq::MaterialKind::None,"invalid mip count accepted");
        const auto content=Read(base/map.Archives[r.Archive].Name);
        Check(r.PixelOffset+r.PixelBytes<=content.size(),"material read bounds");
        const auto* pixels=content.data()+r.PixelOffset;
        tq::Layout layout{r.Width,r.Height,r.Mips,r.Family};
        tq::Subresource levels[16]{}, packed[16]{};
        std::vector<unsigned char> scalar;
        if (kind==tq::MaterialKind::Gloss) {
            ++gloss;
            Check(tq::PackGloss(pixels,r.PixelBytes,scalar),"cannot represent gloss");
        } else if (kind==tq::MaterialKind::Reflection) {
            ++reflections;
            Check(r.Family==7 && tq::FamilyOf(31)==r.Family,"incorrect signed format");
        }
        uint64_t offset=0;
        for (unsigned m=0; m<r.TargetMips; ++m) {
            uint32_t pitch,rows;
            tq::LevelSize(r.Family,r.TargetWidth,r.TargetHeight,m,pitch,rows);
            Check(offset+uint64_t(pitch)*rows<=r.PixelBytes,"mip bounds");
            if (m>=r.TargetMips-r.Mips) {
                const unsigned i=m+r.Mips-r.TargetMips;
                levels[i]={pixels+offset,pitch};
                if (!scalar.empty()) packed[i]={scalar.data()+offset/2,pitch/2};
            }
            offset+=uint64_t(pitch)*rows;
        }
        Check(offset==r.PixelBytes,"native tail length differs");
        Check(map.Find(tq::Fingerprint(layout,levels),layout)==&r,"original lookup failed");
        if (!scalar.empty()) {
            XXH128_hash_t key;
            Check(tq::GlossKey(layout,packed,key) && map.Find(key,layout)==&r,"packed lookup failed");
            packed[0].RowPitch=1;
            Check(!tq::GlossKey(layout,packed,key),"bad pitch accepted");
        }
        ++count;
    }
    Check(count==std::stoul(argv[3]) && count>gloss+reflections && gloss && reflections,"incomplete coverage");
    std::cout<<"Checked "<<count<<" original chains including "<<gloss<<" gloss and "<<reflections<<" signed reflections.\n";
}
