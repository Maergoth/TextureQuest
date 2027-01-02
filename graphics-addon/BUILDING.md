# Building the TextureQuest add-on

## Compact cache in 1.13.40

From this directory, run `build.cmd` with VS x64 Build Tools and the Windows
SDK installed. The default output is `out`. Set `TQ_NATIVE_OUT` to a separate
directory for an isolated build. The full build compiles the add-on and CPU
and DX11 checks, then verifies the embedded resource. `build.cmd addon` builds
only the DLL. The add-on includes the Zstandard decoder and needs no separate
Zstandard DLL. Distribute [the BSD license](deps/zstd/LICENSE) with the installer.

The decoder source subset under `deps/zstd` comes from the
[official Zstandard 1.6.0 release](https://github.com/facebook/zstd/releases/tag/v1.6.0).
The SHA-256 of `zstd-1.6.0.tar.gz` is
`2ba599ae2a257976278e7e71e998433a387bfd18aa7b78678229fd5d84f5e9b8`.
Only the common and decoder code listed in `build.cmd` is compiled. The Windows
resource compiler embeds `../src/assets/compact-v1.bin` as RCDATA 661.
`compact_index.hpp` checks its exact length and SHA-256 once per module.

The original lookup stays unchanged. On a cache miss, the worker searches
the embedded index by the original DDS digest. Eligible rows prefer
`dds/<original digest>.tqc`. If it is absent, the old DDS and TQZ paths
still work. An invalid compact file fails closed. The worker validates the
mode, geometry, bounded frame and decoded SHA-256 before the session cache
or GPU sees a replacement. Color outputs reproduce the original DDS exactly.
The regular gloss and normal entries use separate pinned decoded digests.
Custom armor and signed reflection maps retain the legacy representations.

Run `compact_selfcheck.exe <map> <objects> <unmatched.txt> [expected-compact-reads]`
for a read-only verification. Pass an empty file if no extra objects are
expected. Each extra line contains six whitespace-separated numbers giving
the archive index, target width, target height, mip count, family and pixel
bytes, in that order. The check disables the session cache so each alias
counts as a separate read. Run the stream checks below on both cache types.

## Frame Gen and NVIDIA Reflex in 1.13.37

`addon.cpp` routes ReShade's `finish_present` to `reflex_primary.hpp`. With
foreground Frame Gen making progress, the primary DX11 game swap chain can
request one `NvAPI_D3D_Sleep` after each successful real present. Generated
output frames never trigger pacing. No engine input or simulation markers
are available. This path uses neither Boost nor a frame cap.

`reflex_driver.hpp` loads the system `nvapi64.dll` on demand. No NVIDIA DLL
or import library ships with the add-on. `reflex_policy.hpp` respects existing
pacing settings and releases its request on loss of focus, Original mode,
stalled or disabled Frame Gen, and teardown. A successfully initialized NVAPI
module stays resident until process exit. `reflex_selfcheck.cpp` uses injected
test doubles to exercise the policy without measuring hardware latency.

## Background streaming in 1.13.34

The add-on keeps the original DX11 texture intact. On a matched
shader view, two background workers read, verify and unpack its replacement.
The session cache owns at most 1 GiB or 2,048 verified files per process.
It grows on demand. Active pins, temporary decode buffers and GPU copies are
separate. The CPU reader requires a full digest match on a cache miss and
checks the row geometry on every handoff. The old limits below describe
released builds.

Workers create immutable textures when the driver supports concurrent
creation. They never use the immediate context. Other devices drain prepared
data on Present, with a 1 ms soft limit, eight creations and 16 MiB per
batch. The first object is always allowed, even if it exceeds the budget.
The queue holds up to 8,192 waiting jobs and 64 completions within a 64 MiB
payload budget. An invalid or unverified replacement leaves the game texture
bound. Cancelling a view invalidates its ticket. Only the current ticket
can publish a replacement. Original mode binds the game's own views.

The Debug section shows cache and worker totals. The release descriptor
records the compiled sources and add-on hash.

Build both test programs below like selfcheck.cpp and link d3d11.lib and
dxgi.lib as well. Run them outside the game folder.

- `stream_selfcheck.exe <TQMAP002 path> <objects directory>` uses 96
  installed 1K maps. It checks cache limits, sharing, invalid inputs, stale
  work, device ownership, both toggle states and shutdown. Run in a clean
  directory without a graphics proxy for the software DX11 fallback.
- `stream_d3d11_selfcheck.exe --dxgi` expects a separate test directory
  with the candidate, the matching ReShade provider as dxgi.dll and a
  test TextureQuest.ini referencing an existing map, objects and stock
  PAKs. Set optional graphics components off. Run with a compatible hardware
  device and a full 1.3.6 map. It tests stock-first binds, typed and
  typeless views, signed and packed maps, both custom armor sets, all mip
  bytes and view churn. It makes no changes to game assets. With the
  provider as d3d11.dll instead, omit the flag.

Build `regular_material_selfcheck.cpp` with the same compiler, libdeflate sources and libraries as `selfcheck.cpp`. Supply the verified map, the local objects directory containing `dds/` and the expected number of new material entries. It uses the add-on reader to load ordinary or compressed files, checks cache hits, verifies each original mip chain and checks packed gloss input. It requires all three map types. The older self-check still tests the two Righteousness maps.

For 1.13.29 the native input list and core image are recorded in `RELEASE-NATIVE-SOURCE.json`. Use the same strict compilation flags and libraries below. Build `material_selfcheck.cpp` separately with the same include paths. Its arguments are a verified loose map, a locally reconstructed BGRA normal DDS and a locally reconstructed BGRA gloss DDS. It checks both stock upload representations, the original mip chains and invalid scalar inputs. These are CPU checks only.

The 1.13.19 core image was built with VS18 x64/MSVC14.50.35717 from
this release source. Its 477184-byte image is SHA256
`70a412241f79746970f7ef0930ec81cc3f97e772a0c4a16d3eb00b9da9837151`.
`RELEASE-NATIVE-SOURCE.json` records the actual local translation units and
headers captured by `/showIncludes`. That 1.13.19 build omitted Reflex driver
control. Its top menu exposes Show FPS, Frame Gen and Quality Presets. Advanced holds
individual controls; Debug holds diagnostics. Optional ABI1 exports supply native
preset query/apply and split panels, with the old panel retained for compatibility.
The 1.13.19 build excluded the historical low-latency helpers.

For a separate rebuild, use an x64 developer prompt and an isolated output
directory. The release command used `/Brepro /std:c++20 /O2 /MT /EHsc /W4 /WX
/permissive- /DNDEBUG /DUNICODE /D_UNICODE /D_WIN32_WINNT=0x0A00 /showIncludes`,
the include directories `deps/reshade/include`, `deps/xxhash`,
`deps/libdeflate`, `deps/imgui`, and these translation units:

- addon.cpp
- deps/libdeflate/lib/deflate_decompress.c
- deps/libdeflate/lib/zlib_decompress.c
- deps/libdeflate/lib/adler32.c
- deps/libdeflate/lib/utils.c
- deps/libdeflate/lib/x86/cpu_features.c

Link a DLL with `user32.lib bcrypt.lib`. Generic `build.cmd` also builds the
retained selfchecks; those executables are not part of the published add-on.
A rebuild is a new candidate and must not silently replace the exact release
image or reuse its review/runtime pins.

The 1.13.19 core passes `/W4 /WX` with zero warnings. A focused CPU fixture
passes 38 checks of absent/legacy/current ABI handling, live preset query/apply,
invalid indices, null runtime and separate panel dispatch. No game or GPU
benchmark is implied by these interface checks.

In 1.13.19, `DDSReader` keeps immutable session bytes only after full Windows BCrypt SHA256
admission. A per-reader mutex serializes misses; the LRU owns at most 16 entries
and 64 MiB. Each read still checks dimensions, mips and pixel bounds. A thread's
returned bytes remain pinned until its next Read even across eviction; those
active pins can temporarily exceed the cache-owned limit. Eviction or a new
reader rechecks disk identity, size and SHA. No disk cache or worker is added.

The dedicated native CPU/filesystem fixture passed 185 checks with 47 actual
instrumented Reader SHA calls. Physical symlink creation was denied by Windows
1314 and is explicitly skipped; the separate injected reparse-attribute branch
passed. These are correctness checks, with no measured EQ2 FPS/load-time claim.

Runtime lookup remains XXH3-128 and the loose map remains TQMAP002. See
[the DDS contract](../docs/LOOSE_DDS.md). ReShade add-on headers, xxHash and
libdeflate retain their respective dependency licenses under `deps/`.

The release's separate ReShade provider is the retained custom depth-demand
build, not an unmodified official installer DLL. Its unchanged 5410816-byte
image is SHA256 `af45413c73384ec412930efd2daba2523f8d04003ff8e89d2cf86e1141ab7d9e`;
provider source/build provenance is under `provider/`. Native payloads are
release assets; `graphics-runtime/RUNTIME.json` selects their exact bytes.
