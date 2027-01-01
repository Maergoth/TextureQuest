// Direct3D 11 checks. Pass the local EQ2Graphics-captures directory and optionally --hardware.
#include "addon.cpp"
#include <windows.h>
#include <d3d11.h>
#include <d3dcompiler.h>
#include <d3d11shader.h>
#include <DirectXPackedVector.h>
#include <dxgi1_2.h>
#include <wrl/client.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>
using Microsoft::WRL::ComPtr;
namespace sun_test
{
namespace fs = std::filesystem;

static constexpr char vertexSource[] = R"(
struct Out
{
    float4 p : SV_POSITION;
    float4 c0 : COLOR0;
    float4 c1 : COLOR1;
    float4 t0 : TEXCOORD0;
    float4 t1 : TEXCOORD1;
    float4 t2 : TEXCOORD2;
    float4 t3 : TEXCOORD3;
    float4 t4 : TEXCOORD4;
    float4 t5 : TEXCOORD5;
    float4 t6 : TEXCOORD6;
    float4 t7 : TEXCOORD7;
    float4 t8 : TEXCOORD8;
    float4 fog : FOG0;
    float4 size : PSIZE0;
};
Out main(uint id : SV_VertexID)
{
    Out o = (Out)0;
    float2 uv = float2((id << 1) & 2, id & 2);
    o.p = float4(uv.x * 2 - 1, 1 - uv.y * 2, 0, 1);
    o.t0 = float4(uv, 0, 0);
    o.t1 = float4((uv.x * 2 - 1) * 2, (1 - uv.y * 2) * 2, 0, 0);
    o.t2 = float4(0, .1, .4, .08);
    return o;
}
)";
using Pixel = std::array<float, 4>;
constexpr UINT N = 96, M = 128;
static void Hr(HRESULT h, const char *w)
{
    if (FAILED(h))
    {
        char b[256];
        sprintf_s(b, "%s %08x", w, unsigned(h));
        throw std::runtime_error(b);
    }
}
static std::string Read(const fs::path &p)
{
    std::ifstream f(p, std::ios::binary);
    if (!f)
        throw std::runtime_error("read input");
    return {std::istreambuf_iterator<char>(f), {}};
}
static ComPtr<ID3DBlob> Compile(const std::string &s, const char *entry, const char *target)
{
    ComPtr<ID3DBlob> b, e;
    auto h = D3DCompile(s.data(), s.size(), "sun-candidate", nullptr, nullptr, entry, target,
                        D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &b, &e);
    if (e)
        std::fprintf(stderr, "%s %s\n", entry, static_cast<const char *>(e->GetBufferPointer()));
    Hr(h, entry);
    return b;
}
struct Test
{
    ComPtr<ID3D11Device> d;
    ComPtr<ID3D11DeviceContext> c;
    ComPtr<ID3D11VertexShader> vs;
    ComPtr<ID3D11Texture2D> target, read;
    ComPtr<ID3D11RenderTargetView> rtv;
    ComPtr<ID3D11RasterizerState> rs;
    ComPtr<ID3D11SamplerState> sampler;
    explicit Test(const std::string &vertex, bool hardware = false)
    {
        D3D_FEATURE_LEVEL fl;
        const auto driver = hardware ? D3D_DRIVER_TYPE_HARDWARE : D3D_DRIVER_TYPE_WARP;
        Hr(D3D11CreateDevice(nullptr, driver, nullptr, 0, nullptr, 0, D3D11_SDK_VERSION, &d, &fl, &c), "D3D11 device");
        ComPtr<IDXGIDevice> dx;
        ComPtr<IDXGIAdapter> a;
        Hr(d.As(&dx), "DXGI");
        Hr(dx->GetAdapter(&a), "adapter");
        DXGI_ADAPTER_DESC ad;
        Hr(a->GetDesc(&ad), "adapter desc");
        if ((ad.VendorId == 0x1414) == hardware)
            throw std::runtime_error("unexpected adapter");
        std::printf("Adapter %ls\n", ad.Description);
        auto b = Compile(vertex, "main", "vs_5_0");
        Hr(d->CreateVertexShader(b->GetBufferPointer(), b->GetBufferSize(), nullptr, &vs), "vertex");
        D3D11_TEXTURE2D_DESC td{
            N, N, 1, 1, DXGI_FORMAT_R32G32B32A32_FLOAT, {1, 0}, D3D11_USAGE_DEFAULT, D3D11_BIND_RENDER_TARGET};
        Hr(d->CreateTexture2D(&td, nullptr, &target), "target");
        Hr(d->CreateRenderTargetView(target.Get(), nullptr, &rtv), "RTV");
        td.Usage = D3D11_USAGE_STAGING;
        td.BindFlags = 0;
        td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
        Hr(d->CreateTexture2D(&td, nullptr, &read), "readback");
        D3D11_RASTERIZER_DESC rd{};
        rd.FillMode = D3D11_FILL_SOLID;
        rd.CullMode = D3D11_CULL_NONE;
        rd.DepthClipEnable = TRUE;
        Hr(d->CreateRasterizerState(&rd, &rs), "raster");
        D3D11_SAMPLER_DESC sd{};
        sd.Filter = D3D11_FILTER_MIN_MAG_MIP_POINT;
        sd.AddressU = sd.AddressV = sd.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP;
        sd.MaxLOD = D3D11_FLOAT32_MAX;
        Hr(d->CreateSamplerState(&sd, &sampler), "point sampler");
    }
    ComPtr<ID3D11PixelShader> PS(const void *p, size_t size)
    {
        ComPtr<ID3D11PixelShader> s;
        Hr(d->CreatePixelShader(p, size, nullptr, &s), "pixel");
        return s;
    }
    template <class T> ComPtr<ID3D11Buffer> Buffer(const T &t)
    {
        D3D11_BUFFER_DESC bd{sizeof(t), D3D11_USAGE_IMMUTABLE, D3D11_BIND_CONSTANT_BUFFER};
        D3D11_SUBRESOURCE_DATA init{&t, 0, 0};
        ComPtr<ID3D11Buffer> b;
        Hr(d->CreateBuffer(&bd, &init, &b), "constant");
        return b;
    }
    ComPtr<ID3D11ShaderResourceView> Texture(UINT size, const std::vector<Pixel> &v)
    {
        if (v.size() != size_t(size) * size)
            throw std::runtime_error("texture extent mismatch");
        D3D11_TEXTURE2D_DESC td{size,
                                size,
                                1,
                                1,
                                DXGI_FORMAT_R32G32B32A32_FLOAT,
                                {1, 0},
                                D3D11_USAGE_IMMUTABLE,
                                D3D11_BIND_SHADER_RESOURCE};
        D3D11_SUBRESOURCE_DATA init{v.data(), size * sizeof(Pixel), 0};
        ComPtr<ID3D11Texture2D> t;
        ComPtr<ID3D11ShaderResourceView> s;
        Hr(d->CreateTexture2D(&td, &init, &t), "texture");
        Hr(d->CreateShaderResourceView(t.Get(), nullptr, &s), "srv");
        return s;
    }
    std::vector<Pixel> Run(ID3D11PixelShader *ps, int scenario, float softness, float centered, float clip = 0)
    {
        std::array<Pixel, 1024> rows{};
        for (int tier = 0; tier < 3; ++tier)
        {
            const float scale = tier == 0 ? .095f : tier == 1 ? .055f : .028f;
            rows[tier * 4] = {scale, 0, 0, .13f * float(scenario % 3 - 1)};
            rows[tier * 4 + 1] = {0, scale, 0, .17f * float(scenario % 4 - 2)};
            rows[tier * 4 + 2] = {0, 0, 1, 0};
            rows[tier * 4 + 3] = {0, 0, 0, 1};
        }
        for (int i = 0; i < 4; ++i)
            rows[12 + i][i] = 1;
        rows[16][0] = .001f;
        rows[18][0] = scenario % 4 == 3 ? 15.f : 100.f;
        rows[19][0] = .07f;
        rows[23][0] = .003f;
        rows[25][0] = .002f;
        rows[26][0] = M;
        rows[27][0] = 100;
        rows[30] = {.2f, -.5f, .7f, 0};
        rows[31] = {.5f, .5f, 0, 0};
        rows[32] = {10, 10, 0, 0};
        rows[33][0] = N;
        rows[34][0] = N;
        rows[35][0] = scenario % 3 == 0 ? .2f : scenario % 3 == 1 ? .8f : 1.f;
        if (scenario == 14 || scenario == 15)
        {
            rows[18][0] = 10;
            rows[27][0] = scenario == 14 ? 6.f : .5f;
        }
        Pixel soft{softness, centered, clip, 0};
        std::vector<Pixel> depth(N * N), image(N * N), facing(N * N), map(M * M);
        for (UINT y = 0; y < N; ++y)
            for (UINT x = 0; x < N; ++x)
            {
                depth[y * N + x] = {10.f + float(scenario % 2) * float(x) / N, 0, 0, 0};
                image[y * N + x] = {.1f + .5f * float(x) / N, .3f, .2f + .4f * float(y) / N, 1};
                facing[y * N + x] = {scenario % 5 == 4 ? float(x > N / 2) : .7f, 0, 0, 0};
            }
        for (UINT y = 0; y < M; ++y)
            for (UINT x = 0; x < M; ++x)
            {
                const bool block =
                    scenario % 2 == 0 ? int(x) > int(M / 2) + int(y) / 5 - 12 : ((x / 9 + y / 13) % 3 == 0);
                map[y * M + x] = {block ? (scenario >= 12 ? 0.f : 7.f) : 20.f, 0, 0, 0};
            }
        return Render(ps, rows, soft, depth, image, map, facing);
    }
    using Rows = std::array<Pixel, 1024>;
    std::vector<Pixel> Render(ID3D11PixelShader *ps, const Rows &rows, Pixel soft, const std::vector<Pixel> &depth,
                              const std::vector<Pixel> &image, const std::vector<Pixel> &map,
                              const std::vector<Pixel> &facing, const std::vector<Pixel> *halfTex = nullptr,
                              float size = float(N))
    {
        auto cb = Buffer(rows), sb = Buffer(soft);
        auto ds = Texture(N, depth), is = Texture(N, image), ms = Texture(UINT(rows[26][0]), map), fs0 = Texture(N, facing);
        c->ClearState();
        FLOAT clear[4]{};
        c->ClearRenderTargetView(rtv.Get(), clear);
        ID3D11RenderTargetView *r = rtv.Get();
        c->OMSetRenderTargets(1, &r, nullptr);
        c->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        c->VSSetShader(vs.Get(), nullptr, 0);
        c->PSSetShader(ps, nullptr, 0);
        c->RSSetState(rs.Get());
        D3D11_VIEWPORT vp{0, 0, size, size, 0, 1};
        c->RSSetViewports(1, &vp);
        ID3D11Buffer *b[] = {cb.Get(), sb.Get()};
        c->PSSetConstantBuffers(0, 2, b);
        ID3D11ShaderResourceView *s[] = {ds.Get(), is.Get(), ms.Get(), fs0.Get()};
        c->PSSetShaderResources(0, 4, s);
        auto halfView = halfTex ? Texture(N, *halfTex) : ComPtr<ID3D11ShaderResourceView>{};
        if (halfView)
        {
            ID3D11ShaderResourceView *extra = halfView.Get();
            c->PSSetShaderResources(4, 1, &extra);
        }
        ID3D11SamplerState *sam[] = {sampler.Get(), sampler.Get(), sampler.Get(), sampler.Get()};
        c->PSSetSamplers(0, 4, sam);
        c->Draw(3, 0);
        c->ClearState();
        c->CopyResource(read.Get(), target.Get());
        D3D11_MAPPED_SUBRESOURCE out{};
        Hr(c->Map(read.Get(), 0, D3D11_MAP_READ, 0, &out), "map result");
        std::vector<Pixel> pixels(N * N);
        for (UINT y = 0; y < N; ++y)
            std::memcpy(pixels.data() + y * N, static_cast<const char *>(out.pData) + y * out.RowPitch,
                        N * sizeof(Pixel));
        c->Unmap(read.Get(), 0);
        return pixels;
    }
};
void Check(Test &t, const fs::path &root)
{
    if (!lightbuffer::CreateObjects(t.d.Get()))
        throw std::runtime_error("lighting shader creation failed");
    const char *hashes[3][3] = {{"da2115c6adf602bc", "3c9b0cbf40efc97d", "62815a7d83cc5713"},
                                {"dd6c3f0e1c3d0db7", "7265c69891dd5aba", "ecadffe8ccc858ce"},
                                {"aeec90bf1dfc062c", "75e7333b56ff9f38", "cc51ac7099fa7fb1"}};
    const wchar_t *captures[] = {L"20261102-045115", L"20261110-145157", L"20270101-022059"};
    double global = 0;
    size_t channels = 0;
    size_t discarded = 0;
    for (uint64_t unknown : {0ull, 1ull, 0xffffffffffffffffull, 0x75e7333b56ff9f39ull})
    {
        auto pass = lightbuffer::IdentifySunPass(unknown, 1);
        if (pass.Replacement != -1 || pass.CenteredFilter || pass.DistanceClip)
            throw std::runtime_error("unknown admitted");
    }
    for (int tier = 0; tier < 3; ++tier)
    {
        const auto &replacement = lightbuffer::SoftSunShaders[tier];
        if (!replacement || !lightbuffer::HalfSunShaders[tier])
            throw std::runtime_error("sun shaders missing");
        for (int variant = 0; variant < 3; ++variant)
        {
            const auto raw =
                Read(root / captures[variant] / "shaders" / (std::string("ps_") + hashes[variant][tier] + ".cso"));
            ComPtr<ID3D11ShaderReflection> reflection;
            Hr(D3DReflect(raw.data(), raw.size(), IID_PPV_ARGS(&reflection)), "native reflection");
            const char *textureNames[] = {"g_texCamera", "g_texBackBuffer",
                                          tier == 0   ? "LocalTex"
                                          : tier == 1 ? "EnvTex"
                                                      : "WorldTex",
                                          "nDotLTex"};
            const char *samplerNames[] = {"g_samCamera", "g_samBackBuffer",
                                          tier == 0   ? "LocalMap"
                                          : tier == 1 ? "EnvMap"
                                                      : "WorldMap",
                                          "nDotLMap"};
            for (UINT slot = 0; slot < 4; ++slot)
            {
                D3D11_SHADER_INPUT_BIND_DESC bd{};
                Hr(reflection->GetResourceBindingDescByName(textureNames[slot], &bd), "native texture binding");
                if (bd.Type != D3D_SIT_TEXTURE || bd.BindPoint != slot || bd.BindCount != 1 ||
                    bd.Dimension != D3D_SRV_DIMENSION_TEXTURE2D)
                    throw std::runtime_error("texture interface mismatch");
                Hr(reflection->GetResourceBindingDescByName(samplerNames[slot], &bd), "native sampler binding");
                if (bd.Type != D3D_SIT_SAMPLER || bd.BindPoint != slot || bd.BindCount != 1)
                    throw std::runtime_error("sampler interface mismatch");
            }
            D3D11_SHADER_INPUT_BIND_DESC cbd{};
            Hr(reflection->GetResourceBindingDescByName("cb", &cbd), "native constants");
            if (cbd.Type != D3D_SIT_CBUFFER || cbd.BindPoint != 0 || cbd.BindCount != 1)
                throw std::runtime_error("constant binding mismatch");
            D3D11_SHADER_BUFFER_DESC cd{};
            Hr(reflection->GetConstantBufferByName("cb")->GetDesc(&cd), "native cb layout");
            if (cd.Size != 16384)
                throw std::runtime_error("constant span mismatch");
            shader_desc desc{raw.data(), raw.size()};
            pipeline_subobject obj{pipeline_subobject_type::pixel_shader, 1, &desc};
            const pipeline key{1};
            lightbuffer::OnInitPipeline(nullptr, {}, 1, &obj, key);
            const auto &found = capture::Classes.at(key.handle);
            if (!(found.Bits & capture::CLASS_SUN_PASS) || found.SunImageSlot != 1 || found.SunReplacement != tier ||
                found.SunCenteredFilter != (variant != 0) || found.SunDistanceClip != (variant == 2))
                throw std::runtime_error("actual recognition mismatch");
            auto native = t.PS(raw.data(), raw.size());
            for (int scenario = 0; scenario < (variant == 2 ? 16 : 12); ++scenario)
            {
                const auto a = t.Run(native.Get(), scenario, 0, float(variant > 0), float(variant == 2)),
                           b = t.Run(replacement.Get(), scenario, 0, float(variant > 0), float(variant == 2));
                if (variant == 2 && scenario >= 14)
                {
                    auto intermediate = t.Run(lightbuffer::HalfSunShaders[tier].Get(), scenario, .025575f, 1, 1);
                    for (size_t i = 0; i < a.size(); ++i)
                        if (a[i][3] == 0 && (intermediate[i][0] != 0 || intermediate[i][1] != -1))
                            throw std::runtime_error("stale reduced shadow beyond fade");
                }
                double maximum = 0, sum = 0, energy = 0;
                for (size_t i = 0; i < a.size(); ++i)
                {
                    if (a[i][3] != b[i][3])
                        throw std::runtime_error("coverage or discard mismatch");
                    if (a[i][3] == 0)
                        ++discarded;
                    for (int k = 0; k < 3; ++k)
                    {
                        if (!std::isfinite(a[i][k]) || !std::isfinite(b[i][k]))
                            throw std::runtime_error("nonfinite");
                        const double delta = std::abs(double(a[i][k]) - b[i][k]);
                        maximum = std::max(maximum, delta);
                        sum += delta;
                        energy += std::abs(a[i][k]);
                        ++channels;
                    }
                }
                global = std::max(global, maximum);
                if (scenario < 14 && energy <= 1)
                    throw std::runtime_error("empty native oracle case");
                if (maximum >= .00001)
                    std::printf("mismatch variant=%d tier=%d scenario=%d maximum=%g mean=%g\n", variant, tier, scenario,
                                maximum, sum / (a.size() * 3));
            }
        }
    }
    const auto &replacement = lightbuffer::SoftSunShaders[0];
    const auto nativeBytes = Read(root / "20261110-145157/shaders/ps_dd6c3f0e1c3d0db7.cso");
    auto native = t.PS(nativeBytes.data(), nativeBytes.size());
    const auto nativeImage = t.Run(native.Get(), 0, 0, 1), wrong = t.Run(replacement.Get(), 0, 0, 0),
               softLow = t.Run(replacement.Get(), 12, .00465f, 1), softHigh = t.Run(replacement.Get(), 12, .0465f, 1);
    double wrongError = 0, softnessChange = 0;
    for (size_t i = 0; i < softLow.size(); ++i)
        for (int k = 0; k < 3; ++k)
        {
            wrongError = std::max(wrongError, std::abs(double(nativeImage[i][k]) - wrong[i][k]));
            softnessChange = std::max(softnessChange, std::abs(double(softLow[i][k]) - softHigh[i][k]));
            if (!std::isfinite(softLow[i][k]) || !std::isfinite(softHigh[i][k]))
                throw std::runtime_error("nonfinite soft shadow");
        }
    std::printf("native comparison channels=%zu max_error=%.9g wrong_variant_error=%.9g softness_1_to_10_change=%.9g\n",
                channels, global, wrongError, softnessChange);
    Hr(t.d->GetDeviceRemovedReason(), "device status");
    std::printf("matched discarded pixels=%zu\n", discarded);
    if (!(global < .00001 && wrongError > .001 && softnessChange > .001 && discarded > 0))
        throw std::runtime_error("native comparison");
}
static std::vector<Pixel> RenderSoft(Test &t, int tier, const Test::Rows &rows, const Pixel &soft,
                                     const std::vector<Pixel> &z, const std::vector<Pixel> &white,
                                     const std::vector<Pixel> &map)
{
    const auto &full = lightbuffer::SoftSunShaders[tier];
    const float scale = soft[3];
    if (scale == 0)
        return t.Render(full.Get(), rows, soft, z, white, map, white);
    const auto &half = lightbuffer::HalfSunShaders[tier];
    auto lo = t.Render(half.Get(), rows, soft, z, white, map, white, nullptr, N / scale);
    // Model the R16G16_FLOAT intermediate before applying the depth-aware upsample.
    for (auto &pixel : lo)
        for (int i = 0; i < 2; ++i)
            pixel[i] = DirectX::PackedVector::XMConvertHalfToFloat(
                DirectX::PackedVector::XMConvertFloatToHalf(pixel[i]));
    return t.Render(full.Get(), rows, soft, z, white, map, white, &lo);
}

// A uniform receiver must stay evenly lit or shadowed as the camera follows the player.
// Fit the entire inner square and its transitions in one draw. Sum all three additive shadow
// contributions, including the nominally inactive cascade, to catch both leaks and double darkening.
// A fast camera turn can drop a single cascade's draw count below its recent
// average. An old view must never override any part of that outdoor frame.
static void TurnAndFade(Test &t)
{
    using namespace lightbuffer;
    if (FindSunScale(3840, 2054) != 1 || FindSunScale(3840, 2160) != 1 ||
        FindSunScale(7680, 4320) <= 1 || FindReducedScale(2054) <= 1)
        throw std::runtime_error("independent sun resolution");
    const auto saved = t.Texture(1, std::vector<Pixel>(1));
    ComPtr<ID3D11Resource> resource;
    saved->GetResource(&resource);
    SmoothIndoorTransition = true;
    SunFrame = 101;
    SunShadowTarget = 0;
    SunShadowShare = .75f;
    for (size_t i = 0; i < std::size(CascadeMaps); ++i)
    {
        auto &part = CascadeMaps[i];
        part = {};
        part.Resource = resource.Get();
        part.SeenFrame = 50;
        part.DrawLevel = 48;
        part.CopyView = saved;
        part.RowsKnown = true;
        part.RowsCamera = {10 + float(i), 0, 4};
        for (size_t row = 0; row < 12; ++row)
            part.Rows[row] = {1, 2, 3, row / 4 == i ? float(row) : 1000.f};
    }
    for (int mask = 1; mask < 8; ++mask)
    {
        for (int i = 0; i < 3; ++i)
            CascadeMaps[i].Draws = (mask & (1 << i)) ? 1 : 0;
        if (CanFadeSavedSun())
            throw std::runtime_error("mixed native and saved sun");
    }
    for (auto &part : CascadeMaps)
        part.Draws = 0;
    if (!CanFadeSavedSun())
        throw std::runtime_error("lost indoor fade");
    XMFLOAT4 rows[13]{};
    rows[12].x = 70;
    RestoreSunRows(rows, {15, 1, 3});
    for (int row = 0; row < 12; ++row)
        if (rows[row].w != float(row + 4 - row / 4) || rows[12].x != 70)
            throw std::runtime_error("staggered map projection mismatch");
    CascadeMaps[1].SeenFrame = SunFrame;
    if (CanFadeSavedSun())
        throw std::runtime_error("new map accepted");
    CascadeMaps[1].SeenFrame = 50;
    CascadeMaps[2].CopyView.Reset();
    if (CanFadeSavedSun())
        throw std::runtime_error("incomplete retained set");
    ResetSunHistory();
    std::puts("PASS fast turns, matched projections, indoor fade and direct 4K sun");
}

static void Cascades(Test &t)
{
    constexpr float spans[] = {15, 80, 275};
    constexpr float depth = 22;
    constexpr float spread = 5.5f * lightbuffer::SUN_SPREAD_PER_SOFTNESS;
    const std::vector<Pixel> z(N * N, Pixel{depth}), white(N * N, Pixel{1, 1, 1, 1});
    Test::Rows rows{};
    for (int tier = 0; tier < 3; ++tier)
    {
        rows[tier * 4][0] = rows[tier * 4 + 1][1] = 2 / spans[tier];
        rows[tier * 4 + 2] = {0, 0, .001f, .5f - depth * .001f};
    }
    rows[14][2] = rows[15][3] = 1;
    rows[16][0] = .000142857f;
    rows[18][0] = 100; // keep even the outer corners within the unfaded range
    rows[19][0] = .1f;
    rows[23][0] = .001f;
    rows[25][0] = .0002f;
    rows[26][0] = M;
    rows[27][0] = 80;
    rows[32] = {9.09091f, 9.09091f, 0, 0};
    rows[33][0] = rows[34][0] = N;
    rows[35][0] = .8f; // half-strength from fog
    constexpr float tolerance = .001f;
    float maxError = 0;
    int rays = 0;
    for (int inner : {0, 1})
    {
        // One inner-map width projects onto 80 pixels, leaving eight exterior pixels at each side.
        rows[12][0] = rows[13][1] = spans[inner] * N / (80.f * 4 * depth);
        for (float scale : {0.f, lightbuffer::FindReducedScale(2054)})
            for (bool centered : {false, true})
            {
                const Pixel soft{spread, float(centered), float(centered), scale};
                rows[31] = centered ? Pixel{} : Pixel{.5f, .5f};
                for (float gap : {-10.f, 20.f, 40.f})
                {
                    const std::vector<Pixel> map(M * M, Pixel{.5f - gap * .001f});
                    std::array<std::vector<Pixel>, 3> passes;
                    for (int tier = 0; tier < 3; ++tier)
                        passes[tier] = RenderSoft(t, tier, rows, soft, z, white, map);
                    for (UINT y = 2; y < N - 2; ++y)
                        for (UINT x = 2; x < N - 2; ++x)
                        {
                            float sum = 0;
                            for (const auto &pass : passes)
                            {
                                const float amount = 2 * pass[y * N + x][0];
                                if (!std::isfinite(amount) || amount < -tolerance || amount > 1 + tolerance)
                                    throw std::runtime_error("invalid cascade contribution");
                                sum += amount;
                            }
                            maxError = std::max(maxError, std::abs(sum - (gap > 0 ? 1.f : 0.f)));
                        }
                    if (gap < 0)
                        continue;
                    // As if only the inner pass had a caster, verify the handoff really blends
                    // to its neighbour along every cardinal and diagonal ray. A missing or
                    // permanently selected cascade could otherwise pass a uniform sum test.
                    for (int dy = -1; dy <= 1; ++dy)
                        for (int dx = -1; dx <= 1; ++dx)
                        {
                            if (!dx && !dy)
                                continue;
                            float previous = 1;
                            int blended = 0;
                            for (int radius = 24; radius <= 44; ++radius)
                            {
                                const int x = int(N / 2) - int(dx < 0) + dx * radius;
                                const int y = int(N / 2) - int(dy < 0) + dy * radius;
                                const float a = 2 * passes[inner][y * N + x][0];
                                const float b = 2 * passes[inner + 1][y * N + x][0];
                                if ((radius == 24 && a < .99f) || (radius == 44 && b < .99f) || a > previous + tolerance)
                                {
                                    std::printf("handoff tier=%d scale=%.3f ray=%d,%d radius=%d a=%g b=%g previous=%g\n",
                                                inner, scale, dx, dy, radius, a, b, previous);
                                    throw std::runtime_error("invalid cascade handoff");
                                }
                                blended += int(a > .1f && b > .1f);
                                previous = a;
                            }
                            if (blended < 2)
                                throw std::runtime_error("abrupt cascade transition");
                            ++rays;
                        }
                }
            }
    }
    std::printf("cascade seam rays=%d max_error=%.9g\n", rays, maxError);
    if (maxError > tolerance)
        throw std::runtime_error("uneven shadow at cascade boundary");
}

// Alternating blockers expose a gather selecting the wrong pair on either axis.
// The two symmetric bilinear samples straddle a texel centre by less than the
// hardware's subtexel step, so both must return the same analytical visibility.
void GatherCentres(Test &t)
{
    const auto code = Compile(std::string(lightbuffer::SUN_SHADOW_SHADER) + R"(
float4 probe(GameInterpolants i) : SV_Target
{
    float2 texel = i.position.xy + 8;
    return FindSoftCompare((texel + Softness.xy) / MapSize.x, 0.5, 0).xxxx;
}
)", "probe", "ps_5_0");
    const auto ps = t.PS(code->GetBufferPointer(), code->GetBufferSize());
    Test::Rows rows{};
    rows[26][0] = M;
    const std::vector<Pixel> white(N * N, Pixel{1, 1, 1, 1});
    std::vector<Pixel> map(M * M);
    float worst = 0;
    for (int axis : {0, 1})
    {
        for (UINT i = 0; i < M * M; ++i)
            map[i][0] = float((axis ? i / M : i) & 1);
        for (const float offset : {-.001f, .001f})
        {
            Pixel delta{};
            delta[axis] = offset;
            const auto samples = t.Render(ps.Get(), rows, delta, white, white, map, white);
            for (UINT i = 0; i < N * N; ++i)
            {
                const float expected = ((axis ? i / N : i) & 1) ? std::abs(offset) : 1 - std::abs(offset);
                if (!std::isfinite(samples[i][0]))
                    throw std::runtime_error("nonfinite shadow tap");
                worst = std::max(worst, std::abs(samples[i][0] - expected));
            }
        }
    }
    std::printf("shadow gather centre max error %.9g\n", worst);
    if (worst > .00002f)
        throw std::runtime_error("misaligned bilinear shadow gather");
}

// A broad penumbra extends past the old search spiral. Reproduce the diagonal
// and displacement per row measured in the 05:00:49 paving capture. The scene
// didn't record caster depths, so test several synthetic blocker separations.
void WideEdge(Test &t)
{
    const auto code = Compile(std::string(lightbuffer::SUN_SHADOW_SHADER) + R"(
float4 probe(GameInterpolants i) : SV_Target
{
    float2 n = ViewToWorld[0].xy;
    float density = ViewToWorld[0].z;
    float offset = (i.position.x - 48) * 0.025;
    float along = (i.position.y - 48) * 0.004;
    float2 origin = 0.5 + along * float2(-n.y, n.x) * density / MapSize.x;
    float2 step = n * density / MapSize.x;
    float2 boundary = origin + step * 0.348585;
    return float4(FindSoftShadow(origin + step * offset, 0.5, 0.000143, NEAR),
                  FindSoftShadow(boundary - step * (3 * 0.007881), 0.5, 0.000143, NEAR),
                  FindSoftShadow(boundary + step * (3 * 0.007881), 0.5, 0.000143, NEAR), 1);
}
)", "probe", "ps_5_0");
    const auto ps = t.PS(code->GetBufferPointer(), code->GetBufferSize());
    const std::vector<Pixel> white(N * N, Pixel{1, 1, 1, 1});
    constexpr Pixel soft{5.5f * lightbuffer::SUN_SPREAD_PER_SOFTNESS, 1, 1, 0};
    constexpr float captureAngle = 2.3494f;
    for (float density : {200.f, 37.5f})
    {
        const UINT size = density == 200 ? 1024 : 256;
        Test::Rows rows{};
        rows[0][0] = 2 * density / size;
        rows[2][2] = .001f;
        rows[26][0] = float(size);
        for (float gap : {20.f, 30.f, 40.f})
        {
            float worst = 0;
            for (float angle : {captureAngle, 0.f, .392699f, 1.178097f})
            {
                const float nx = std::cos(angle), ny = std::sin(angle);
                rows[12] = {nx, ny, density, 0};
                std::vector<Pixel> map(size_t(size) * size);
                for (UINT y = 0; y < size; ++y)
                    for (UINT x = 0; x < size; ++x)
                    {
                        const float side = (x + .5f - size / 2) * nx + (y + .5f - size / 2) * ny;
                        map[y * size + x][0] = side > 0 ? .5f - gap * .001f : 1.f;
                    }
                const auto result = t.Render(ps.Get(), rows, soft, white, white, map, white);
                const float radius = std::min(1.f, std::hypot(soft[0] * gap, 1.3f / density));
                double change = 0;
                for (const auto &pixel : result)
                    change += pixel[2] - pixel[1];
                for (UINT x = 0; x < N; ++x)
                {
                    // Analytic coverage of a circular filter crossing an infinite straight edge.
                    const float u = std::clamp((x + .5f - N / 2) * .025f / radius, -1.f, 1.f);
                    const float ideal = (std::acos(-u) + u * std::sqrt(1 - u * u)) / 3.14159265f;
                    for (UINT y = 0; y < N; ++y)
                    {
                        const float value = result[y * N + x][0];
                        if (!std::isfinite(value))
                            throw std::runtime_error("nonfinite wide shadow");
                        worst = std::max(worst, std::abs(value - ideal));
                    }
                }
                if (angle == captureAngle)
                {
                    change /= result.size();
                    std::printf("wide edge density=%.1f gap=%.0f six-row change=%.5f\n", density, gap,
                                change);
                    if (!std::isfinite(change) || change < -.001 || change > .115)
                        throw std::runtime_error("abrupt wide shadow contour");
                }
            }
            std::printf("wide edge max coverage error=%.5f\n", worst);
            if (worst > .10f)
                throw std::runtime_error("wide shadow clipped by blocker search");
        }
    }
}

// Render a moving diagonal edge in a small window at the captured map densities.
// Moving one screen pixel and comparing the same surface isolates screen-locked sample noise.
// Advancing the caster by one shadow texel measures the visible jump as the map updates.
void Motion(Test &t, const fs::path &root)
{
    const float reduced = lightbuffer::FindReducedScale(2054);
    constexpr float spread = 5.5f * lightbuffer::SUN_SPREAD_PER_SOFTNESS;
    const char *hashes[] = {"aeec90bf1dfc062c", "75e7333b56ff9f38", "cc51ac7099fa7fb1"};
    for (int tier = 0; tier < 3; ++tier)
    {
        const auto raw = Read(root / "20270101-022059/shaders" / (std::string("ps_") + hashes[tier] + ".cso"));
        auto native = t.PS(raw.data(), raw.size());
        Test::Rows rows{};
        // Leave space on both sides for the 1-unit soft footprint and the cascade blend.
        // This keeps the single-pass motion measurement inside the selected cascade.
        const UINT size = tier == 0 ? 768 : tier == 1 ? 256 : M;
        const float density = 3000.f / (tier == 0 ? 15.f : tier == 1 ? 80.f : 275.f);
        const float step = tier == 0 ? 0.8f : tier == 1 ? .44f : .37f;
        constexpr float depth = 22;
        for (int j = 0; j < 3; ++j)
        {
            rows[j * 4] = {2 * density / float(size), 0, 0, j < tier ? 4.f : 0.f};
            rows[j * 4 + 1] = {0, 2 * density / float(size), 0, 0};
            rows[j * 4 + 2] = {0, 0, .001f, .5f - depth * .001f};
        }
        rows[12][0] = rows[13][1] = step * N / (4 * density * depth);
        rows[14][2] = rows[15][3] = 1;
        rows[16][0] = .000142857f;
        rows[18][0] = 57.5f;
        rows[19][0] = .1f;
        rows[23][0] = .001f;
        rows[25][0] = .0002f;
        rows[26][0] = float(size);
        rows[27][0] = 80;
        rows[32] = {9.09091f, 9.09091f, 0, 0};
        rows[33][0] = rows[34][0] = N;
        rows[35][0] = .8f; // half-strength from fog
        const std::vector<Pixel> z(N * N, Pixel{depth}), white(N * N, Pixel{1, 1, 1, 1});
        auto render = [&](float scale, float pan, float advance, bool stock, float gap) {
            rows[tier * 4][3] = 2 * pan / float(size);
            std::vector<Pixel> map(size * size);
            for (UINT y = 0; y < size; ++y)
                for (UINT x = 0; x < size; ++x)
                {
                    bool blocks = float(x) < float(size / 2) + advance + .23f * (float(y) - float(size / 2));
                    map[y * size + x][0] = blocks ? .5f - .001f * gap : 1.f;
                }
            Pixel soft{spread, 1, 1, scale};
            if (stock)
                return t.Render(native.Get(), rows, {}, z, white, map, white);
            return RenderSoft(t, tier, rows, soft, z, white, map);
        };
        auto error = [](const std::vector<Pixel> &a, const std::vector<Pixel> &b, int shift) {
            double sum = 0;
            int count = 0;
            for (int y = 12; y < 84; ++y)
                for (int x = 20; x < 76; ++x)
                {
                    const int i = int(N) * y + x;
                    const double diff = 2. * (a[i + shift][0] - b[i][0]);
                    if (!std::isfinite(diff))
                        throw std::runtime_error("invalid moving edge");
                    sum += diff * diff;
                    ++count;
                }
            return std::sqrt(sum / count);
        };
        auto width = [](const std::vector<Pixel> &v) {
            int count = 0;
            for (int y = 20; y < 76; ++y)
                for (int x = 6; x < 90; ++x)
                {
                    const float value = v[y * N + x][0] * 2;
                    if (!std::isfinite(value) || value < -.001f || value > 1.001f)
                        throw std::runtime_error("edge out of range");
                    count += int(value > .10f && value < .90f);
                }
            return float(count) / 56;
        };
        const float gap = tier == 0 ? 2.f : 9.f;
        const auto stock = render(0, 0, 0, true, gap);
        const double stockJump = error(stock, render(0, 0, 1, true, gap), 0);
        // Move the map grid and its receiver together, rerasterizing a stationary
        // contact shadow. The residual variation isolates the moving texel phase.
        auto previous = render(0, 0, 0, false, 1.25f);
        constexpr int phases = 24;
        double energy = 0;
        for (int frame = 1; frame <= phases; ++frame)
        {
            const float phase = float(frame) / phases;
            auto current = render(0, phase, phase, false, 1.25f);
            const double delta = error(previous, current, 0);
            energy += delta * delta;
            previous = std::move(current);
        }
        const double phaseRms = std::sqrt(energy / phases);
        const float contactWidth = width(previous);
        std::printf("tier=%d contact phase RMS=%.6f width=%.2f\n", tier, phaseRms, contactWidth);
        constexpr double limits[]{.005, .013, .0165};
        if (phaseRms > limits[tier] || contactWidth > (tier ? 6.5f : 12.f))
            throw std::runtime_error("contact shadow phase noise or excessive blur");
        for (float scale : {0.f, reduced})
        {
            const auto edge = render(scale, 0, 0, false, gap);
            const auto pan = error(edge, render(scale, step, 0, false, gap), 1);
            const auto jump = error(edge, render(scale, 0, 1, false, gap), 0);
            const float contact = width(render(scale, 0, 0, false, 1.25f));
            const float wide = width(edge);
            std::printf(
                "tier=%d scale=%.3f panRMS=%.6f stepRMS=%.6f nativeStepRMS=%.6f edgePixels=%.2f contactPixels=%.2f\n",
                tier, scale, pan, jump, stockJump, wide, contact);
            if (!(pan < (scale == 0 ? .0001 : .006)) || jump >= stockJump || !(contact > 0 && contact < wide))
                throw std::runtime_error("unstable shadow or loss of contact hardening");
        }
    }
    Hr(t.d->GetDeviceRemovedReason(), "motion device status");
}
} // namespace sun_test
int wmain(int argc, wchar_t **argv)
{
    try
    {
        const bool hardware = argc == 3 && std::wstring_view(argv[2]) == L"--hardware";
        if (argc != 2 && !hardware)
            throw std::runtime_error("expected EQ2Graphics-captures path");
        sun_test::Test device(sun_test::vertexSource, hardware);
        sun_test::Check(device, argv[1]);
        sun_test::GatherCentres(device);
        sun_test::WideEdge(device);
        sun_test::Motion(device, argv[1]);
        sun_test::Cascades(device);
        sun_test::TurnAndFade(device);
        lightbuffer::OnDestroyDevice(nullptr);
        std::puts("PASS sun shader comparison");
    }
    catch (const std::exception &e)
    {
        std::fprintf(stderr, "FAIL %s\n", e.what());
        return 1;
    }
}
