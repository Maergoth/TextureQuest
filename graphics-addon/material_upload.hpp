#pragma once
#include "texture_map.hpp"
#include <cstring>
#include <string_view>

namespace tq {

inline bool MaterialSize(uint32_t w, uint32_t h, uint32_t mips) {
    return w==h && w>=8 && w<=512 && std::has_single_bit(w) &&
           uint32_t(std::bit_width(w))==mips+2;
}

// Only the launcher's approved rows carry this prefix. Their original mip
// chain is stored at the end of the target, in the GPU's native representation.
enum class MaterialKind { None, Normal, Gloss, Reflection };
inline MaterialKind RegularMaterial(const TextureMap& map, const MapRow& r) {
    if (!map.Loose || !MaterialSize(r.Width,r.Height,r.Mips) || r.StockMember>=map.Strings.size())
        return MaterialKind::None;
    const std::string_view name(map.Strings.data()+r.StockMember,map.Strings.size()-r.StockMember);
    if (r.Width==512 && r.TargetWidth==2048 && r.TargetHeight==2048 && r.TargetMips==10) {
        if (r.Family==4 && name.starts_with("@tqmarr/normal/")) return MaterialKind::Normal;
        if (r.Family==4 && name.starts_with("@tqmarr/gloss/")) return MaterialKind::Gloss;
        if (r.Family==7 && name.starts_with("@tqmarr/reflection/")) return MaterialKind::Reflection;
        return MaterialKind::None;
    }
    if (r.TargetWidth!=1024 || r.TargetHeight!=1024 || r.TargetMips!=9) return MaterialKind::None;
    if (r.Family==4 && name.starts_with("@tq1k/normal/")) return MaterialKind::Normal;
    if (r.Family==4 && name.starts_with("@tq1k/gloss/")) return MaterialKind::Gloss;
    if (r.Family==7 && name.starts_with("@tq1k/reflection/")) return MaterialKind::Reflection;
    return MaterialKind::None;
}

// The map uses expanded BGRA for both uploads. Only the scalar ramp may
// arrive packed as B4G4R4A4. No generic color texture gets this conversion.
inline bool IsMaterial(const TextureMap& map, const MapRow& r) {
    if (RegularMaterial(map,r)!=MaterialKind::None) return true;
    if (!map.Loose || r.Family != 4 || r.Width != r.Height ||
        r.TargetWidth != r.Width*4 || r.TargetHeight != r.Height*4 || r.TargetMips != r.Mips+2)
        return false;
    constexpr char prefix[] = "cooked/characters/accessories/wearable_items_textures/exp03/mistmore_vanguard_01/mistmore_vanguard_01_";
    const char* name = map.Strings.data()+r.StockMember;
    if (std::strncmp(name, prefix, sizeof(prefix)-1)) return false;
    const char* suffix = name+sizeof(prefix)-1;
    return (r.Width == 512 && r.Mips == 8 && !std::strcmp(suffix,"bump.dds")) ||
           (r.Width == 256 && r.Mips == 7 && !std::strcmp(suffix,"spec.dds"));
}

inline bool GlossKey(const Layout& layout, const Subresource* levels, XXH128_hash_t& key) {
    if (layout.Family!=4 || !MaterialSize(layout.Width,layout.Height,layout.Mips) || !levels) return false;
    XXH3_state_t state;
    XXH3_128bits_reset(&state);
    unsigned char row[512*4];
    for (unsigned m=0; m<layout.Mips; ++m) {
        const unsigned side = layout.Width >> m;
        const auto& v = levels[m];
        if (!v.Data || v.RowPitch < 2*side) return false;
        for (unsigned y=0; y<side; ++y) {
            const auto* p = static_cast<const unsigned char*>(v.Data)+size_t(y)*v.RowPitch;
            for (unsigned x=0; x<side; ++x) {
                const unsigned char t = p[2*x];
                if (t != p[2*x+1] || (t & 15) != (t >> 4)) return false;
                std::memset(row+x*4,t,4);
            }
            XXH3_128bits_update(&state,row,side*4);
        }
    }
    key = XXH3_128bits_digest(&state);
    return true;
}

// Quantize one identical scalar across all four nibbles. No format change
// is exposed to the game, including when switching to the original view.
inline bool PackGloss(const unsigned char* data, uint64_t bytes, std::vector<unsigned char>& dst) {
    // The only larger upload is Marr's 2048 through 4 pixel scalar chain.
    constexpr uint64_t marrBytes = 4ull * (2048*2048-2*2) * 4 / 3;
    if (!data || !bytes || bytes % 4 || (bytes > (6u<<20) && bytes!=marrBytes)) return false;
    try { dst.resize(size_t(bytes/2)); } catch (const std::bad_alloc&) { return false; }
    for (size_t i=0; i<bytes/4; ++i) {
        const auto* v = data+i*4;
        if (v[0]!=v[1] || v[0]!=v[2] || v[0]!=v[3]) return false;
        const unsigned char b = static_cast<unsigned char>(((v[0]+8u)/17u)*17u);
        dst[i*2] = b;
        dst[i*2+1] = b;
    }
    return true;
}
} // namespace tq
