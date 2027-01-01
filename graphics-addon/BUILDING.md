# Building the TextureQuest add-on

For 1.13.30 build `regular_material_selfcheck.cpp` with the same compiler and libraries as `material_selfcheck.cpp`. Supply the verified map, the local objects directory containing `dds/` and the expected number of new material entries. The check reads each original mip chain from the reconstructed DDS, verifies its runtime lookup and checks packed gloss input. It requires a fixture including all three map types. The older self-check still tests the two Righteousness maps.

For 1.13.29 the native input list and core image are recorded in `RELEASE-NATIVE-SOURCE.json`. Use the same strict compilation flags and libraries below. Build `material_selfcheck.cpp` separately with the same include paths. Its arguments are a verified loose map, a locally reconstructed BGRA normal DDS and a locally reconstructed BGRA gloss DDS. It checks both stock upload representations, the original mip chains and invalid scalar inputs. These are CPU checks only.

The 1.13.19 core image was built with VS18 x64/MSVC14.50.35717 from
this release source. Its 477184-byte image is SHA256
`70a412241f79746970f7ef0930ec81cc3f97e772a0c4a16d3eb00b9da9837151`.
`RELEASE-NATIVE-SOURCE.json` records the actual local translation units and
headers captured by `/showIncludes`. The core no longer instantiates or calls
Reflex driver control, and its top menu exposes Show FPS, Frame Gen and Quality Presets. Advanced holds
individual controls; Debug holds diagnostics. Optional ABI1 exports supply native
preset query/apply and split panels, with the old panel retained for compatibility.
Historical low-latency helper files are not compilation inputs.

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

`DDSReader` keeps immutable session bytes only after full Windows BCrypt SHA256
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
