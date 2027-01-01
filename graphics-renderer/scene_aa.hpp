#pragma once

#include <atomic>
#include <cstdint>

namespace tq_aa
{
enum class Mode : int { None, Spatial, Temporal };
constexpr Mode ValidMode(int value)
{
    return value == 2 ? Mode::Temporal : value == 1 ? Mode::Spatial : Mode::None;
}
inline std::atomic<Mode> Requested{Mode::None};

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
// registers, mip selector, clipping test and alpha. Temporal resolve is an optional, separate
// compilation of the same pass, using the opaque world depth collected before UI composition.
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

float3 SpatialEdge(int2 p, int2 limit, float3 center, float3 left, float3 right, float3 up, float3 down, float distant)
{
    const int2 X = int2(1, 0), Y = int2(0, 1);
    float c = Intensity(center), w = Intensity(left), e = Intensity(right);
    float n = Intensity(up), s = Intensity(down);
    float high = max(c, max(max(n,s), max(w,e)));
    float low = min(c, min(min(n,s), min(w,e)));
    float contrast = high - low;
    // A step in the Harbor after dark often spans only 5-9 display levels.
    float threshold = lerp(max(0.035, 0.14 * high), max(3.25 / 255, 0.075 * high), distant);
    if (contrast < threshold)
        return center;

    float nw = Intensity(ReadScene(p-X-Y,limit)), ne = Intensity(ReadScene(p+X-Y,limit));
    float sw = Intensity(ReadScene(p-X+Y,limit)), se = Intensity(ReadScene(p+X+Y,limit));
    float h = 2*abs(n+s-2*c) + abs(nw+sw-2*w) + abs(ne+se-2*e);
    float v = 2*abs(w+e-2*c) + abs(nw+ne-2*n) + abs(sw+se-2*s);
    bool horizontal = h >= v;
    float minus = horizontal ? n : w, plus = horizontal ? s : e;
    bool negative = abs(c-minus) >= abs(c-plus);
    float other = negative ? minus : plus;
    float gradient = abs(other-c);
    if (gradient < 0.35 * contrast)
        return center;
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
    float weight = min(0.4, max(corner, small)) * smoothstep(threshold, 1.8*threshold, contrast);
    float3 adjacent = horizontal ? (negative ? up : down) : (negative ? left : right);
    return lerp(center, adjacent, weight);
}

#ifdef TQ_TEMPORAL
Texture2D<float> CurrentDepth : register(t8);
Texture2D<float> PriorDepth : register(t9);
Texture2D<float4> PriorScene : register(t10);
cbuffer HistoryConstants : register(b4)
{
    row_major float4x4 InverseCurrent;
    row_major float4x4 Previous;
    float4 CameraMoved;
};

// Return the clipped previous sample and its confidence. Invalid pixels use
// the spatial path instead. A successful resolve always starts from raw colour.
float4 ResolveHistory(int2 p, float2 size, float depth, float3 lo, float3 hi)
{
    if (depth >= 1 || depth <= 0 || CameraMoved.w == 0)
        return 0;
    float2 pixel = p + 0.5;
    float4 clip = float4(pixel / size * float2(2,-2) + float2(-1,1), depth, 1);
    float4 local = mul(InverseCurrent, clip);
    // Keep the player and nearby objects spatial-only. The game supplies no object velocities.
    [branch] if (local.w <= 0 || local.w >= 1.0 / 10)
        return 0;
    float3 world = local.xyz / local.w;
    float4 prior = mul(Previous, float4(world + CameraMoved.xyz, 1));
    if (prior.w <= 0 || prior.z <= 0 || prior.z >= prior.w)
        return 0;
    float2 pixelBefore = (prior.xy / prior.w * float2(0.5,-0.5) + 0.5) * size;
    float motion = length(pixelBefore - pixel);
    [branch] if (any(pixelBefore < 0.5) || any(pixelBefore >= size - 0.5) || motion >= 96)
        return 0;

    // Bilinear history with independent visibility for each tap. A foreground rail must
    // never acquire the wall colour behind it just because the sample straddles a silhouette.
    float2 grid = pixelBefore - 0.5;
    int2 base = int2(floor(grid));
    float2 f = frac(grid);
    float3 history = 0;
    float confidence = 0;
    float expected = prior.z / prior.w;
    float scale = prior.w / max(abs(Previous[2][3]), 0.0001);
    [unroll] for (int j = 0; j < 4; ++j)
    {
        int2 offset = int2(j & 1, j >> 1);
        int3 q = int3(base + offset, 0);
        float z = PriorDepth.Load(q);
        float delta = abs(z - expected) * scale;
        float2 w = lerp(1-f, f, float2(offset));
        float tap = (z > 0 && z < 1) ? w.x*w.y * (1-smoothstep(0.003,0.015,delta)) : 0;
        history += PriorScene.Load(q).rgb * tap;
        confidence += tap;
    }
    if (confidence < 0.06)
        return 0;
    history /= confidence;
    // Bound the colour to the current neighbourhood, and reject lighting cuts or
    // moving objects with no motion vectors even when they have similar depth.
    float3 clipped = clamp(history, lo, hi);
    float3 excess = abs(history - clipped);
    float mismatch = max(excess.x, max(excess.y, excess.z));
    float weight = 0.72 * smoothstep(10,24,1/local.w) * smoothstep(0.06,0.7,confidence)
        * (1-smoothstep(40,96,motion)) * (1-smoothstep(0.018,0.075,mismatch));
    return float4(clipped, weight);
}
#endif

float4 ps_main(Interpolants input) : SV_Target
{
    if (Frame[7].x > 0.5 && dot(input.clipPosition, Frame[8]) < 0)
        discard;
    float4 original = Scene.SampleLevel(SceneSampler, input.uv.xy, CopyMip.x);
    uint width, height;
    Scene.GetDimensions(width, height);
    float2 size = float2(width, height);
    int2 limit = int2(width, height) - 1;
    int2 p = int2(input.position.xy);
    if (CopyMip.x != 0 || any(abs(input.uv.xy * size - input.position.xy) > 0.1))
        return original;
    const int2 X = int2(1, 0), Y = int2(0, 1);
    float3 left = ReadScene(p-X, limit), right = ReadScene(p+X, limit);
    float3 up = ReadScene(p-Y, limit), down = ReadScene(p+Y, limit);
    float distant = 1;
#ifdef TQ_TEMPORAL
    // Keep the original contrast threshold up close. A D24 value has to be
    // unprojected first because a unit of device depth is not a unit of distance.
    float z = CurrentDepth.Load(int3(p, 0));
    float3 lo = min(original.rgb, min(min(left, right), min(up, down)));
    float3 hi = max(original.rgb, max(max(left, right), max(up, down)));
    float4 history = ResolveHistory(p, size, z, lo, hi);
    [branch] if (history.a > 0.05)
        return float4(lerp(original.rgb, history.rgb, history.a), original.a);
    float4 clip = float4(input.position.xy / size * float2(2,-2) + float2(-1,1), z, 1);
    float inverseDistance = dot(InverseCurrent[3], clip);
    distant = smoothstep(12, 25, rcp(max(inverseDistance, 0.00001)));
#endif
    float3 color = SpatialEdge(p, limit, original.rgb, left, right, up, down, distant);
    return float4(color, original.a);
}
)";
} // namespace tq_aa
