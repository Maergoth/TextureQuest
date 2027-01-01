#include "material_upload.hpp"
#include <fstream>
#include <iostream>
#include <stdexcept>

static void Require(bool ok, const char* reason) {
    if (!ok) throw std::runtime_error(reason);
}
static std::vector<unsigned char> Read(const char* path) {
    std::ifstream stream(path, std::ios::binary);
    Require(stream.good(),"missing fixture");
    return std::vector<unsigned char>(std::istreambuf_iterator<char>(stream),{});
}

// Arguments are a launcher-generated TQMAP002 and two locally assembled DDSs.
int main(int argc, char** argv) {
    if (argc != 4) return 2;
    tq::TextureMap map;
    Require(map.Load(Read(argv[1])), "map rejected");
    int matches = 0;
    for (const auto& r : map.Rows) {
        if (!tq::IsMaterial(map,r) || tq::RegularMaterial(map,r)!=tq::MaterialKind::None) continue;
        const bool gloss = r.Width == 256;
        const auto content = Read(argv[gloss ? 3 : 2]);
        Require(r.PixelOffset + r.PixelBytes <= content.size(), "material read bounds");
        const auto* pixels = content.data()+r.PixelOffset;
        const size_t skip = 4ull*20*r.Width*r.Height;
        std::vector<unsigned char> packed;
        if (gloss) Require(tq::PackGloss(pixels,r.PixelBytes,packed),"gloss quantization");
        tq::Layout layout{r.Width,r.Height,r.Mips,4};
        tq::Subresource levels[16]{}, compact[16]{};
        std::vector<std::vector<unsigned char>> padded(16);
        size_t offset = skip;
        for (uint32_t m=0; m<r.Mips; ++m) {
            const uint32_t side = r.Width>>m;
            Require(offset+4ull*side*side <= r.PixelBytes,"mip bounds");
            levels[m] = {pixels+offset,4*side};
            if (gloss) {
                const uint32_t pitch = 2*side+16;
                padded[m].assign(side*pitch,0xba);
                for (uint32_t y=0; y<side; ++y)
                    std::memcpy(padded[m].data()+y*pitch,packed.data()+offset/2+y*2*side,2*side);
                compact[m] = {padded[m].data(),pitch};
            }
            offset += 4ull*side*side;
        }
        Require(offset==r.PixelBytes,"incorrect tail position");
        Require(map.Find(tq::Fingerprint(layout,levels),layout)==&r,"BGRA stock lookup");
        if (gloss) {
            XXH128_hash_t key;
            Require(tq::GlossKey(layout,compact,key) && map.Find(key,layout)==&r,"4444 stock lookup");
            padded[0][0]^=1;
            Require(!tq::GlossKey(layout,compact,key),"non-scalar 4444 accepted");
            padded[0][0]^=1;
            compact[0].RowPitch=1;
            Require(!tq::GlossKey(layout,compact,key),"bad pitch accepted");
            const unsigned char rgba[4]{0,1,0,0};
            Require(!tq::PackGloss(rgba,4,packed),"non-scalar target accepted");
        }
        ++matches;
    }
    Require(matches==2,"unexpected material count");
    std::cout<<"PASS: both material keys, original mip chains, padded 4444 and negative checks\n";
}
