#pragma once

#include <d3d11_1.h>
#include <DirectXMath.h>
#include <wrl/client.h>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <utility>

namespace tq_aa
{
using Microsoft::WRL::ComPtr;

struct Reprojection
{
    DirectX::XMFLOAT4X4 inverseCurrent;
    DirectX::XMFLOAT4X4 previous;
    DirectX::XMFLOAT4 cameraMoved;
};

// The game overwrites the second full-size copy with UI immediately afterwards.
// Keep a private copy of that colour and its matched opaque depth for one frame.
struct SceneHistory
{
    using Clock = std::chrono::steady_clock;
    ComPtr<ID3D11Texture2D> color, depth;
    ComPtr<ID3D11ShaderResourceView> colorView, depthView;
    ComPtr<ID3D11Buffer> constants;
    DirectX::XMFLOAT4X4 matrix{};
    DirectX::XMFLOAT3 camera{};
    Clock::time_point time{};
    std::uint64_t frame = 0;
    UINT width = 0, height = 0;
    DXGI_FORMAT format = DXGI_FORMAT_UNKNOWN;

    bool Ensure(ID3D11DeviceContext *ctx, ID3D11Texture2D *opaque, ID3D11ShaderResourceView *view)
    {
        D3D11_TEXTURE2D_DESC desc;
        opaque->GetDesc(&desc);
        if (width == desc.Width && height == desc.Height && format == desc.Format)
            return constants != nullptr;
        // No retries on every frame if memory is tight. A resize or device reset permits another attempt.
        *this = {};
        width = desc.Width;
        height = desc.Height;
        format = desc.Format;
        ComPtr<ID3D11Device> dev;
        ctx->GetDevice(&dev);
        D3D11_SHADER_RESOURCE_VIEW_DESC read;
        view->GetDesc(&read);
        ComPtr<ID3D11Texture2D> z, rgb;
        ComPtr<ID3D11ShaderResourceView> zView, rgbView;
        if (FAILED(dev->CreateTexture2D(&desc, nullptr, &z))
            || FAILED(dev->CreateShaderResourceView(z.Get(), &read, &zView)))
            return false;
        desc.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        D3D11_BUFFER_DESC cb{sizeof(Reprojection), D3D11_USAGE_DEFAULT, D3D11_BIND_CONSTANT_BUFFER};
        if (FAILED(dev->CreateTexture2D(&desc, nullptr, &rgb))
            || FAILED(dev->CreateShaderResourceView(rgb.Get(), nullptr, &rgbView))
            || FAILED(dev->CreateBuffer(&cb, nullptr, &constants)))
            return false;
        depth = std::move(z);
        depthView = std::move(zView);
        color = std::move(rgb);
        colorView = std::move(rgbView);
        return true;
    }

    // Store the new camera only after issuing the copy. All comparisons refer to
    // the same pair of frames, including after a skipped scene or a master toggle.
    bool Project(const DirectX::XMMATRIX &current, DirectX::XMFLOAT3 eye, std::uint64_t now,
        Clock::time_point at, Reprojection &data) const
    {
        using namespace DirectX;
        if (!frame || now != frame + 1 || at - time > std::chrono::milliseconds(200))
            return false;
        XMFLOAT4X4 m;
        XMStoreFloat4x4(&m, current);
        const float facing = m._41*matrix._41 + m._42*matrix._42 + m._43*matrix._43;
        auto &d = data.cameraMoved;
        d = {eye.x - camera.x, eye.y - camera.y, eye.z - camera.z, 1};
        if (!(facing > 0.965f && facing < 1.01f && d.x*d.x + d.y*d.y + d.z*d.z < 9.0f))
            return false;
        XMVECTOR det;
        const XMMATRIX inverse = XMMatrixInverse(&det, current);
        if (!(std::abs(XMVectorGetX(det)) > 1e-7f) || XMMatrixIsNaN(inverse) || XMMatrixIsInfinite(inverse))
            return false;
        XMStoreFloat4x4(&data.inverseCurrent, inverse);
        data.previous = matrix;
        return true;
    }

    void Save(ID3D11DeviceContext *ctx, ID3D11Resource *target, ID3D11Texture2D *opaque,
        const DirectX::XMMATRIX &current, DirectX::XMFLOAT3 eye, std::uint64_t now, Clock::time_point at)
    {
        ctx->CopyResource(color.Get(), target);
        ctx->CopyResource(depth.Get(), opaque);
        DirectX::XMStoreFloat4x4(&matrix, current);
        camera = eye;
        time = at;
        frame = now;
    }
};

// The game can bind a slice of a larger constant buffer. Restoring only the
// buffer pointer would shift the following draw to the start of the allocation.
struct ScopedSceneInputs
{
    ID3D11DeviceContext1 *context = nullptr;
    ID3D11ShaderResourceView *views[3]{};
    ComPtr<ID3D11Buffer> cb;
    UINT first = 0, count = 0;

    void Bind(ID3D11DeviceContext1 *ctx, const SceneHistory &history, ID3D11ShaderResourceView *current,
        const Reprojection &data)
    {
        context = ctx;
        ctx->PSGetConstantBuffers1(4, 1, &cb, &first, &count);
        ctx->PSGetShaderResources(8, 3, views);
        ctx->UpdateSubresource(history.constants.Get(), 0, nullptr, &data, 0, 0);
        ctx->PSSetConstantBuffers(4, 1, history.constants.GetAddressOf());
        ID3D11ShaderResourceView *inputs[] = {current, history.depthView.Get(), history.colorView.Get()};
        ctx->PSSetShaderResources(8, 3, inputs);
    }

    ~ScopedSceneInputs()
    {
        if (!context)
            return;
        context->PSSetShaderResources(8, 3, views);
        for (auto *view : views)
            if (view) view->Release();
        context->PSSetConstantBuffers1(4, 1, cb.GetAddressOf(), &first, &count);
    }
};
} // namespace tq_aa
