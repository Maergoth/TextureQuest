#pragma once
// Per-map disk representation. The signed bytes and every native mip, header
// and trailer byte return to their exact original positions before SHA-256.
#include <libdeflate.h>
#include <emmintrin.h>
#include <cstdint>
#include <cstring>
#include <memory>
#include <vector>

namespace tq::compressed {

constexpr size_t Pixels = (1024u*1024u-4u)*4u/3u;
constexpr size_t MipBytes = Pixels*4;
static_assert(Pixels == 1398096 && Pixels%16 == 0);

inline bool Size(uint64_t n) {
    return n>=128+MipBytes && n<=128+MipBytes+4096;
}

// Reconstruct 16 successive byte differences modulo 256 (Windows x64 SSE2).
inline __m128i Sum(const unsigned char* src, __m128i& carry) {
    auto v = _mm_loadu_si128(reinterpret_cast<const __m128i*>(src));
    v = _mm_add_epi8(v,_mm_slli_si128(v,1));
    v = _mm_add_epi8(v,_mm_slli_si128(v,2));
    v = _mm_add_epi8(v,_mm_slli_si128(v,4));
    v = _mm_add_epi8(v,_mm_slli_si128(v,8));
    v = _mm_add_epi8(v,carry);
    const auto pairs = _mm_unpackhi_epi8(v,v);
    carry = _mm_shuffle_epi32(_mm_shufflehi_epi16(pairs,0xff),0xff);
    return v;
}

template<bool Scalar>
inline void Expand(const unsigned char* planes, unsigned char* output) {
    __m128i b{},g{},r{},a{};
    for (size_t i=0; i<Pixels; i+=16) {
        const auto x = Sum(planes+i,b);
        const auto y = Scalar ? x : Sum(planes+i+Pixels,g);
        const auto z = Scalar ? x : Sum(planes+i+Pixels*2,r);
        const auto w = Scalar ? x : Sum(planes+i+Pixels*3,a);
        const auto l0 = _mm_unpacklo_epi8(x,y), l1 = _mm_unpacklo_epi8(z,w);
        const auto h0 = _mm_unpackhi_epi8(x,y), h1 = _mm_unpackhi_epi8(z,w);
        auto* dst = reinterpret_cast<__m128i*>(output+4*i);
        _mm_storeu_si128(dst+0,_mm_unpacklo_epi16(l0,l1));
        _mm_storeu_si128(dst+1,_mm_unpackhi_epi16(l0,l1));
        _mm_storeu_si128(dst+2,_mm_unpacklo_epi16(h0,h1));
        _mm_storeu_si128(dst+3,_mm_unpackhi_epi16(h0,h1));
    }
}

template<int Bits>
inline __m128i Signed(__m128i lanes) {
    const auto sign = _mm_set1_epi8(1 << (Bits-1));
    const auto masked = _mm_and_si128(lanes,_mm_set1_epi8((1 << Bits)-1));
    return _mm_sub_epi8(_mm_xor_si128(masked,sign),sign);
}

inline __m128i Block(const unsigned char* src, unsigned code) {
    switch (code) {
    case 0: return _mm_setzero_si128();
    case 1: {
        int32_t word;
        std::memcpy(&word,src,4);
        const auto v = _mm_cvtsi32_si128(word);
        const auto pair = _mm_unpacklo_epi32(v,_mm_srli_epi32(v,2));
        return Signed<2>(_mm_unpacklo_epi64(pair,_mm_srli_epi32(pair,4)));
    }
    case 2: {
        const auto v = _mm_loadl_epi64(reinterpret_cast<const __m128i*>(src));
        return Signed<4>(_mm_unpacklo_epi64(v,_mm_srli_epi16(v,4)));
    }
    case 3: {
        uint32_t v[3];
        std::memcpy(v,src,12);
        const auto last = ((v[0]>>6)&0x03030303u) | ((v[1]>>4)&0x0c0c0c0cu) | ((v[2]>>2)&0x30303030u);
        return Signed<6>(_mm_set_epi32(int(last),int(v[2]),int(v[1]),int(v[0])));
    }
    default: return _mm_loadu_si128(reinterpret_cast<const __m128i*>(src));
    }
}

inline bool Blocks(const unsigned char* data, size_t size, unsigned char* planes) {
    constexpr size_t blocks = MipBytes/16;
    if (size<blocks) return false;
    size_t counts[5]{};
    for (size_t i=0; i<blocks; ++i) {
        if (data[i]>4) return false;
        ++counts[data[i]];
    }
    size_t pos[5]{}, end=blocks;
    for (size_t i=0; i<5; ++i) {
        pos[i]=end;
        end+=counts[i]*i*4;
    }
    if (end!=size) return false;
    for (size_t i=0; i<blocks; ++i) {
        const auto code=data[i];
        const auto v=Block(data+pos[code],code);
        pos[code]+=4u*code;
        _mm_storeu_si128(reinterpret_cast<__m128i*>(planes+16*i),v);
    }
    return true;
}

// File and output lengths are bounded using the authenticated DDS roster,
// never a size supplied by the compressed stream.
inline bool Decode(const std::vector<unsigned char>& stored, size_t size, bool scalar,
                   std::vector<unsigned char>& dst) {
    if (!Size(size) || stored.size()>=size) return false;
    const size_t start = 8 + size - MipBytes;
    if (stored.size()<=start || std::memcmp(stored.data(),scalar?"TQM1Z001":"TQM1B004",8) ||
        std::memcmp(stored.data()+8,"DDS ",4)) return false;
    const size_t count = scalar ? Pixels : MipBytes;
    auto planes = std::make_unique_for_overwrite<unsigned char[]>(count);
    if (scalar) {
        const std::unique_ptr<libdeflate_decompressor, decltype(&libdeflate_free_decompressor)>
            inflater(libdeflate_alloc_decompressor(),libdeflate_free_decompressor);
        size_t consumed = 0, written = 0;
        if (!inflater || libdeflate_zlib_decompress_ex(inflater.get(),stored.data()+start,stored.size()-start,
                planes.get(),count,&consumed,&written)!=LIBDEFLATE_SUCCESS ||
                consumed!=stored.size()-start || written!=count) return false;
    } else if (!Blocks(stored.data()+start,stored.size()-start,planes.get())) return false;
    dst.resize(size);
    std::memcpy(dst.data(),stored.data()+8,128);
    if (scalar) Expand<true>(planes.get(),dst.data()+128);
    else Expand<false>(planes.get(),dst.data()+128);
    std::memcpy(dst.data()+128+MipBytes,stored.data()+136,start-136);
    return true;
}
} // namespace tq::compressed
