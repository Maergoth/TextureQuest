// temporal_aa_selfcheck <captured EQ2 .cso directory> [--hardware]
// Share the native vertex shader, copy constants and readback fixture. Exercise the
// shader directly, independently of the add-on's history allocation and dispatch.
#define wmain spatial_aa_selfcheck_main
#include "scene_aa_selfcheck.cpp"
#undef wmain

namespace aa_test
{
using Depth = std::vector<uint32_t>;
using Reprojection = std::array<Row, 9>;
constexpr float DistantZ = 64.f;

// D3D depth = 1 - 0.1 / z. The stencil byte must have no effect.
static uint32_t D24(double z)
{
    return 0x7f000000u | uint32_t(std::lround((1 - .1 / z) * 0xffffff));
}

// Perspective projection with square pixels. dx,dy are the expected displacement
// to the previous sample in pixel space at z=64, including the D3D Y flip.
static Reprojection Move(float dx, float dy)
{
    return {{{1, 0, 0, 0}, {0, .5f, 0, 0}, {0, 0, 0, 1}, {0, 0, -10, 10},
             {1, 0, 0, 0}, {0, 2, 0, 0}, {0, 0, 1, -.1f}, {0, 0, 1, 0},
             {dx * DistantZ * 2 / W, -dy * DistantZ / H, 0, 1}}};
}

struct Temporal : Test
{
    ComPtr<ID3D11PixelShader> spatial, temporal;
    const Depth distant = Depth(W * H, D24(DistantZ));

    Temporal(const fs::path &path, bool hardware) : Test(path, hardware)
    {
        const D3D_SHADER_MACRO macros[] = {{"TQ_TEMPORAL", "1"}, {nullptr, nullptr}};
        auto compile = [&](ComPtr<ID3D11PixelShader> &shader, const D3D_SHADER_MACRO *defines)
        {
            ComPtr<ID3DBlob> code, log;
            const HRESULT result = D3DCompile(tq_aa::Shader, std::strlen(tq_aa::Shader), "scene-aa", defines, nullptr,
                "ps_main", "ps_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3 | D3DCOMPILE_WARNINGS_ARE_ERRORS, 0, &code, &log);
            if (log)
                std::fprintf(stderr, "%s\n", static_cast<const char *>(log->GetBufferPointer()));
            HR(result, "scene AA compile");
            HR(device->CreatePixelShader(code->GetBufferPointer(), code->GetBufferSize(), nullptr, &shader),
               "scene AA shader");
        };
        compile(spatial, nullptr);
        compile(temporal, macros);
    }

    ComPtr<ID3D11ShaderResourceView> Input(const void *bytes, bool depth)
    {
        D3D11_TEXTURE2D_DESC desc{W, H, 1, 1, depth ? DXGI_FORMAT_R24G8_TYPELESS : Format,
                                  {1, 0}, D3D11_USAGE_IMMUTABLE, D3D11_BIND_SHADER_RESOURCE};
        D3D11_SUBRESOURCE_DATA data{bytes, W * 4, 0};
        ComPtr<ID3D11Texture2D> texture;
        HR(device->CreateTexture2D(&desc, &data, &texture), "history input");
        D3D11_SHADER_RESOURCE_VIEW_DESC format{};
        format.Format = depth ? DXGI_FORMAT_R24_UNORM_X8_TYPELESS : Format;
        format.ViewDimension = D3D11_SRV_DIMENSION_TEXTURE2D;
        format.Texture2D = {0, 1};
        ComPtr<ID3D11ShaderResourceView> view;
        HR(device->CreateShaderResourceView(texture.Get(), &format, &view), "history SRV");
        return view;
    }

    Image Spatial(const Image &scene)
    {
        candidate = spatial;
        return Draw(scene, true, 1);
    }

    Image Resolve(const Image &scene, const Depth &depth, const Image &prior, const Depth &priorDepth,
                  const Reprojection &motion)
    {
        const auto d = Input(depth.data(), true), z = Input(priorDepth.data(), true), c = Input(prior.data(), false);
        ID3D11ShaderResourceView *inputs[]{d.Get(), z.Get(), c.Get()};
        const auto rows = Buffer(motion);
        ctx->PSSetShaderResources(8, 3, inputs);
        ctx->PSSetConstantBuffers(4, 1, rows.GetAddressOf());
        candidate = temporal;
        auto out = Draw(scene, true, 1);
        CheckAlpha(scene, out);
        return out;
    }
};

static void CheckReprojection(Temporal &test)
{
    const auto &distant = test.distant;
    const Depth sky(W * H, 0x7fffffffu), close(W * H, D24(4)), middle(W * H, D24(32));
    const auto scene = Pattern([](int x, int y) { return (x + y / 4) % 4 < 2 ? 52 : 112; });
    const auto spatial = test.Spatial(scene);
    // With identity projection and identical history, a valid temporal
    // resolve should reproduce raw input exactly, without a spatial prepass.
    auto stable = test.Resolve(scene, distant, scene, distant, Move(0, 0));
    int distinct = 0;
    for (int y = 2; y < H - 2; ++y)
        for (int x = 2; x < W - 2; ++x)
        {
            const int i = y * W + x;
            Check(stable[i] == scene[i], "stacked spatial filter with valid temporal history");
            distinct += scene[i] != spatial[i];
        }
    Check(distinct > 100, "non-stacking test lacks spatial features");
    const Image prior(W * H, Pixel{80, 80, 80, 247});
    auto motion = Move(2.25f, -1.5f);
    auto rejected = [&](const Depth &now, const Depth &before, const Reprojection &rows, const char *reason) {
        Check(test.Resolve(scene, now, prior, before, rows) == spatial, reason);
    };
    rejected(sky, sky, motion, "sky accepted history");
    rejected(close, close, Move(.125f, -.125f), "near surface accepted history");
    rejected(distant, sky, motion, "sky contributed to distant surface");
    rejected(distant, middle, motion, "previous foreground leaked into exposed background");
    rejected(middle, distant, motion, "background leaked onto new foreground");
    rejected(distant, distant, Move(112, 0), "camera cut retained history");
    const Image flash(W * H, Pixel{255, 255, 255, 247});
    Check(test.Resolve(scene, distant, flash, distant, motion) == spatial, "lighting cut left a trail");
    auto reset = motion;
    reset[8][3] = 0;
    rejected(distant, distant, reset, "invalid history changed scene");
    auto behind = motion;
    behind[6][2] = behind[7][2] = -1;
    rejected(distant, distant, behind, "behind-camera history contributed");

    // Moving forward changes the expected depth, even at the centre of the screen.
    auto forward = Move(0, 0);
    forward[8][2] = 2;
    rejected(distant, distant, forward, "compared previous depth with current depth");
    const Depth earlier(W * H, D24(DistantZ + 2));
    Check(test.Resolve(scene, distant, prior, earlier, forward) != spatial, "projected depth rejected");

    // Alternate foreground and background columns. Changed colours on occluded
    // taps must have no influence on the valid half of the bilinear footprint.
    auto striped = distant;
    auto poisoned = prior;
    for (int i = 0; i < W * H; i += 2)
    {
        striped[i] = D24(4);
        poisoned[i] = {245, 20, 5, 77};
    }
    auto mixed = test.Resolve(scene, distant, prior, striped, Move(.5f, 0));
    Check(mixed != spatial, "mixed-depth pixels lost all history");
    Check(mixed == test.Resolve(scene, distant, poisoned, striped, Move(.5f, 0)),
          "occluded tap leaked into valid sample");

    // Only a rectangle of the previous frame has a matching depth. Every changed
    // pixel must project into that rectangle (allowing the four bilinear taps).
    Depth patch = sky;
    for (int y = 32; y < 96; ++y)
        std::fill_n(patch.begin() + y * W + 48, 160, D24(DistantZ));
    for (int sign : {-1, 1})
    {
        const float dx = sign * 2.25f, dy = -sign * 1.5f;
        auto rows = Move(dx, dy);
        if (sign > 0)
        {
            // The same displacement from a shifted projection centre. This exercises
            // the previous matrix independently of camera translation.
            rows = Move(0, 0);
            rows[4][2] = 2 * dx / W;
            rows[5][2] = -2 * dy / H;
        }
        auto full = test.Resolve(scene, distant, prior, distant, rows);
        auto masked = test.Resolve(scene, distant, prior, patch, rows);
        int changed = 0, exposed = 0;
        for (int y = 0; y < H; ++y)
            for (int x = 0; x < W; ++x)
            {
                const int i = y * W + x;
                const float u = x + dx, v = y + dy;
                if (u < -.5f || u > W - .5f || v < -.5f || v > H - .5f)
                    Check(full[i] == spatial[i], "history clamped across screen edge");
                if (u <= 47 || u >= 208 || v <= 31 || v >= 96)
                {
                    Check(masked[i] == spatial[i], "history sampled at wrong coordinate");
                    if (x >= 48 && x < 208 && y >= 32 && y < 96)
                        exposed += full[i] != spatial[i];
                }
                else if (u >= 49 && u <= 206 && v >= 33 && v <= 94)
                {
                    Check(masked[i] == full[i], "valid history rejected inside projected patch");
                    changed += masked[i] != spatial[i];
                }
            }
        std::printf("motion %.2f,%.2f: %d changed, %d exposed pixels rejected\n", dx, dy, changed, exposed);
        Check(changed > 100 && exposed > 10, "reprojection check lacks active samples");
    }
}

static void CheckShimmer(Temporal &test, int contrast)
{
    // A distant oblique step and thin dark rails move by one eighth of a pixel per frame.
    // Measure frame-to-frame energy against the spatial pass over the same camera path.
    const auto &depth = test.distant;
    for (bool rails : {false, true})
    {
        double spatialEnergy = 0, temporalEnergy = 0;
        int minRailContrast = 255;
        Image lastSpatial, lastOut;
        for (int frame = 0; frame <= 24; ++frame)
        {
            const auto scene = Pattern([&](int x, int y) {
                const double side = x - 120.25 - y * .375 - frame * .125;
                const bool shadow = rails ? std::fmod(side + 224, 7.) < 1.25 : side < 0;
                return shadow ? 18 : 18 + contrast;
            });
            auto spatial = test.Spatial(scene);
            auto out = frame ? test.Resolve(scene, depth, lastOut, depth, Move(-.125f, 0)) : spatial;
            for (int y = 8; y < H - 8; ++y)
            {
                int low = 255, high = 0;
                for (int x = 8; x < W - 8; ++x)
                {
                    const int i = y * W + x;
                    Check(out[i][0] >= 18 && out[i][0] <= 18 + contrast, "history overshoot");
                    low = std::min(low, int(out[i][0]));
                    high = std::max(high, int(out[i][0]));
                    if (frame)
                    {
                        const int a = spatial[i][0] - lastSpatial[i][0], b = out[i][0] - lastOut[i][0];
                        spatialEnergy += a * a;
                        temporalEnergy += b * b;
                    }
                }
                minRailContrast = std::min(minRailContrast, high - low);
            }
            lastSpatial = std::move(spatial);
            lastOut = std::move(out);
        }
        std::printf("distant %s temporal/spatial motion RMS %.5f, minimum contrast %d/%d\n",
                    rails ? "rails" : "step", std::sqrt(temporalEnergy / spatialEnergy), minRailContrast, contrast);
        Check(spatialEnergy > 0 && temporalEnergy < .98 * spatialEnergy, "distant shimmer did not improve");
        Check(minRailContrast >= (rails ? contrast * .4 : contrast), "erased thin feature");
    }
}
} // namespace aa_test

int wmain(int argc, wchar_t **argv)
{
    try
    {
        const bool hardware = argc == 3 && std::wstring_view(argv[2]) == L"--hardware";
        aa_test::Check(argc == 2 || hardware, "expected native shader directory and optional --hardware");
        aa_test::Temporal test(argv[1], hardware);
        aa_test::CheckReprojection(test);
        for (int contrast : {7, 70})
            aa_test::CheckShimmer(test, contrast);
        aa_test::HR(test.device->GetDeviceRemovedReason(), "device");
        std::puts("PASS temporal AA, D24 reprojection, disocclusion, screen borders, near, sky, alpha and motion");
        return 0;
    }
    catch (const std::exception &e)
    {
        std::fprintf(stderr, "FAIL %s\n", e.what());
        return 1;
    }
}
