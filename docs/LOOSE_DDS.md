# Channel downloads and the local DDS cache

TextureQuest 1.13.40 downloads channel-source.json, the pinned indexes and
required channels-*.zip chunks from TextureQuest-Textures. Downloads contain
generated color channels or added material detail and lookup metadata. No original
alpha planes, original DDS headers/tails, whole DDS or game PAKs are downloaded.

Install graphics hook downloads, reconstructs, builds the map and installs the
hook automatically. Download / Resume can also prepare the cache separately.
With pack 1.3.6 about 32.65 GB of downloads become about 27.14 GB of local textures.
The player's existing EQ2 installation supplies protected original channels.

## Compact storage in 1.13.40

The launcher keeps pack 1.3.6, the channel URLs and the original lookup. It stores each eligible object in a separate `.tqc` file named for its source DDS digest. The launcher and native reader share a pinned index of 39,429 source identities, layouts and approved decoded hashes. An unrecognized object keeps its existing format.

All 23,874 converted color textures decode exactly. Only added 1K detail in 5,977 normal and 9,578 gloss files changes. The maximum channel shift is two steps out of 255. The original levels, normal controls and packed 4-bit gloss values are preserved. Custom armor and reflection files remain unchanged. These counts reflect the measured installation and may differ with game coverage.

On upgrade, the launcher checks that installed readers sharing this data folder support the new files. It then encodes and reads back each file before retiring its verified older copy. The reader can use a mixture of compact files, ordinary DDS files and older compressed material files. If conversion stops, choose **Resume setup** or **Settings → Repair textures**. Keep the matching add-on installed. Older readers cannot use compact files.

Workers decode one texture at a time, validate its size, layout and digest and use the existing 1 GiB memory cache. No expanded texture is written to disk during play.

## Earlier material storage in 1.13.31–1.13.39

The 15,629 active 1K lighting maps use the new storage format. The full cache is 51,248,413,096 bytes of texture files, excluding filesystem overhead, receipts and temporary downloads. Color textures and the custom Righteousness and Marr maps use ordinary DDS storage. Changed Marr files have individual downloads. All earlier files retain their original URLs.

The lookup and roster always describe the decoded DDS. A map with no plain DDS can use a sibling file named with the same digest and a `.tqz` extension. The header and trailer remain local, followed by the packed differences between consecutive values in each channel. Gloss stores a single verified scalar plane. Directions and reflections use blocks of 16 signed byte differences with a lossless width selected per block. The reader bounds both inputs and outputs, restores the channels, verifies SHA-256 and checks the layout before use. It keeps a 64 MiB cache with at most 16 entries, plus any active read pins. No expanded file is written during play.

Install the matching graphics add-on before converting existing maps with **Verify / Update textures**. Conversion holds each verified original until the packed copy passes an independent readback. Interrupted conversions can resume with either representation. Older add-ons can only read the ordinary DDS files. Keep the launcher and add-on together when moving the portable data folder.

## Reconstruction and updates

- Exact original DDS SHA/layout/mip fingerprint, channel ownership, payload SHA,
  wraps and target DDS/mip/tail hashes must match. No downloaded-stock fallback.
- The CPU recipe matches the approved local test: padded float32 Lanczos4,
  explicit per-axis wraps, BOX mips and pinned DirectXTex. No AI model is needed.
- Alongside the released RGB profiles, the launcher recognizes the two original
  Righteousness maps and the approved 1K normal, scalar gloss and signed
  reflection maps. It rebuilds native levels and control values locally.
- The 46 explicit new source-alpha references retain prior hashes as history;
  BC1 may requantize generated colour blocks where transparency requires it.
- Cache files and maps are immutable and verified before reuse. Interrupted
  downloads resume using checked prefixes; completed local DDS survive.
- Current source matching builds the lookup automatically from the local PAKs,
  read with writes denied. Changed or missing source groups remain original and
  are reported explicitly. No manual texture-to-model mapping is needed.
- An interrupted update keeps the old map and its referenced textures. Activation
  happens only with EQ2 closed; the hook loads it on the next normal launch.

Local mixed-origin DDS must never be re-uploaded. Public payloads remain separate
from this private cache. Categories and every named alias stay in the index.
Shared originals prefer known later corrections, then the most-used version with
a stable tie-break. All accepted body, stone and Ratonga corrections are retained.

## Graphics runtime

Stock full-add-on ReShade 6.8 and the reviewed graphics callbacks remain.
TQMAP002 maps sorted XXH3-128 original mip fingerprints to local DDS files.
Each local file is checked for SHA-256, size, layout and mips before use.
File paths are restricted to dds/<digest>.dds; arbitrary paths are refused.

The product has two states: Original / Upscaled. Numpad * toggles them and the
installer can change the shortcut. No background watcher or service. ReShade
loads the add-on on normal EQ2 launches, including after reboot.

Game PAKs stay unchanged. Existing Replace users should restore stock with the
official patcher once. Uninstall removes only owned, unchanged hook files and
keeps the local cache. Get app update preserves portable data.
