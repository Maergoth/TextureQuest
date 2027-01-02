#pragma once
// The caller checks the reconstructed DDS against the embedded decoded
// SHA-256 and the original lookup layout before exposing texels to the game.
#include "texture_map.hpp"
#include <zstd.h>
#include <emmintrin.h>
#include <memory>

namespace tq::compact {
namespace detail {
using Byte = unsigned char;
using Bytes = std::vector<Byte>;

// texturequest_materials.BGRA, as little endian words. Never evaluate the
// floating-point palette on the player's CPU.
inline constexpr uint32_t Palette[256] = {
    0x00000000u, 0x11111111u, 0x22222222u, 0x33333333u, 0x44444444u, 0x55555555u, 0x66666666u, 0x77777777u,
    0x88888888u, 0x99999999u, 0xaaaaaaaau, 0xbbbbbbbbu, 0xccccccccu, 0xddddddddu, 0xeeeeeeeeu, 0xffffffffu,
    0xff35c935u, 0xff2fcf43u, 0xff2bd352u, 0xff28d660u, 0xff26d86cu, 0xff25d975u, 0xff25d97bu, 0xff25d97fu,
    0xff25d97fu, 0xff25d983u, 0xff25d989u, 0xff26d892u, 0xff28d69eu, 0xff2bd3acu, 0xff2fcfbbu, 0xff35c9c9u,
    0xff44cf2fu, 0xff3ed73du, 0xff3add4cu, 0xff36e25bu, 0xff35e469u, 0xff34e574u, 0xff34e67bu, 0xff34e67fu,
    0xff34e67fu, 0xff34e683u, 0xff34e58au, 0xff35e495u, 0xff36e2a3u, 0xff3addb2u, 0xff3ed7c1u, 0xff44cfcfu,
    0xff54d42au, 0xff4fdd38u, 0xff4be548u, 0xff48eb58u, 0xff46ee67u, 0xff45f072u, 0xff45f17au, 0xff45f17eu,
    0xff45f180u, 0xff45f184u, 0xff45f08cu, 0xff46ee97u, 0xff48eba6u, 0xff4be5b6u, 0xff4fddc6u, 0xff54d4d4u,
    0xff62d727u, 0xff5fe235u, 0xff5ceb45u, 0xff5af256u, 0xff58f665u, 0xff58f872u, 0xff57f87au, 0xff57f87eu,
    0xff57f880u, 0xff57f884u, 0xff58f88cu, 0xff58f699u, 0xff5af2a8u, 0xff5cebb9u, 0xff5fe2c9u, 0xff62d7d7u,
    0xff6fd826u, 0xff6ce433u, 0xff6bee43u, 0xff69f554u, 0xff68fa64u, 0xff68fc71u, 0xff68fc7au, 0xff68fc7eu,
    0xff68fc80u, 0xff68fc84u, 0xff68fc8du, 0xff68fa9au, 0xff69f5aau, 0xff6beebbu, 0xff6ce4cbu, 0xff6fd8d8u,
    0xff78d925u, 0xff77e533u, 0xff76ef43u, 0xff75f754u, 0xff75fb64u, 0xff75fd71u, 0xff75fe7au, 0xff75fe7eu,
    0xff75fe80u, 0xff75fe84u, 0xff75fd8du, 0xff75fb9au, 0xff75f7aau, 0xff76efbbu, 0xff77e5cbu, 0xff78d9d9u,
    0xff7dd925u, 0xff7de532u, 0xff7def43u, 0xff7df754u, 0xff7cfc64u, 0xff7cfe71u, 0xff7cfe7au, 0xff7cfe7eu,
    0xff7cfe80u, 0xff7cfe84u, 0xff7cfe8du, 0xff7cfc9au, 0xff7df7aau, 0xff7defbbu, 0xff7de5ccu, 0xff7dd9d9u,
    0xff7fd925u, 0xff7fe532u, 0xff7fef43u, 0xff7ff754u, 0xff7ffc64u, 0xff7ffe71u, 0xff7ffe7au, 0xff7ffe7eu,
    0xff7ffe80u, 0xff7ffe84u, 0xff7ffe8du, 0xff7ffc9au, 0xff7ff7aau, 0xff7fefbbu, 0xff7fe5ccu, 0xff7fd9d9u,
    0xff81d925u, 0xff81e532u, 0xff81ef43u, 0xff81f754u, 0xff82fc64u, 0xff82fe71u, 0xff82fe7au, 0xff82fe7eu,
    0xff82fe80u, 0xff82fe84u, 0xff82fe8du, 0xff82fc9au, 0xff81f7aau, 0xff81efbbu, 0xff81e5ccu, 0xff81d9d9u,
    0xff86d925u, 0xff87e533u, 0xff88ef43u, 0xff89f754u, 0xff89fb64u, 0xff89fd71u, 0xff89fe7au, 0xff89fe7eu,
    0xff89fe80u, 0xff89fe84u, 0xff89fd8du, 0xff89fb9au, 0xff89f7aau, 0xff88efbbu, 0xff87e5cbu, 0xff86d9d9u,
    0xff8fd826u, 0xff92e433u, 0xff93ee43u, 0xff95f554u, 0xff96fa64u, 0xff96fc71u, 0xff96fc7au, 0xff96fc7eu,
    0xff96fc80u, 0xff96fc84u, 0xff96fc8du, 0xff96fa9au, 0xff95f5aau, 0xff93eebbu, 0xff92e4cbu, 0xff8fd8d8u,
    0xff9cd727u, 0xff9fe235u, 0xffa2eb45u, 0xffa4f256u, 0xffa6f665u, 0xffa6f872u, 0xffa7f87au, 0xffa7f87eu,
    0xffa7f880u, 0xffa7f884u, 0xffa6f88cu, 0xffa6f699u, 0xffa4f2a8u, 0xffa2ebb9u, 0xff9fe2c9u, 0xff9cd7d7u,
    0xffaad42au, 0xffafdd38u, 0xffb3e548u, 0xffb6eb58u, 0xffb8ee67u, 0xffb9f072u, 0xffb9f17au, 0xffb9f17eu,
    0xffb9f180u, 0xffb9f184u, 0xffb9f08cu, 0xffb8ee97u, 0xffb6eba6u, 0xffb3e5b6u, 0xffafddc6u, 0xffaad4d4u,
    0xffbacf2fu, 0xffc0d73du, 0xffc4dd4cu, 0xffc8e25bu, 0xffc9e469u, 0xffcae574u, 0xffcae67bu, 0xffcae67fu,
    0xffcae67fu, 0xffcae683u, 0xffcae58au, 0xffc9e495u, 0xffc8e2a3u, 0xffc4ddb2u, 0xffc0d7c1u, 0xffbacfcfu,
    0xffc9c935u, 0xffcfcf43u, 0xffd3d352u, 0xffd6d660u, 0xffd8d86cu, 0xffd9d975u, 0xffd9d97bu, 0xffd9d97fu,
    0xffd9d97fu, 0xffd9d983u, 0xffd9d989u, 0xffd8d892u, 0xffd6d69eu, 0xffd3d3acu, 0xffcfcfbbu, 0xffc9c9c9u,
};

inline __m128i Load(const Byte* p) {
    return _mm_loadu_si128(reinterpret_cast<const __m128i*>(p));
}
inline void Store(Byte* p, __m128i v) {
    _mm_storeu_si128(reinterpret_cast<__m128i*>(p),v);
}

// Add 16 consecutive byte differences modulo 256. Replicate the last byte
// for the next group. Prediction continues across mip boundaries.
inline __m128i Delta(const Byte* p, __m128i& carry) {
    auto v = Load(p);
    v = _mm_add_epi8(v, _mm_slli_si128(v,1));
    v = _mm_add_epi8(v, _mm_slli_si128(v,2));
    v = _mm_add_epi8(v, _mm_slli_si128(v,4));
    v = _mm_add_epi8(v, _mm_slli_si128(v,8));
    v = _mm_add_epi8(v, carry);
    carry = _mm_shuffle_epi32(_mm_shufflehi_epi16(_mm_unpackhi_epi8(v,v),0xff),0xff);
    return v;
}

struct Lanes { __m128i v[4]; };
inline Lanes Interleave(__m128i x, __m128i y, __m128i z, __m128i w) {
    const auto a = _mm_unpacklo_epi8(x,y), b = _mm_unpacklo_epi8(z,w);
    const auto c = _mm_unpackhi_epi8(x,y), d = _mm_unpackhi_epi8(z,w);
    return {{_mm_unpacklo_epi16(a,b), _mm_unpackhi_epi16(a,b),
             _mm_unpacklo_epi16(c,d), _mm_unpackhi_epi16(c,d)}};
}

inline Lanes Planes(const Byte* p, size_t n) {
    return Interleave(Load(p),Load(p+n),Load(p+2*n),Load(p+3*n));
}

// Merge four width-4 streams into sixteen width-16 BC blocks. BC1 only
// stores the two color streams. BC2/3 also carry the unmodified alpha bytes.
template<bool Alpha>
inline void Blocks(Byte* p, const Lanes& a, const Lanes& b, const Lanes& c, const Lanes& d) {
    for (size_t j=0; j<4; ++j) {
        const auto lo = _mm_unpacklo_epi32(c.v[j],d.v[j]);
        const auto hi = _mm_unpackhi_epi32(c.v[j],d.v[j]);
        if constexpr (Alpha) {
            const auto x = _mm_unpacklo_epi32(a.v[j],b.v[j]);
            const auto y = _mm_unpackhi_epi32(a.v[j],b.v[j]);
            Store(p+64*j,_mm_unpacklo_epi64(x,lo));
            Store(p+64*j+16,_mm_unpackhi_epi64(x,lo));
            Store(p+64*j+32,_mm_unpacklo_epi64(y,hi));
            Store(p+64*j+48,_mm_unpackhi_epi64(y,hi));
        } else {
            Store(p+32*j,lo);
            Store(p+32*j+16,hi);
        }
    }
}

template<size_t B>
inline void Unplane(const Byte* src, size_t n, Byte* dst) {
    size_t i = 0;
    for (; i+16<=n; i+=16) {
        const auto a = Planes(src+i,n);
        if constexpr (B==4) {
            for (size_t j=0; j<4; ++j) Store(dst+4*i+16*j,a.v[j]);
        } else if constexpr (B==8) {
            Blocks<false>(dst+8*i,{},{},a,Planes(src+i+4*n,n));
        } else {
            Blocks<true>(dst+16*i,a,Planes(src+i+4*n,n),Planes(src+i+8*n,n),Planes(src+i+12*n,n));
        }
    }
    for (; i<n; ++i)
        for (size_t j=0; j<B; ++j) dst[B*i+j] = src[i+n*j];
}

template<bool Scalar>
inline void Colors(const Byte* src, size_t n, Byte* dst) {
    __m128i carry[4]{};
    size_t i = 0;
    for (; i+16<=n; i+=16) {
        const auto b = Delta(src+i,carry[0]);
        const auto g = Scalar ? b : Delta(src+i+n,carry[1]);
        const auto r = Scalar ? b : Delta(src+i+2*n,carry[2]);
        const auto a = Scalar ? b : Delta(src+i+3*n,carry[3]);
        const auto pixels = Interleave(b,g,r,a);
        for (size_t j=0; j<4; ++j) Store(dst+4*i+16*j,pixels.v[j]);
    }
    for (; i<n; ++i)
        for (size_t j=0; j<4; ++j)
            dst[4*i+j] = Byte((i ? dst[4*i+j-4] : 0) + src[i+(Scalar ? 0 : j*n)]);
}

inline __m128i Word565(__m128i g, __m128i r, __m128i b) {
    return _mm_or_si128(_mm_or_si128(_mm_slli_epi16(r,11),_mm_slli_epi16(g,5)),b);
}

template<bool Alpha>
inline bool PredictBC(const Byte* src, size_t n, Byte* dst) {
    constexpr size_t B = Alpha ? 16 : 8;
    const Byte* selectors = src+6*n;
    const Byte* alpha = selectors+4*n;
    __m128i carry[6]{}, invalid{};
    size_t i = 0;
    for (; i+16<=n; i+=16) {
        __m128i words[2][2];
        for (size_t k=0; k<2; ++k) {
            const auto g = Delta(src+i+k*n,carry[k]);
            const auto half = _mm_and_si128(_mm_srli_epi16(g,1),_mm_set1_epi8(31));
            const auto r = _mm_add_epi8(half,Delta(src+i+(k+2)*n,carry[k+2]));
            const auto b = _mm_add_epi8(half,Delta(src+i+(k+4)*n,carry[k+4]));
            const auto bad = _mm_or_si128(_mm_subs_epu8(g,_mm_set1_epi8(63)),
                                          _mm_subs_epu8(_mm_or_si128(r,b),_mm_set1_epi8(31)));
            invalid = _mm_or_si128(invalid,bad);
            const auto zero = _mm_setzero_si128();
            words[k][0] = Word565(_mm_unpacklo_epi8(g,zero),_mm_unpacklo_epi8(r,zero),_mm_unpacklo_epi8(b,zero));
            words[k][1] = Word565(_mm_unpackhi_epi8(g,zero),_mm_unpackhi_epi8(r,zero),_mm_unpackhi_epi8(b,zero));
        }
        const Lanes rgb{{_mm_unpacklo_epi16(words[0][0],words[1][0]),_mm_unpackhi_epi16(words[0][0],words[1][0]),
                         _mm_unpacklo_epi16(words[0][1],words[1][1]),_mm_unpackhi_epi16(words[0][1],words[1][1])}};
        Lanes codes{};
        for (size_t j=0; j<4; ++j) codes.v[j] = Load(selectors+4*i+16*j);
        if constexpr (Alpha)
            Blocks<true>(dst+B*i,Planes(alpha+i,n),Planes(alpha+i+4*n,n),rgb,codes);
        else
            Blocks<false>(dst+B*i,{},{},rgb,codes);
    }
    if (_mm_movemask_epi8(_mm_cmpeq_epi8(invalid,_mm_setzero_si128())) != 0xffff) return false;
    Byte last[6];
    for (size_t j=0; j<6; ++j) last[j] = Byte(_mm_cvtsi128_si32(carry[j]));
    for (; i<n; ++i) {
        for (size_t j=0; j<6; ++j) last[j] += src[i+j*n];
        auto* block = dst+B*i;
        if constexpr (Alpha)
            for (size_t j=0; j<8; ++j) block[j] = alpha[i+j*n];
        for (size_t k=0; k<2; ++k) {
            const unsigned g = last[k];
            const Byte r = Byte(last[k+2]+(g>>1)), b = Byte(last[k+4]+(g>>1));
            if (g>63 || r>31 || b>31) return false;
            const uint16_t word = uint16_t((r<<11) | (g<<5) | b);
            std::memcpy(block+B-8+2*k,&word,2);
        }
        std::memcpy(block+B-4,selectors+4*i,4);
    }
    return true;
}

constexpr size_t MapPixels = (1024u*1024u-4u)*4u/3u;
constexpr size_t MaxDDS = (64u<<20)+4096;

inline bool DecodeInto(const Bytes& packed, const MapRow& row, size_t size, Bytes& dst) {
    if (size<128 || size>MaxDDS || packed.size()<=9 || packed.size()>=size ||
        std::memcmp(packed.data(),"TQCP0001",8) || row.PixelOffset!=128 ||
        !row.PixelBytes || row.PixelBytes>size-128 || size-row.PixelBytes>128+4096)
        return false;
    const size_t pixels = size_t(row.PixelBytes), meta = size-pixels;
    const unsigned mode = packed[8];
    size_t expected = size, top = 0, stride = 0;
    if (mode==1 || mode==2) {
        if (row.TargetFamily<1 || row.TargetFamily>4) return false;
        stride = row.TargetFamily==1 ? 8 : row.TargetFamily==4 ? 4 : 16;
        if (pixels%stride) return false;
        if (mode==2 && stride!=4) expected += 2*(pixels/stride);
    } else if (mode==3 || mode==4) {
        const auto w = row.Width;
        if (row.TargetFamily!=4 || row.Family!=4 || row.TargetWidth!=1024 || row.TargetHeight!=1024 ||
            row.TargetMips!=9 || pixels!=4*MapPixels || w<8 || w>512 || !std::has_single_bit(w) ||
            row.Height!=w || row.Mips!=uint32_t(std::bit_width(w))-2) return false;
        top = (1024u*1024u-w*w)*4u/3u;
        expected = meta + (mode==3 ? top : 4*top) + (MapPixels-top);
    } else if (mode!=0) return false;

    // Bounds come from the verified row, never an allocation hint in a frame.
    const Byte* src = packed.data()+9;
    const size_t length = packed.size()-9;
    ZSTD_FrameHeader frame{};
    if (ZSTD_getFrameHeader(&frame,src,length)!=0 || frame.frameType!=ZSTD_frame || frame.dictID ||
        frame.frameContentSize!=expected || frame.windowSize>(128u<<20) ||
        ZSTD_findFrameCompressedSize(src,length)!=length) return false;
    dst.resize(size);
    if (!mode)
        return ZSTD_decompress(dst.data(),size,src,length)==size && !std::memcmp(dst.data(),"DDS ",4);

    auto scratch = std::make_unique_for_overwrite<Byte[]>(expected);
    if (ZSTD_decompress(scratch.get(),expected,src,length)!=expected ||
        std::memcmp(scratch.get(),"DDS ",4)) return false;
    std::memcpy(dst.data(),scratch.get(),128);
    std::memcpy(dst.data()+128+pixels,scratch.get()+128,meta-128);
    const auto* from = scratch.get()+meta;
    auto* to = dst.data()+128;
    if (mode>=3) {
        if (mode==3) Colors<true>(from,top,to);
        else Colors<false>(from,top,to);
        const auto* base = from+(mode==3 ? top : 4*top);
        for (size_t i=0; i<MapPixels-top; ++i)
            std::memcpy(to+4*(top+i),Palette+base[i],4);
    } else if (mode==1) {
        if (stride==4) Unplane<4>(from,pixels/4,to);
        else if (stride==8) Unplane<8>(from,pixels/8,to);
        else Unplane<16>(from,pixels/16,to);
    } else if (stride==4) Colors<false>(from,pixels/4,to);
    else if (stride==8) return PredictBC<false>(from,pixels/8,to);
    else return PredictBC<true>(from,pixels/16,to);
    return true;
}
} // namespace detail

inline bool Decode(const std::vector<unsigned char>& packed, const MapRow& row, size_t decodedSize,
                   std::vector<unsigned char>& output) {
    std::vector<unsigned char> result;
    try {
        if (!detail::DecodeInto(packed,row,decodedSize,result)) return false;
    } catch (const std::bad_alloc&) { return false; }
    output.swap(result);
    return true;
}
} // namespace tq::compact
