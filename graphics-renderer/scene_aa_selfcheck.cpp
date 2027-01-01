// Runs the captured EQ2 scene copy and the world AA replacement on identical native-format inputs.
// scene_aa_selfcheck <directory with captured .cso files> [--hardware]
#include "addon.cpp"
#include <windows.h>
#include <d3d11.h>
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include "scene_aa.hpp"

namespace aa_test
{
using Microsoft::WRL::ComPtr;
namespace fs = std::filesystem;
constexpr int W = 256, H = 128;
constexpr DXGI_FORMAT Format = DXGI_FORMAT_B8G8R8A8_UNORM;
using Pixel = std::array<uint8_t, 4>;
using Image = std::vector<Pixel>;
using Row = std::array<float, 4>;

static void Check(bool ok, const char *reason)
{
    if (!ok)
        throw std::runtime_error(reason);
}
static void HR(HRESULT hr, const char *reason)
{
    if (FAILED(hr))
    {
        std::fprintf(stderr, "HRESULT 0x%08lx\n", static_cast<unsigned long>(hr));
        throw std::runtime_error(reason);
    }
}
static std::string Read(const fs::path &path, uint64_t expected)
{
    std::ifstream file(path, std::ios::binary);
    Check(file.good(), "missing captured shader");
    std::string data{std::istreambuf_iterator<char>{file}, {}};
    uint64_t hash = 0xcbf29ce484222325ull;
    for (unsigned char c : data)
        hash = (hash ^ c) * 0x100000001b3ull;
    Check(hash == expected, "wrong captured shader");
    return data;
}

struct Test
{
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> ctx;
    ComPtr<ID3D11VertexShader> vs;
    ComPtr<ID3D11PixelShader> native, candidate;
    ComPtr<ID3D11Texture2D> target, readback;
    ComPtr<ID3D11RenderTargetView> rtv;
    ComPtr<ID3D11Buffer> vertices;
    ComPtr<ID3D11InputLayout> layout;
    std::array<ComPtr<ID3D11SamplerState>, 2> samplers;

    template <class T> ComPtr<ID3D11Buffer> Buffer(const T &data, UINT binding = D3D11_BIND_CONSTANT_BUFFER)
    {
        D3D11_BUFFER_DESC desc{sizeof(data), D3D11_USAGE_IMMUTABLE, binding};
        D3D11_SUBRESOURCE_DATA initial{&data};
        ComPtr<ID3D11Buffer> buffer;
        HR(device->CreateBuffer(&desc, &initial, &buffer), "buffer");
        return buffer;
    }

    Test(const fs::path &path, bool hardware)
    {
        const auto driver = hardware ? D3D_DRIVER_TYPE_HARDWARE : D3D_DRIVER_TYPE_WARP;
        D3D_FEATURE_LEVEL level;
        HR(D3D11CreateDevice(nullptr, driver, nullptr, 0, nullptr, 0, D3D11_SDK_VERSION, &device, &level, &ctx),
           "D3D11");
        Check(level >= D3D_FEATURE_LEVEL_11_0, "shader model 5 required");
        ComPtr<IDXGIDevice> dx;
        ComPtr<IDXGIAdapter> adapter;
        DXGI_ADAPTER_DESC adapterDesc{};
        HR(device.As(&dx), "DXGI");
        HR(dx->GetAdapter(&adapter), "adapter");
        HR(adapter->GetDesc(&adapterDesc), "adapter name");
        std::printf("Adapter %ls\n", adapterDesc.Description);
        const auto vertex = Read(path / L"vs_70ca5dc521e76921.cso", tq_aa::CopyVertex);
        const auto pixel = Read(path / L"ps_771d86624ba2cf56.cso", tq_aa::CopyPixel);
        HR(device->CreateVertexShader(vertex.data(), vertex.size(), nullptr, &vs), "game vertex");
        HR(device->CreatePixelShader(pixel.data(), pixel.size(), nullptr, &native), "game copy");
        const auto classify = [](const std::string &bytes, pipeline_subobject_type type, void *object) {
            shader_desc desc{bytes.data(), bytes.size()};
            pipeline_subobject sub{type, 1, &desc};
            shadows::OnInitPipeline(nullptr, {}, 1, &sub, {reinterpret_cast<uintptr_t>(object)});
        };
        classify(vertex, pipeline_subobject_type::vertex_shader, vs.Get());
        classify(pixel, pipeline_subobject_type::pixel_shader, native.Get());
        ComPtr<ID3DBlob> code, log;
        HRESULT result = D3DCompile(tq_aa::Shader, std::strlen(tq_aa::Shader), "scene-aa", nullptr, nullptr, "ps_main",
                                    "ps_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &code, &log);
        if (log)
            std::fprintf(stderr, "%s\n", static_cast<const char *>(log->GetBufferPointer()));
        HR(result, "AA shader compile");
        HR(device->CreatePixelShader(code->GetBufferPointer(), code->GetBufferSize(), nullptr, &candidate),
           "AA shader");
        const D3D11_INPUT_ELEMENT_DESC pos{
            "POSITION", 0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 0, D3D11_INPUT_PER_VERTEX_DATA, 0};
        HR(device->CreateInputLayout(&pos, 1, vertex.data(), vertex.size(), &layout), "vertex signature");
        vertices = Buffer(std::array<Row, 3>{{{-1, 1, 0, 0}, {3, 1, 2, 0}, {-1, -3, 0, 2}}}, D3D11_BIND_VERTEX_BUFFER);
        D3D11_TEXTURE2D_DESC td{W, H, 1, 1, Format, {1, 0}, D3D11_USAGE_DEFAULT, D3D11_BIND_RENDER_TARGET};
        HR(device->CreateTexture2D(&td, nullptr, &target), "scene target");
        HR(device->CreateRenderTargetView(target.Get(), nullptr, &rtv), "scene RTV");
        td.Usage = D3D11_USAGE_STAGING;
        td.BindFlags = 0;
        td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
        HR(device->CreateTexture2D(&td, nullptr, &readback), "readback");
        for (int n = 0; n < 2; n++)
        {
            D3D11_SAMPLER_DESC sampler{};
            sampler.Filter = n ? D3D11_FILTER_MIN_MAG_MIP_LINEAR : D3D11_FILTER_MIN_MAG_MIP_POINT;
            sampler.AddressU = sampler.AddressV = sampler.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP;
            sampler.MaxLOD = D3D11_FLOAT32_MAX;
            HR(device->CreateSamplerState(&sampler, &samplers[n]), "game sampler");
        }
    }

    void CheckDispatch()
    {
        using namespace lightbuffer;
        using tq_aa::Mode;
        Check(tq_aa::ValidMode(-1) == Mode::None && tq_aa::ValidMode(3) == Mode::None, "invalid AA mode");
        const Mode defaults[] = {Mode::None, Mode::Spatial, Mode::Spatial, Mode::Temporal};
        std::unordered_map<std::string, float> ini;
        const auto preferences = [&](unsigned i) {
            TQTextureOnlyPreferences(i == 0,
                [&](const char *key, auto &value) {
                    const auto it = ini.find(key);
                    if (it == ini.end()) return false;
                    using T = std::remove_reference_t<decltype(value)>;
                    if constexpr (std::is_same_v<T, bool>) value = it->second != 0;
                    else value = it->second;
                    return true;
                }, [&](const char *key, auto value) { ini[key] = static_cast<float>(value); });
        };
        BilinearEnabled = true;
        SurfaceSaturation = 0.275f;
        for (unsigned i : {0u, 0u, 1u, 2u, 3u, 0u, 1u})
        {
            preferences(i);
            tq_quality::VisitSettings(i, [&](const char *key, auto value) {
                // Exercise all live values without invoking the INI-based softness migration.
                if (std::string_view(key) == "SunShadowSoftening")
                    SunSoftness = value ? 1.6f : 0.f;
                else
                    Check(TQPresetSetting(key, value, true), "unrecognized preset control");
            });
            Check(TextureQuestWorldGraphicsQualityPreset() == static_cast<int>(i), "preset detection");
            Check(tq_aa::Requested.load() == defaults[i], "wrong preset AA");
            const auto mask = tq_world::WorldMask(shadows::SelectedWorldFeatures(), true, false);
            if (!i) {
                Check(!mask && !AnisotropyEnabled && !BilinearEnabled && !SurfaceSaturation.load() &&
                    !shadowmaps::MovingShadows && !glow::Enabled && !glow::ParticlesEnabled &&
                    !glow::ObjectsEnabled && !glow::SmoothLighting && !SunSoftness.load(),
                    "Low must run textures only, including after Max");
            } else {
                Check(AnisotropyEnabled && BilinearEnabled && std::abs(SurfaceSaturation.load()-0.275f)<1e-5f,
                    "Low appearance restoration");
                Check((mask & tq_world::PointWork) && (mask & tq_world::AOWork) &&
                    bool(mask & tq_world::SunWork) == (i >= 2) && glow::ParticlesEnabled == (i >= 2) &&
                    shadowmaps::LightLimit == int(64u << i), "lighting tiers");
            }
            tq_aa::Requested = i ? Mode::None : Mode::Temporal;
            Check(TextureQuestWorldGraphicsQualityPreset() == -1, "AA manual override ignored");
            Check(TQInitialAA(false, 0) == defaults[i] && TQInitialAA(true, 0) == Mode::None,
                  "legacy AA inference or explicit None lost");
        }
        BilinearEnabled = false;
        SurfaceSaturation = 0;
        Check(tq_world::WorldMask({false,false,false,false,true},true,false)==tq_world::SceneWork &&
              tq_world::WorldMask({false,false,false,false,true},false,false)==0, "AA-only master toggle");
        tq_aa::Requested = Mode::Temporal;
        CommitSceneAA(tq_aa::Requested.load());
        shadowmaps::ScreenWidth = W;
        shadowmaps::ScreenHeight = H;
        tq_world::Managed.Commit(true);
        tq_world::Work.Commit(tq_world::SunWork);
        capture::OnBindPipeline(nullptr, pipeline_stage::vertex_shader, {reinterpret_cast<uintptr_t>(vs.Get())});
        capture::OnBindPipeline(nullptr, pipeline_stage::pixel_shader, {reinterpret_cast<uintptr_t>(native.Get())});
        D3D11_TEXTURE2D_DESC td{W, H, 1, 1, Format, {1, 0}, D3D11_USAGE_DEFAULT, D3D11_BIND_RENDER_TARGET};
        ComPtr<ID3D11Texture2D> intermediate;
        ComPtr<ID3D11RenderTargetView> other;
        HR(device->CreateTexture2D(&td, nullptr, &intermediate), "first copy");
        HR(device->CreateRenderTargetView(intermediate.Get(), nullptr, &other), "first view");
        td.BindFlags = D3D11_BIND_DEPTH_STENCIL;
        td.Format = DXGI_FORMAT_D24_UNORM_S8_UINT;
        ComPtr<ID3D11DepthStencilView> z[2];
        for (auto &dsv : z)
        {
            ComPtr<ID3D11Texture2D> depth;
            HR(device->CreateTexture2D(&td, nullptr, &depth), "depth");
            HR(device->CreateDepthStencilView(depth.Get(), nullptr, &dsv), "depth view");
        }
        D3D11_DEPTH_STENCIL_DESC desc{};
        desc.DepthFunc = D3D11_COMPARISON_ALWAYS;
        ComPtr<ID3D11DepthStencilState> off;
        HR(device->CreateDepthStencilState(&desc, &off), "depth off");
        ctx->OMSetDepthStencilState(off.Get(), 0);
        int draws = 0;
        bool wasTemporal = false;
        auto attempt = [&](int i, bool indexed = false, bool partial = false) {
            auto *view = i ? rtv.Get() : other.Get();
            ctx->OMSetRenderTargets(1, &view, z[i].Get());
            const resource_view color{reinterpret_cast<uintptr_t>(view)};
            OnBindRenderTargets(nullptr, 1, &color, {reinterpret_cast<uintptr_t>(z[i].Get())});
            D3D11_VIEWPORT vp{0, 0, float(partial ? W/2 : W), float(H), 0, 1};
            ctx->RSSetViewports(1, &vp);
            shadowmaps::BoundDraw bound{ctx.Get(), {indexed, 3, 1, 0, 0, 0}};
            bool handled = TrySceneAA(bound, [&] {
                ++draws;
                ComPtr<ID3D11PixelShader> active;
                ctx->PSGetShader(&active, nullptr, nullptr);
                wasTemporal = active && active.Get() == TemporalAA.Get();
                ctx->Draw(3, 0);
            });
            ComPtr<ID3D11PixelShader> ps;
            ctx->PSGetShader(&ps, nullptr, nullptr);
            Check(ps.Get() == native.Get(), "restore game shader");
            return handled;
        };
        StartScene(true);
        Check(!attempt(0) && !attempt(1), "unfinished light pass");
        Processed = true;
        tq_world::Managed.Commit(false);
        Check(!attempt(0) && !attempt(1), "master off");
        tq_world::Managed.Commit(true);
        tq_world::Work.Commit(tq_world::CaptureWork);
        Check(!attempt(0) && !attempt(1), "capture alone");
        tq_world::Work.Commit(tq_world::SunWork);
        Check(!attempt(0) && !attempt(1) && !SceneAAFailed, "do not wait on pending compiler");
        shadows::OnInitDevice(nullptr);
        shadows::CompiledShaders.get();
        Check(SceneAAReady.load() && SceneAACode, "compiled with lamp worker");
        Check(!attempt(0) && !attempt(1, true) && !attempt(1), "interleaved draw");
        Check(!attempt(0, false, true) && !attempt(1), "character window");
        StartScene(true);
        Processed = true;
        Check(!attempt(0) && !attempt(0) && attempt(1), "only second distinct full copy");
        Check(!attempt(0) && !attempt(1) && draws == 1, "no HUD reapply");
        std::puts("PASS scene dispatch, disabled, capture, partial, interleaved, reset, once and restore");
        Check(TemporalAA && !wasTemporal, "spatial fallback without world depth");

        // The following frame has a camera, valid D24, and occupied slots that must survive AA.
        ComPtr<ID3D11DeviceContext1> ctx1;
        HR(ctx.As(&ctx1), "D3D11.1 context");
        auto gameConstants = Buffer(std::array<Row, 32>{});
        const UINT first = 16, count = 16;
        ctx1->PSSetConstantBuffers1(4, 1, gameConstants.GetAddressOf(), &first, &count);
        ComPtr<ID3D11ShaderResourceView> gameInput;
        ctx->PSGetShaderResources(0, 1, &gameInput);
        ID3D11ShaderResourceView *gameViews[] = {gameInput.Get(), nullptr, gameInput.Get()};
        ctx->PSSetShaderResources(8, 3, gameViews);
        td.Format = DXGI_FORMAT_R24G8_TYPELESS;
        td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
        std::vector<uint32_t> pixels(W * H, 0x7fff9999u);
        D3D11_SUBRESOURCE_DATA data{pixels.data(), W * sizeof(uint32_t), 0};
        HR(device->CreateTexture2D(&td, &data, &DepthCopy), "depth copy");
        D3D11_SHADER_RESOURCE_VIEW_DESC sd{};
        sd.Format = DXGI_FORMAT_R24_UNORM_X8_TYPELESS;
        sd.ViewDimension = D3D11_SRV_DIMENSION_TEXTURE2D;
        sd.Texture2D.MipLevels = 1;
        HR(device->CreateShaderResourceView(DepthCopy.Get(), &sd, &DepthCopyView), "depth SRV");
        tq_world::Work.Commit(tq_world::PointWork | tq_world::SceneWork);
        shadowmaps::CameraFound = shadowmaps::CurrentFrame.CameraKnown = true;
        shadowmaps::Camera = {899, -20, 33};
        auto frame = [&](bool expected, bool ordinary = true) {
            ++SunFrame;
            StartScene(ordinary);
            WorldToClip = DirectX::XMMatrixSet(1,0,0,0, 0,2,0,0, 0,0,1,-.1f, 0,0,1,0);
            WorldToClipKnown = Processed = DepthCopied = true;
            Check(!attempt(0) && attempt(1) && wasTemporal == expected, "temporal eligibility");
            Check(PreviousScene.frame == SunFrame, "frame identity");
            UINT offset = 0, size = 0;
            ComPtr<ID3D11Buffer> saved;
            ctx1->PSGetConstantBuffers1(4, 1, &saved, &offset, &size);
            Check(saved.Get() == gameConstants.Get() && offset == first && size == count, "restore game CB slice");
            for (UINT j=0; j<3; ++j)
            {
                ComPtr<ID3D11ShaderResourceView> view;
                ctx->PSGetShaderResources(8+j, 1, &view);
                Check(view.Get() == gameViews[j], "restore texture slots");
            }
        };
        frame(false);
        frame(true);
        CommitSceneAA(Mode::Spatial);
        Check(!TemporalAA && !PreviousScene.frame && !PreviousScene.color && !PreviousScene.depth &&
              !PreviousScene.constants && !PreviousScene.depthView, "spatial held temporal resources");
        Check(!attempt(0) && attempt(1) && !wasTemporal && !TemporalAA && !PreviousScene.color,
              "spatial dispatched temporal");
        CommitSceneAA(Mode::None);
        Check(!attempt(0) && !attempt(1) && !SceneAA && !TemporalAA && !PreviousScene.color,
              "None replaced a draw or retained resources");
        Check(tq_aa::Requested.load() == Mode::Temporal, "master disabled saved mode");
        CommitSceneAA(tq_aa::Requested.load());
        frame(false);
        frame(true);
        ++SunFrame;
        frame(false);
        shadowmaps::Camera.x += 10;
        frame(false);
        PreviousScene.time -= std::chrono::milliseconds(500);
        frame(false);
        frame(true);
        frame(false, false);
        SuspendScene(true);
        Check(!PreviousScene.frame, "master suspend clears temporal frame");
        frame(false);
        frame(true);
        ReleaseLightBuffer();
        Check(!PreviousScene.frame && !PreviousScene.color && !PreviousScene.depth, "release temporal allocations");
        // Return a spatial-only image to the outer comparison. Correct temporal
        // output can differ at an edge because it resolves from raw colour.
        CommitSceneAA(Mode::Spatial);
        tq_world::Work.Commit(tq_world::SceneWork);
        StartScene(true);
        Processed = true;
        Check(!attempt(0) && attempt(1) && !wasTemporal, "AA without lighting");
        std::puts("PASS AA preset upgrade, manual override, None, Spatial, Temporal, master and memory release");
        std::puts("PASS temporal dispatch, skipped frame, camera cut, timeout, scene reset, suspend and slot restoration");
    }

    Image Draw(const Image &scene, bool useAA, int linear, bool clipping = false, bool mip = false, bool crop = false,
               bool dispatch = false)
    {
        std::vector<Pixel> level1(W * H / 4, {91, 73, 186, 177});
        D3D11_TEXTURE2D_DESC desc{W,      H,      mip ? 2u : 1u,         1,
                                  Format, {1, 0}, D3D11_USAGE_IMMUTABLE, D3D11_BIND_SHADER_RESOURCE};
        const D3D11_SUBRESOURCE_DATA data[] = {{scene.data(), W * sizeof(Pixel), 0},
                                               {level1.data(), W * sizeof(Pixel) / 2, 0}};
        ComPtr<ID3D11Texture2D> image;
        ComPtr<ID3D11ShaderResourceView> view;
        HR(device->CreateTexture2D(&desc, data, &image), "input");
        HR(device->CreateShaderResourceView(image.Get(), nullptr, &view), "input SRV");
        std::array<Row, 11> shared{};
        shared[7][0] = clipping ? 1.f : 0.f;
        shared[8] = {1, 0, 0, 0}; // discard exactly the left half
        shared[10] = {0, 0, 1.f / W, 1.f / H};
        auto vsParams = Buffer(crop ? Row{.125f, .125f, .5f, .5f} : Row{0, 0, 1, 1});
        auto psParams = Buffer(std::array<uint32_t, 4>{mip ? 1u : 0u, 0, 0, 0});
        auto common = Buffer(shared);
        ID3D11Buffer *vb[] = {vsParams.Get(), common.Get()};
        ID3D11Buffer *pb[] = {psParams.Get(), common.Get()};
        ctx->VSSetConstantBuffers(0, 2, vb);
        ctx->PSSetConstantBuffers(0, 2, pb);
        const UINT stride = sizeof(Row), offset = 0;
        ctx->IASetVertexBuffers(0, 1, vertices.GetAddressOf(), &stride, &offset);
        ctx->IASetInputLayout(layout.Get());
        ctx->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        ctx->VSSetShader(vs.Get(), nullptr, 0);
        ctx->PSSetShader(useAA ? candidate.Get() : native.Get(), nullptr, 0);
        ctx->PSSetShaderResources(0, 1, view.GetAddressOf());
        ctx->PSSetSamplers(0, 1, samplers[linear].GetAddressOf());
        D3D11_VIEWPORT vp{0, 0, float(W), float(H), 0, 1};
        ctx->RSSetViewports(1, &vp);
        const float clear[4] = {1, 0, 1, 0};
        ctx->ClearRenderTargetView(rtv.Get(), clear);
        ctx->OMSetRenderTargets(1, rtv.GetAddressOf(), nullptr);
        if (dispatch)
            CheckDispatch();
        else
            ctx->Draw(3, 0);
        ctx->ClearState();
        ctx->CopyResource(readback.Get(), target.Get());
        D3D11_MAPPED_SUBRESOURCE mapped{};
        Image pixels(W * H);
        HR(ctx->Map(readback.Get(), 0, D3D11_MAP_READ, 0, &mapped), "read pixels");
        for (int y = 0; y < H; ++y)
            std::memcpy(pixels.data() + W * y, static_cast<uint8_t *>(mapped.pData) + mapped.RowPitch * y,
                        W * sizeof(Pixel));
        ctx->Unmap(readback.Get(), 0);
        return pixels;
    }
};

template <class F> static Image Pattern(F generate)
{
    Image image(W * H);
    for (int y = 0; y < H; ++y)
        for (int x = 0; x < W; ++x)
        {
            const auto luma = static_cast<uint8_t>(generate(x, y));
            image[y * W + x] = {luma, luma, luma, static_cast<uint8_t>((17 * x + 29 * y) % 256)};
        }
    return image;
}

static void CheckAlpha(const Image &a, const Image &b)
{
    for (size_t i = 0; i < a.size(); ++i)
        Check(a[i][3] == b[i][3], "changed source alpha");
}

// A synthetic moving step at several slopes. The reference integrates a straight edge
// over each pixel, rather than blurring the same aliased input we're testing.
static void Edges(Test &t, int linear)
{
    constexpr int dark = 20, bright = 232;
    double rawError = 0, aaError = 0, rawMotion = 0, aaMotion = 0;
    unsigned changed = 0, edgePixels = 0;
    for (const double slope : {.125, .25, -.375, .625, 1.})
    {
        Image previous, previousAA;
        double rawSlope = 0, aaSlope = 0;
        for (int frame = 0; frame <= 8; ++frame)
        {
            auto side = [&](double x, double y) { return x - 123.25 - slope * (y - H / 2) - frame * .125; };
            const auto source = Pattern([&](int x, int y) { return (side(x, y) >= 0) ? bright : dark; });
            const auto native = t.Draw(source, false, linear);
            Check(native == source, "native 1:1 copy mismatch");
            auto out = t.Draw(source, true, linear);
            CheckAlpha(native, out);
            for (int y = 10; y < H - 10; ++y)
                for (int x = 10; x < W - 10; ++x)
                {
                    const int k = y * W + x;
                    const double delta = side(x, y);
                    const double orig = native[k][0], aa = out[k][0];
                    Check(aa >= dark && aa <= bright, "overshoot at diagonal");
                    if (std::abs(delta) > 3)
                    {
                        Check(out[k] == native[k], "filter changed flat pixel far from edge");
                        continue;
                    }
                    ++edgePixels;
                    changed += int(out[k] != native[k]);
                    int hits = 0;
                    constexpr int samples = 16;
                    for (int v = 0; v < samples; ++v)
                        for (int u = 0; u < samples; ++u)
                            hits += int(side(x - .5 + (u + .5) / samples, y - .5 + (v + .5) / samples) >= 0);
                    const double ideal = dark + double(bright - dark) * hits / (samples * samples);
                    rawSlope += (orig - ideal) * (orig - ideal);
                    aaSlope += (aa - ideal) * (aa - ideal);
                    if (frame)
                    {
                        const double d = orig - previous[k][0], m = aa - previousAA[k][0];
                        rawMotion += d * d;
                        aaMotion += m * m;
                    }
                }
            // Integer camera movement must simply translate the result.
            if (frame == 0)
            {
                const auto shifted = Pattern([&](int x, int y) { return side(x - 1, y) >= 0 ? bright : dark; });
                auto translated = t.Draw(shifted, true, linear);
                for (int y = 10; y < H - 10; ++y)
                    for (int x = 10; x < W - 10; ++x)
                        Check(out[y * W + x][0] == translated[y * W + x + 1][0], "screen-dependent AA");
                const auto clipped = t.Draw(source, true, linear, true);
                const auto clippedNative = t.Draw(source, false, linear, true);
                for (int y = 0; y < H; ++y)
                    for (int x = 0; x < W; ++x)
                    {
                        const int i = y * W + x;
                        if (x < W / 2)
                        {
                            Check(clippedNative[i] == Pixel{255, 0, 255, 0}, "native clip mask");
                            Check(clipped[i] == clippedNative[i], "clip mask mismatch");
                        }
                        else
                            Check(clipped[i] == out[i], "unexpected discard");
                    }
            }
            previous = native;
            previousAA = std::move(out);
        }
        std::printf("slope %.3f coverage RMS ratio %.4f\n", slope, std::sqrt(aaSlope / rawSlope));
        Check(aaSlope < rawSlope, "diagonal coverage failed to improve for a slope");
        rawError += rawSlope;
        aaError += aaSlope;
    }
    std::printf("diagonals changed %u of %u samples, AA/native RMS ratios coverage %.5f motion %.5f\n", changed,
                edgePixels, std::sqrt(aaError / rawError), std::sqrt(aaMotion / rawMotion));
    Check(changed > 0 && aaError < rawError && aaMotion < rawMotion, "no aggregate diagonal improvement");
}

static void CheckDetails(Test &t, int linear)
{
    std::printf("sampler %s\n", linear ? "linear" : "point");
    const Image flat(W * H, Pixel{19, 135, 211, 168});
    const auto gradient = Pattern([](int x, int) { return x; });
    const auto low = Pattern([](int x, int y) { return 110 + 3 * ((x + y) % 2); });
    for (const Image *input : {&flat, &gradient, &low})
    {
        Check(t.Draw(*input, false, linear) == *input, "native control");
        Check(t.Draw(*input, true, linear) == *input, "flat, gradient or low-contrast result changed");
    }
    const auto rail = Pattern([](int x, int y) {
        if (y < 48)
            return x < 64 ? 20 : 232;
        return (x == 32 || x == 48 || x == 88 || x == 89 || (x > 128 && x < 194 && (x % 2) == 1)) ? 232 : 20;
    });
    const auto out = t.Draw(rail, true, linear);
    CheckAlpha(out, rail);
    int minRail = 255, maxGap = 0;
    for (int y = 61; y < H - 8; ++y)
    {
        minRail = std::min({minRail, int(out[y * W + 32][0]), int(out[y * W + 153][0])});
        maxGap = std::max({maxGap, int(out[y * W + 33][0]), int(out[y * W + 154][0])});
    }
    const int contrast = int(out[20 * W + 64][0]) - out[20 * W + 63][0];
    std::printf("straight contrast %d/212, one-pixel rails min=%d gap max=%d\n", contrast, minRail, maxGap);
    Check(contrast >= 190 && minRail - maxGap >= 80, "excess loss of sharp detail");
    Image colour = Pattern([](int x, int y) { return y < H / 2 + (x - W / 2) / 4 ? 255 : 0; });
    for (auto &px : colour)
    {
        px[1] = px[0] ? 16 : 235;
        px[2] = px[0] ? 17 : 182;
    }
    const auto horizontal = t.Draw(colour, true, linear);
    CheckAlpha(horizontal, colour);
    Check(horizontal != colour, "unfiltered near-horizontal colour step");
    for (const auto &px : horizontal)
        Check(px[1] >= 16 && px[1] <= 235 && px[2] >= 17 && px[2] <= 182, "colour ringing");
    auto mip = t.Draw(rail, false, linear, false, true);
    Check(mip == Image(W * H, Pixel{91, 73, 186, 177}), "native mip selector");
    Check(t.Draw(rail, true, linear, false, true) == mip, "nonzero mip modified");
    auto crop = t.Draw(rail, true, linear, false, false, true);
    auto nativeCrop = t.Draw(rail, false, linear, false, false, true);
    int peakRGB = 0, peakAlpha = 0;
    for (int k = 0; k < W * H; ++k)
        for (int j = 0; j < 4; ++j)
        {
            int delta = std::abs(int(crop[k][j]) - nativeCrop[k][j]);
            int &peak = (j == 3) ? peakAlpha : peakRGB;
            peak = std::max(peak, delta);
        }
    // Halfway linear samples may round to either adjacent UNORM value on WARP.
    // For actual 1:1 AA draws, CheckAlpha always requires byte equality.
    std::printf("crop fallback peak difference RGB=%d alpha=%d\n", peakRGB, peakAlpha);
    Check(std::max(peakRGB, peakAlpha) <= (linear ? 1 : 0), "cropped copy modified");
    Edges(t, linear);
}
} // namespace aa_test

int wmain(int argc, wchar_t **argv)
{
    try
    {
        const bool hardware = argc == 3 && std::wstring_view(argv[2]) == L"--hardware";
        aa_test::Check(argc == 2 || hardware, "expected native shader directory and optional --hardware");
        aa_test::Test test(argv[1], hardware);
        auto edge = aa_test::Pattern([](int x, int y) { return 3 * x > y + 200 ? 230 : 20; });
        const auto reference = test.Draw(edge, true, 0);
        aa_test::Check(reference == test.Draw(edge, false, 0, false, false, false, true), "host dispatch output");
        for (int mode = 0; mode < 2; ++mode)
            aa_test::CheckDetails(test, mode);
        aa_test::HR(test.device->GetDeviceRemovedReason(), "device");
        std::puts(
            "PASS scene AA, native shader pair, point/linear samplers, clipping, alpha, mip, crop, edges and motion");
        return 0;
    }
    catch (const std::exception &e)
    {
        std::fprintf(stderr, "FAIL %s\n", e.what());
        return 1;
    }
}
