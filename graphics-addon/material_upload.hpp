#pragma once
#include "texture_map.hpp"
#include <cstring>
#if defined(_M_X64)
#include <emmintrin.h>
#endif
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
            unsigned x = 0;
#if defined(_M_X64)
            // Every packed pixel must contain four copies of one nibble.
            // Verify eight at once, then duplicate each 16-bit word for the
            // exact BGRA bytes used by the original texture fingerprint.
            for (; x + 8 <= side; x += 8) {
                const auto q = _mm_loadu_si128(reinterpret_cast<const __m128i*>(p + x*2));
                const auto d = _mm_mullo_epi16(_mm_and_si128(q, _mm_set1_epi16(15)), _mm_set1_epi16(0x1111));
                if (_mm_movemask_epi8(_mm_cmpeq_epi16(q, d)) != 0xffff) return false;
                auto* out = reinterpret_cast<__m128i*>(row + x*4);
                _mm_storeu_si128(out, _mm_unpacklo_epi16(q,q));
                _mm_storeu_si128(out+1, _mm_unpackhi_epi16(q,q));
            }
#endif
            for (; x<side; ++x) {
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
    size_t i = 0;
#if defined(_M_X64)
    // SSE2, available on every x64 target. Compare adjacent bytes within
    // each BGRA pixel before quantizing. A non-scalar map must still fail.
    const auto mask = _mm_set1_epi32(255);
    for (; i + 8 <= bytes/4; i += 8) {
        const auto* src = reinterpret_cast<const __m128i*>(data + i*4);
        const auto a = _mm_loadu_si128(src), b = _mm_loadu_si128(src+1);
        const auto da = _mm_xor_si128(a, _mm_srli_epi32(a,8));
        const auto db = _mm_xor_si128(b, _mm_srli_epi32(b,8));
        const auto delta = _mm_and_si128(_mm_or_si128(da,db), _mm_set1_epi32(0xffffff));
        if (_mm_movemask_epi8(_mm_cmpeq_epi32(delta, _mm_setzero_si128())) != 0xffff) return false;
        const auto values = _mm_packs_epi32(_mm_and_si128(a,mask), _mm_and_si128(b,mask));
        // For x in [0,263], high16(x * ceil(65536/17)) equals floor(x / 17).
        // Replicate that 4-bit answer directly into the four packed channels.
        const auto nibbles = _mm_mulhi_epu16(_mm_add_epi16(values, _mm_set1_epi16(8)), _mm_set1_epi16(3856));
        _mm_storeu_si128(reinterpret_cast<__m128i*>(dst.data() + i*2), _mm_mullo_epi16(nibbles, _mm_set1_epi16(0x1111)));
    }
#endif
    for (; i<bytes/4; ++i) {
        const auto* v = data+i*4;
        if (v[0]!=v[1] || v[0]!=v[2] || v[0]!=v[3]) return false;
        const unsigned char b = static_cast<unsigned char>(((v[0]+8u)/17u)*17u);
        dst[i*2] = b;
        dst[i*2+1] = b;
    }
    return true;
}
} // namespace tq
