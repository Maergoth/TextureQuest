#pragma once
// Reads content-addressed DDS files; keeps only bounded, verified session bytes.
#include "texture_map.hpp"
#include "material_upload.hpp"
#include "compressed_map.hpp"
#ifdef TQ_COMPACT_CACHE
#include "compact_cache.hpp"
#include "compact_index.hpp"
#include <atomic>
#endif
#include <bcrypt.h>
#include <vector>
#include <list>
#include <memory>
#include <mutex>
#include <unordered_map>

namespace tq {

class DDSReader {
public:
    using Pixels = std::shared_ptr<const unsigned char>;
    static constexpr size_t DefaultBytes = 1ull << 30, DefaultEntries = 2048;
    DDSReader(std::wstring directory, const TextureMap& map, size_t bytes = DefaultBytes, size_t entries = DefaultEntries)
        : Directory(std::move(directory)), Map(map), CacheLimit(bytes), EntryLimit(entries) {}

    struct Stats { size_t Bytes, Entries; uint64_t Hits, Loads, Evictions; };
#ifdef TQ_COMPACT_CACHE
    std::atomic<uint64_t> CompactLoads{0};
#endif
    Stats Snapshot() {
        std::lock_guard lock(CacheMutex);
        return {CachedBytes, Cache.size(), Hits, Loads, Evictions};
    }

    // The alias owns the entire verified file, even across thread handoff or LRU eviction.
    Pixels Acquire(const MapRow& row) {
        if (!Map.Loose || row.Archive >= Map.Archives.size()) return {};
        const MapArchive& file = Map.Archives[row.Archive];
        if (file.Bytes < 128 || file.Bytes > (64ull << 20) + 4096) return {};
        try {
            auto data = Find(file);
            if (!data) {
                // Coalesce duplicate reads without holding the index lock across I/O,
                // decoding or hashing. Independent digests can load concurrently.
                std::lock_guard loading(Stripes[file.Digest[0] % Stripes.size()]);
                data = Find(file);
                if (!data) {
                    data = Load(file, row);
                    if (!data || !Matches(*data, row)) return {};
                    Store(file, data);
                }
            }
            if (!Matches(*data, row)) return {};
            return Pixels(data, data->data() + row.PixelOffset);
        } catch (const std::bad_alloc&) {
            return {};
        }
    }

    // Compatibility for offline checks. A thread pin lasts until the next Read.
    const unsigned char* Read(const MapRow& row) {
        thread_local Pixels pinned;
        pinned = Acquire(row);
        return pinned.get();
    }

private:
    using Bytes = std::vector<unsigned char>;
    using Key = std::array<unsigned char, 32>;
    struct KeyHash {
        size_t operator()(const Key& key) const noexcept {
            size_t value;
            std::memcpy(&value, key.data(), sizeof(value));
            return value; // The index still compares all 32 bytes.
        }
    };
    struct Entry { Key Digest; std::shared_ptr<const Bytes> Data; };
    std::wstring Directory;
    const TextureMap& Map;
    const size_t CacheLimit, EntryLimit;
    std::mutex CacheMutex;
    std::array<std::mutex, 64> Stripes;
    std::list<Entry> Cache;
    std::unordered_map<Key, std::list<Entry>::iterator, KeyHash> Index;
    size_t CachedBytes = 0;
    uint64_t Hits = 0, Loads = 0, Evictions = 0;

    std::shared_ptr<const Bytes> Find(const MapArchive& file) {
        std::lock_guard lock(CacheMutex);
        auto it = Index.find(file.Digest);
        if (it == Index.end() || it->second->Data->size() != file.Bytes) return {};
        ++Hits;
        Cache.splice(Cache.begin(), Cache, it->second);
        return it->second->Data;
    }

    void Store(const MapArchive& file, const std::shared_ptr<const Bytes>& data) {
        std::lock_guard lock(CacheMutex);
        ++Loads;
        if (!EntryLimit || data->size() > CacheLimit || Index.contains(file.Digest)) return;
        try {
            Cache.push_front({file.Digest, data});
            try { Index.emplace(file.Digest, Cache.begin()); }
            catch (const std::bad_alloc&) { Cache.pop_front(); return; }
        } catch (const std::bad_alloc&) { return; } // hand off uncached
        CachedBytes += data->size();
        while (Cache.size() > EntryLimit || CachedBytes > CacheLimit) {
            Index.erase(Cache.back().Digest);
            CachedBytes -= Cache.back().Data->size();
            Cache.pop_back();
            ++Evictions;
        }
    }

    std::shared_ptr<const Bytes> Load(const MapArchive& file, const MapRow& row) {
        auto buffer = std::make_shared<Bytes>();
        auto path = Directory + file.Name;
        const auto open = [&path]() {
            return CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                               OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, nullptr);
        };
        HANDLE handle = INVALID_HANDLE_VALUE;
        const unsigned char* expected = file.Digest.data();
        bool compactFile = false;
#ifdef TQ_COMPACT_CACHE
        // A verified sibling is published atomically after conversion. Only
        // its absence allows the canonical DDS / previous TQZ representation.
        compact::Record record{};
        if (path.ends_with(L".dds") && compact::Find(Map,row,file,record)) {
            path.replace(path.size()-4,4,L".tqc");
            handle = open();
            if (handle != INVALID_HANDLE_VALUE) {
                compactFile = true;
                expected = record.Decoded;
            } else {
                if (GetLastError()!=ERROR_FILE_NOT_FOUND) return {};
                path.replace(path.size()-4,4,L".dds");
            }
        }
#endif
        if (!compactFile) handle = open();
        bool packed = false;
        bool scalar = false;
        if (handle == INVALID_HANDLE_VALUE && GetLastError()==ERROR_FILE_NOT_FOUND &&
            compressed::Size(file.Bytes) && row.PixelBytes==compressed::MipBytes &&
            path.ends_with(L".dds")) {
            const auto kind = RegularMaterial(Map,row);
            if (kind==MaterialKind::None) return {};
            path.replace(path.size()-4,4,L".tqz");
            handle = open();
            packed = true;
            scalar = kind==MaterialKind::Gloss;
        }
        if (handle == INVALID_HANDLE_VALUE)
            return {};
        BY_HANDLE_FILE_INFORMATION identity{};
        LARGE_INTEGER bytes{};
        bool valid = GetFileInformationByHandle(handle, &identity) && !(identity.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) &&
                     identity.nNumberOfLinks == 1 && GetFileSizeEx(handle, &bytes) &&
                     (compactFile ? bytes.QuadPart>9 && uint64_t(bytes.QuadPart)<file.Bytes
                      : packed ? bytes.QuadPart>136 && uint64_t(bytes.QuadPart)<file.Bytes
                             : uint64_t(bytes.QuadPart)==file.Bytes);
        DWORD read = 0;
        Bytes encoded;
        try {
            if (valid) {
                auto& target = packed || compactFile ? encoded : *buffer;
                target.resize(size_t(bytes.QuadPart));
                valid = ReadFile(handle, target.data(), DWORD(target.size()), &read, nullptr) && read == target.size();
            }
        } catch (const std::bad_alloc&) { valid = false; }
        CloseHandle(handle); // No FILE handles survive into GPU resource creation.
        if (!valid || (packed && !compressed::Decode(encoded,size_t(file.Bytes),scalar,*buffer)))
            return {};
#ifdef TQ_COMPACT_CACHE
        if (compactFile && (encoded[8]!=record.Mode ||
            !compact::Decode(encoded,row,size_t(file.Bytes),*buffer) || buffer->size()!=file.Bytes))
            return {};
#endif
        unsigned char digest[32];
        if (BCryptHash(BCRYPT_SHA256_ALG_HANDLE, nullptr, 0, buffer->data(), ULONG(buffer->size()), digest, 32) < 0 ||
            std::memcmp(digest, expected, 32) || std::memcmp(buffer->data(), "DDS ", 4))
            return {};
#ifdef TQ_COMPACT_CACHE
        if (compactFile) CompactLoads.fetch_add(1,std::memory_order_relaxed);
#endif
        return buffer;
    }

    static bool Matches(const Bytes& buffer, const MapRow& row) {
        uint32_t width, height, mips;
        std::memcpy(&height, buffer.data() + 12, 4);
        std::memcpy(&width, buffer.data() + 16, 4);
        std::memcpy(&mips, buffer.data() + 28, 4);
        if (!mips) mips = 1;
        return width == row.TargetWidth && height == row.TargetHeight && mips == row.TargetMips &&
            row.PixelOffset == 128 && row.PixelOffset <= buffer.size() && row.PixelBytes <= buffer.size() - row.PixelOffset;
    }
};

}
