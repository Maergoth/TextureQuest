#pragma once
#include "material_upload.hpp"
#include <bcrypt.h>

// Find the resource in this module, even when loaded as a ReShade add-on.
extern "C" IMAGE_DOS_HEADER __ImageBase;

namespace tq::compact {
#pragma pack(push, 1)
struct Record {
    unsigned char Source[32], Decoded[32], Mode;
    uint32_t Width, PixelBytes, Family, Bytes;
};
#pragma pack(pop)
static_assert(sizeof(Record)==81);
inline constexpr size_t Count = 39429;

// SHA-256 of the complete, sorted compact-v1.bin roster. The versioned
// resource is immutable. No lookup files from the cache can add identities.
inline const unsigned char* Resource() {
    static const auto* table = []() -> const unsigned char* {
        auto module = reinterpret_cast<HMODULE>(&__ImageBase);
        HRSRC resource = FindResourceW(module,MAKEINTRESOURCEW(661),RT_RCDATA);
        if (!resource || SizeofResource(module,resource)!=Count*sizeof(Record)) return nullptr;
        HGLOBAL loaded = LoadResource(module,resource);
        if (!loaded) return nullptr;
        auto* bytes = static_cast<unsigned char*>(LockResource(loaded));
        constexpr unsigned char expected[] = {
            0xb3,0xb2,0xe5,0xa6,0xe5,0x45,0xb9,0x08,0x44,0x49,0x34,0x80,0x7b,0xe0,0x16,0x92,
            0x8d,0x65,0xc0,0x33,0xb6,0x2a,0x7d,0x3a,0x5e,0x65,0xd6,0x59,0xa1,0x2a,0x74,0xd1
        };
        unsigned char hash[32];
        if (!bytes || BCryptHash(BCRYPT_SHA256_ALG_HANDLE,nullptr,0,bytes,ULONG(Count*sizeof(Record)),hash,32)<0 ||
            std::memcmp(hash,expected,32)) return nullptr;
        return bytes;
    }();
    return table;
}

inline bool Find(const TextureMap& map, const MapRow& row, const MapArchive& file, Record& result) {
    const auto* table = Resource();
    if (!table) return false;
    size_t lo=0, hi=Count;
    while (lo<hi) {
        const size_t mid = lo+(hi-lo)/2;
        const auto* record = table+mid*sizeof(Record);
        const auto order = std::memcmp(file.Digest.data(),record,32);
        if (order<0) hi=mid;
        else if (order>0) lo=mid+1;
        else {
            std::memcpy(&result,record,sizeof(result));
            if (file.Bytes!=result.Bytes || row.PixelBytes!=result.PixelBytes ||
                row.TargetFamily!=result.Family || row.PixelOffset!=128) return false;
            // A color texture may have multiple source layouts. Its decoded
            // digest must always equal the canonical DDS digest.
            if (result.Mode==2)
                return !IsMaterial(map,row) && !std::memcmp(result.Source,result.Decoded,32);
            if (row.Width!=result.Width) return false;
            const auto kind = RegularMaterial(map,row);
            return (result.Mode==3 && kind==MaterialKind::Gloss) ||
                   (result.Mode==4 && kind==MaterialKind::Normal);
        }
    }
    return false;
}
} // namespace tq::compact
