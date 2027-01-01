#pragma once

#include <cstdint>

namespace tq_aa
{
// EQ2 copies the finished scene into two different full-size targets just before UI compositing.
// Individual copies also occur earlier (including between lighting passes). Only the pair qualifies.
constexpr std::uint64_t CopyVertex = 0x70ca5dc521e76921ull;
constexpr std::uint64_t CopyPixel = 0x771d86624ba2cf56ull;

struct Copy
{
    std::uintptr_t source = 0, target = 0, depth = 0;
    unsigned width = 0, height = 0;
};

struct Sequence
{
    Copy first{};
    bool applied = false;

    bool Observe(Copy next)
    {
        const Copy prior = first;
        first = {};
        if (applied || !next.source || !next.target || !next.depth || !next.width || !next.height
            || next.source == next.target)
            return false;
        if (next.source == prior.source && next.target != prior.target && next.depth != prior.depth
            && next.width == prior.width && next.height == prior.height)
            return true;
        first = next;
        return false;
    }
};

// Spatial edge reconstruction during the existing color copy. Match the game's interpolant
// registers, mip selector, clipping test and alpha. Avoid any dependency on motion/history or UI depth.
constexpr const char *Shader = R"(
cbuffer CopyConstants : register(b0) { uint4 CopyMip; };
cbuffer FrameConstants : register(b1) { float4 Frame[9]; };
Texture2D<float4> Scene : register(t0);
SamplerState SceneSampler : register(s0);

struct Interpolants
{
    float4 position : SV_POSITION;
    float4 color0 : COLOR0;
    float4 color1 : COLOR1;
    float4 uv : TEXCOORD0;
    float4 t1 : TEXCOORD1;
    float4 t2 : TEXCOORD2;
    float4 t3 : TEXCOORD3;
    float4 t4 : TEXCOORD4;
    float4 t5 : TEXCOORD5;
    float4 t6 : TEXCOORD6;
    float4 t7 : TEXCOORD7;
    float4 clipPosition : TEXCOORD8;
    float4 fog : FOG;
    float4 pointSize : PSIZE;
};

float Intensity(float3 rgb)
{
    return dot(rgb, float3(0.25, 0.625, 0.125));
}

float3 ReadScene(int2 p, int2 limit)
{
    return Scene.Load(int3(clamp(p, int2(0, 0), limit), 0)).rgb;
}

// Trace the two sides of an edge until the local step ends. The sign distinguishes an
// outside corner (needs coverage) from an inside one (its neighbour owns the coverage).
float EndDelta(int2 p, int2 across, int2 limit, float middle)
{
    return 0.5 * Intensity(ReadScene(p, limit) + ReadScene(p + across, limit)) - middle;
}

float4 ps_main(Interpolants input) : SV_Target
{
    if (Frame[7].x > 0.5 && dot(input.clipPosition, Frame[8]) < 0)
        discard;
    float4 original = Scene.SampleLevel(SceneSampler, input.uv.xy, CopyMip.x);
    uint width, height;
    Scene.GetDimensions(width, height);
    int2 limit = int2(width, height) - 1;
    int2 p = int2(input.position.xy);
    // Reject transformed/cropped blits. Only a 1:1 full-screen copy can use this pixel grid.
    if (CopyMip.x != 0 || any(abs(input.uv.xy * float2(width, height) - input.position.xy) > 0.1))
        return original;

    const int2 X = int2(1, 0), Y = int2(0, 1);
    float3 left = ReadScene(p-X, limit), right = ReadScene(p+X, limit);
    float3 up = ReadScene(p-Y, limit), down = ReadScene(p+Y, limit);
    float c = Intensity(original.rgb), w = Intensity(left), e = Intensity(right);
    float n = Intensity(up), s = Intensity(down);
    float high = max(c, max(max(n,s), max(w,e)));
    float low = min(c, min(min(n,s), min(w,e)));
    float contrast = high - low;
    float threshold = max(0.035, 0.14 * high);
    [branch] if (contrast < threshold)
        return original;

    float nw = Intensity(ReadScene(p-X-Y,limit)), ne = Intensity(ReadScene(p+X-Y,limit));
    float sw = Intensity(ReadScene(p-X+Y,limit)), se = Intensity(ReadScene(p+X+Y,limit));
    float h = 2*abs(n+s-2*c) + abs(nw+sw-2*w) + abs(ne+se-2*e);
    float v = 2*abs(w+e-2*c) + abs(nw+ne-2*n) + abs(sw+se-2*s);
    bool horizontal = h >= v;
    float minus = horizontal ? n : w, plus = horizontal ? s : e;
    bool negative = abs(c-minus) >= abs(c-plus);
    float other = negative ? minus : plus;
    float gradient = abs(other-c);
    if (gradient < 0.4 * contrast)
        return original;
    int2 along = horizontal ? X : Y;
    int2 across = (horizontal ? Y : X) * (negative ? -1 : 1);
    float middle = 0.5*(c+other);
    float a = 0.5 * ((horizontal ? w : n) + (horizontal ? (negative ? nw : sw) : (negative ? nw : ne))) - middle;
    float b = 0.5 * ((horizontal ? e : s) + (horizontal ? (negative ? ne : se) : (negative ? sw : se))) - middle;
    float stop = 0.25 * gradient;
    float da = 1, db = 1;
    [unroll] for (int j=0; j<3; ++j)
    {
        int stepLength = 2 << j;
        [branch] if (abs(a) < stop)
        {
            a = EndDelta(p - along * stepLength, across, limit, middle);
            da = stepLength;
        }
        [branch] if (abs(b) < stop)
        {
            b = EndDelta(p + along * stepLength, across, limit, middle);
            db = stepLength;
        }
    }
    if (abs(a) < stop) da = 12;
    if (abs(b) < stop) db = 12;
    float corner = (da < db ? a : b) * (c-middle) < 0 ? 0.5 - min(da,db)/(da+db) : 0;

    // Short diagonal steps and narrow alternating rails have no reliable long edge.
    // Limit their coverage so one-pixel features survive, even on a very bright backdrop.
    float curvature = abs((n+s+w+e)*0.25 - c) / contrast;
    float small = 0.25 * smoothstep(0.22, 0.65, curvature);
    float weight = min(0.4, max(corner, small)) * smoothstep(threshold, 2*threshold, contrast);
    float3 adjacent = horizontal ? (negative ? up : down) : (negative ? left : right);
    return float4(lerp(original.rgb, adjacent, weight), original.a);
}
)";
} // namespace tq_aa
