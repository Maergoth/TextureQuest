<p align="center"><img src="docs/images/texturequest-banner.png" alt="TextureQuest — an EverQuest II texture pack" width="100%"></p>

# TextureQuest

**More detail. The EverQuest II you remember.**

<div align="center">

[![Download the latest TextureQuest installer for Windows (64-bit ZIP)](docs/images/download-windows.svg)][windows-installer]

[Installation instructions](#download-and-install)

</div>

[windows-installer]: https://github.com/Maergoth/TextureQuest/releases/download/v1.13.33/TextureQuest-Installer-1.13.33-windows-x64.zip

**[Changelog / What's new](CHANGELOG.md)** · [Developer changelog workflow](docs/CHANGELOG-WORKFLOW.md)

TextureQuest is a community texture pack for **EverQuest II Origins**. Its aim is to retain the game's original style, recognizable designs and art direction while bringing out the detail in armor, creatures, signs, buildings and terrain.

The pack covers **40,978 texture names**, mostly at **1K or 2K**, with selected large creatures and heavily stretched surfaces at **4K**. Some names share the same texture. It covers equipment, characters, creatures and environments. The pack keeps the game's models and animations. Optional Graphical Effects below change lighting. Some fine detail is newly generated, and results vary by texture.

## 1.13.34 Lighting and anti-aliasing

Press **Home → TextureQuest → Advanced → Anti-aliasing** to choose **None**, **Spatial** or **Temporal**.
The update also improves moving shadows, reduces flicker at a distance and speeds up scenes with many glowing lights.
Textures load in the background. Keep your existing 1.3.6 texture files.

## 1.13.33 Texture setup progress

The launcher shows the current stage, file counts and elapsed time. A second window on the same data folder can follow the active update. Use the first window to pause. GitHub connections now use Windows certificate verification.

If an older version cannot reach GitHub, use the green download button above. Close EQ2 and TextureQuest, extract the installer over your portable app and keep the existing `data` folder.

## 1.13.32 Ceremonial Tunic of Marr and compressed maps

Texture pack **1.3.6** gives the Ceremonial Tunic of Marr deeper relief and cleaner highlights. Its three custom 2K maps total **11 MB** of new texture downloads for players on 1.3.5. Righteousness keeps its sharpened detail.

The graphics add-on decompresses 15,629 other lighting maps on demand. Keep your portable data folder. Close EQ2, finish upgrading the graphics add-on, then select **Verify / Update textures**. Converting a full 1.13.30 cache can free around **64 GB**. [Changelog](CHANGELOG.md)

## 1.13.29 Righteousness and Grindhoof

Texture pack **1.3.4** sharpens the raised ribs and trim on the Righteousness armor and matches the head and body colors on Kunark rhinos. Other items using the same textures receive these changes too. Existing 1.3.3 installs need four texture downloads totaling 14.16 MB.

Close EQ2, choose **Get app update**, then select **Verify / Update textures** or **Finish upgrade** after the launcher restarts. [Changelog](CHANGELOG.md)

## 1.13.28 Veeshan’s Peak floor update

Texture pack **1.3.3** brings the rippled dirt and decorative paving closer to their original tones. The launcher uses EQ2’s original dirt blend mask to soften the small checks where the surfaces meet. Select **Get app update**, then close EQ2 and select **Verify / Update textures** or **Finish upgrade** after the launcher restarts. [Changelog](CHANGELOG.md)

## 1.13.27 texture updates

Texture pack **1.3.2** restores the climbing scuffs in Butcherblock Mountains and updates two Veeshan's Peak floors. The launcher reuses verified base downloads and fetches missing texture patches individually. Existing users can select **Get app update**, then **Verify / Update textures** or **Finish upgrade** after the app restarts. [Changelog](CHANGELOG.md)

## 1.13.26 radius default

Fresh profiles now use the maximum **3.2x particle-light radius**. Existing saved
radius choices and the slider's physical limits are unchanged. Quality presets
continue to preserve appearance preferences.

## 1.13.25 lighting update

Low now turns off particle lights and character shadows. Medium keeps character
shadows but turns particle lights off. High enables the same lighting features as
Max with half its light budgets. Selecting a tier applies these switches in both
the installer and ReShade; updates preserve your existing choices until you select
a preset again. Particle radius now reaches twice as far at the same slider value.

## 1.13.23 idle-overhead update

Hidden FPS no longer forces an otherwise unnecessary GUI frame. Disabled or
absent effects stop repeated searches, and inactive capture, sampler and
diagnostic paths skip unnecessary queries. Textures, rendering quality and saved
settings are unchanged. Build and lifecycle/concurrency checks passed; actual
game FPS gains remain unmeasured. [Details and remaining costs](docs/IDLE_HOOK_OVERHEAD.md).

## 1.13.22 lighting update

The qualified particle/object source observations, source-cache corrections,
static shadow-face culling and independent per-light visibility are now active.
The installer and ReShade share **Low, Medium, High and Max** lighting presets.
Finer shadow-map updates now follow the smoothed particle source, with much less
snapping reported in the local test. Quality presets preserve visual preferences.
New particle strength 1× equals 0.5× in 1.13.21; saved brightness migrates unchanged.
The failed shadow crossfade remains removed. Texture data remains **1.3.0**.
The installer's **What's new** shows the same [changelog](CHANGELOG.md) used here.

## Graphics setup

- **Textures (required):** the released texture pack.
- **Graphical Effects / DLSS:** lighting, shadows, AO, filtering, optional
  DLSS frame generation and neural rendering on supported hardware.

Choose components and a **Quality Presets** setting in the installer, close EQ2,
then **Apply changes**. **Press Home to show or hide settings**, then choose
**TextureQuest**. **Show FPS**, **Frame Gen** and **Quality Presets** are at the top;
individual controls are in **Advanced**, with captures, statistics and logging in
**Debug**. The comparison checkbox and active experimental labels are removed.

| Preset | Hardware starting point | Shared shadow maps | Emissive / particle lights | Particle character shadows | Anti-aliasing |
| --- | --- | ---: | ---: | ---: | --- |
| Low | RTX 2060 | 64 | Off / Off | Off | None |
| Medium | RTX 3070 | 128 | 128 / Off | Off | Spatial |
| High | RTX 4080 | 256 | 256 / 64 | 64 | Spatial |
| Max | RTX 5090 | 512 | 512 / 128 | 128 | Temporal |

These are engineering starting points, not hardware benchmark or FPS guarantees.
Resolution, crowds, the CPU and multiple clients all affect the available budget.
Low is the fresh-install default. Every preset enables **16x anisotropic filtering**,
AO and point-light shadows. Low disables character shadows and all emissive lights;
Medium enables character shadows and object emission but disables particle lights.
High and Max enable particle emission, surface-light smoothing and sun processing.
Max uses full supported capacities while preserving your chosen brightness,
radius and shadow softness. Rebuilt lamp lighting, corrective sun direction and
smooth text start off on fresh profiles; presets leave existing choices alone.

Choosing a preset applies performance features and capacities. Appearance
preferences survive and do not make the preset Custom. Custom means the effective
performance settings differ from all four presets. Frame Gen and Neural Rendering
start off on fresh installs and remain independent of presets. Upscaling and
Reflex driver mode stay removed. See the [graphics guide](docs/GRAPHICS_FEATURES.md)
for the preset tradeoffs and the shared shadow-pool limit.

**Numpad \*** switches textures and graphics off/on without changing your choices.
Uncheck Point-light shadows, Ambient occlusion and Sun lighting to stop world
light/depth processing. Filtering and textures work separately. Other enabled
ReShade effects can still need depth.

Frame Gen offers **2x / 3x / 4x** where supported. Neural Rendering is under
Advanced. Motion is estimated; performance and image quality depend on the scene
and hardware. A game cap near 60 FPS can help frame pacing. Extra AIO hotkeys are
disabled. Opening Home does not pause processing.

The graphics component integrates [Sichii's EQ2 Graphics](https://github.com/Sichii/Eq2GraphicsAddonRS)
into the world rendering passes before the HUD. Keep native lighting, material
shaders and GPU shadows enabled; they supply inputs this renderer needs. Native
game INIs and the game's bloom setting are preserved.

Point-light shadows preserve native lamp lighting by default. **Rebuild lamp
lighting** is an Advanced override that changes falloff and brightness. Emissive
lighting combines supported glowing objects and spell particles, with separate
**Particles** and **Objects** choices. Previously seen particles retain their
light for two seconds, then fade for one second; sources the game never submits
cannot be reconstructed. Supported model shaders replay material normals;
unknown paths retain geometric fallback.

Ambiguous particle groups can still move their representative light or change
shadow admission. Finer map updates improve continuity within a bounded budget;
they do not guarantee perfect motion in every scene. Corrective sun-direction
movement flicker remains unresolved; that override starts off on fresh profiles. Complete scene coverage, appearance and performance
are not guaranteed by controlled checks.

## Download and install

**[Download TextureQuest for Windows][windows-installer]**

1. Patch EQ2 Origins, then close the game and launcher. If you previously replaced PAKs, use the official patcher to restore stock files before installing the hook.
2. Extract the app outside your game folder. Keep your existing **data** folder alongside **TextureQuest.exe**.
3. Open TextureQuest, select your game folder, then click **Install graphics hook**. It downloads and prepares everything automatically.
4. Launch EQ2 normally. **Numpad \*** switches Original/Upscaled; use **Shortcut** to change it.

For a fresh installation, the launcher downloads about **32.65 GB** of generated and corrected channels from [TextureQuest-Textures](https://github.com/Maergoth/TextureQuest-Textures/releases/latest). It reads protected channels, headers and tails from your own game files and builds a **local cache of about 51.25 GB** plus a lookup map. Leave extra room for temporary files. Setup reuses verified files and leaves game PAKs unchanged.

**Install once, then launch normally.** ReShade loads the add-on when EQ2 starts, including after a reboot. No background watcher, service or startup task. TextureQuest can stay closed; keep the app, **data** and downloads in place.

**To remove Graphics hook:** close EQ2, open TextureQuest and click **Uninstall graphics hook**. Only the files it added and still recognises are removed; ReShade is removed only if TextureQuest installed it and it is unchanged. Saved DDS files are kept. If you previously used Replace mode, use the official patcher once to restore stock PAKs.

**Upgrading:** close EQ2 and use **Get app update**. After the app restarts, setup prepares and verifies the replacement before refreshing the owned hook. Verified obsolete PAK/DDS caches are removed after success. Custom textures, settings and receipts are kept. If a step needs attention, use **Finish upgrade**. Changed or unknown files are preserved.

Checking for updates leaves your installed hook and saved textures unchanged. Version checks only read update metadata. Updates reuse unchanged files and start required downloads while the remaining comparison continues. Files are verified before installation.

**Previously used Replace PAK files?** If setup asks, run the official EQ2 launcher → **Advanced Tools → Validate Game Assets** once. Close the launcher, then click **Finish upgrade**. TextureQuest cannot restore original game files itself.

ReShade's tutorial bar and stats are hidden by default. **Home** opens/closes its panel. Other configurable ReShade shortcuts are disabled, including screenshots, preset switching and effect/uniform hotkeys. **Numpad \*** (or your custom shortcut) remains the TextureQuest switch. **Settings → Reset ReShade shortcuts** reapplies these defaults with EQ2 closed. The brief ReShade startup notice may still appear.

**After a patch:** unchanged texture content still matches. Changed assets stay original; **Verify / Update textures** rebuilds the map against your current stock files. New artwork for a changed source requires a compatible texture release. If the patcher removes our files, reinstall the hook. An existing ReShade add-on build is used as is. A standard ReShade build is left unchanged and installation stops, explaining that the ReShade add-on build is needed. Any other `dxgi.dll`/`d3d11.dll` is left unchanged and installation stops.

**Get app update** downloads, verifies, installs and restarts TextureQuest, keeping **data**. Every new app version automatically reinstalls its owned hook and reapplies ReShade defaults, even if the hook is already present. The tutorial stays disabled. Close EQ2 when prompted; saved textures are reused. Changed or unknown files are preserved.

<details>
<summary>Pack contents and compatibility</summary>

Texture pack **1.3.0** includes **24,694 named replacements**, including 312 recovered 2K Maj'Dul/Desert of Flames textures and earlier repairs. Includes corrected shared Fae/Arasai male and female bodies, Qeynos stone trim and its companion map. Other released textures and recovered Maj'Dul content are preserved. The larger generation batch is still unfinished.

Compatibility with every asset, other graphics add-ons and future clients is not established. ReShade's add-on build is not intended for games with anti-cheat that inspects loaded modules. This graphics hook has no official approval; account-policy risk is unknown.

Matching DDS files replace stock data when EQ2 creates GPU textures. The stock-ReShade add-on and its Original/Upscaled hotkey remain. Upscaled mode needs no per-draw replacement work. Original mode loads stock copies on demand within a 512 MiB budget.

Identical originals share one upscale: the most-used existing version, with a stable tie-break. Known later corrections take priority. The existing 208 conflicting groups (486 named files) now have consistent selections; all named identities and categories remain in the dataset. These are dataset counts, not measured in-game coverage.

Apps 1.3.4 and earlier need one manual upgrade; preserve the existing data folder. [How the graphics hook works](docs/GRAPHICS_HOOK.md).

</details>

## Examples

Close-ups of older Norrath, using the original game models and their material layers with matching cameras and lighting. Original textures are on the left; released TextureQuest textures are on the right. These are 3D previews; appearance in game will vary with lighting, settings and character customization.

Expand a category to see close-up comparisons.

<details open>
<summary><strong>Armor</strong></summary>

**Faydark plate — engraved metal and scrollwork**

![Stock and TextureQuest Faydark ornate plate armor](docs/images/armor-faydark-plate.png)

</details>

<details>
<summary><strong>Weapons and shields</strong></summary>

**Qeynos Guard — metalwork, gem and glowing runes**

![Stock and TextureQuest Qeynos Guard shield](docs/images/shield-qeynos-guard.png)

**Dragon Sharp — blade and decorated grip**

![Stock and TextureQuest Dragon Sharp weapon](docs/images/weapon-dragon-sharp.png)

</details>

<details>
<summary><strong>Monsters</strong></summary>

**The Leviathan — mouth, teeth and scales**

Original 1K artwork beside the released 4K texture on the complete model.

![Original 1K and TextureQuest 1.1 4K Leviathan, side by side](docs/images/monster-leviathan-main-4k.png)

**Hell Boar — fur, skin and tusks**

![Stock and TextureQuest Hell Boar](docs/images/monster-hell-boar.png)

**Flesh Golem — face, skin and stitching**

![Stock and TextureQuest Flesh Golem](docs/images/monster-flesh-golem.png)

</details>

<details>
<summary><strong>Player faces</strong></summary>

**Dark Elf — skin and facial detail**

![Original stock and released TextureQuest Dark Elf face, side by side](docs/images/face-dark-elf.png)

</details>

<details>
<summary><strong>Architecture and signage</strong></summary>

**Signage — the bakery sign**

![Stock and TextureQuest bakery sign](docs/images/signage-bakery.png)

**Wood and metal — a Freeport door**

![Stock and TextureQuest Freeport wooden door](docs/images/wooden-door.png)

</details>

<details>
<summary><strong>Terrain</strong></summary>

**Terrain — Darklight Woods grass**

![Stock and TextureQuest Darklight Woods terrain](docs/images/terrain-darklight.png)

</details>

[View the full-size gallery](docs/GALLERY.md), including details about how the comparisons were made.

## Limitations

- **Seams and tiling can become more visible.** The original low-resolution textures softened or concealed some joins, repeated patterns and mismatched material boundaries. More detail can expose them.
- **AI can get details wrong.** Small lettering, symbols, eyes and tightly packed texture regions are particularly difficult. Some source information simply does not exist at higher resolution.
- **The original geometry still matters.** Low-polygon silhouettes, UV stretching, separate body parts and LOD changes remain. Texture work cannot fix every model or shader issue.
- **Some appearances may still have issues.** Character variants, facial customization and layered materials can produce results that differ from the previews.
- **Higher-resolution textures use more resources.** Storage, loading behavior and texture memory requirements can increase. Performance depends on your settings and system; no minimum hardware or FPS improvement is claimed.
- **Patches can change assets.** Graphics matching survives unchanged texture content; changed assets need updated mappings and remain original in the meantime.

Please [report a problem](https://github.com/Maergoth/TextureQuest/issues/new/choose) with the game version/server, zone or item/NPC, character race/gender/appearance where relevant, a close-up screenshot, and the TextureQuest version installed. Include whether **Verify installed textures** passes. Do not include account credentials or private logs.

## Updates

The installer checks the [latest release](https://github.com/Maergoth/TextureQuest/releases/latest) and fetches its required texture files. Installing the graphics hook still requires clicking **Install graphics hook**.

After a game patch, unchanged textures keep matching. Verify / Update textures refreshes current stock matching; changed sources stay original. Saved DDS files are reused.

### Can this leave the game's PAKs untouched?

Yes. **Graphics hook** adds `TextureQuest.addon64` and `TextureQuest.ini` beside EverQuest2.exe (or ReShade's AddonPath), plus the official ReShade add-on build as `dxgi.dll` (with a minimal `ReShade.ini` if none exists) if no ReShade is present. ReShade loads the add-on normally; it swaps matching textures when the game creates them. It does not inject from another process or redirect game archive reads. Existing EXE, PAKs and ReShade settings are preserved. [Technical summary](docs/GRAPHICS_HOOK.md).

The graphics hook is not officially approved by Daybreak. We cannot promise account safety.

### Can I choose only races, armor, weapons or an expansion?

The installer currently uses the complete pack. Categories and map types are retained in the DDS index for future selection controls; shared textures can affect several categories.

## Technical details and contributing

The [technical guide](docs/TECHNICAL.md) covers the model and generation recipe, resolution selection, material and DDS compatibility findings, corrections, validation, and building the installer. It also explains what is available to reproduce from this repository.

For manual downloads and checksums, use the [release files](https://github.com/Maergoth/TextureQuest/releases/latest). The installer fetches and verifies the required base and update files automatically. GitHub's **Source code (zip)** does not contain the textures.


### Build the app

Use Windows, 64-bit Python 3.12 with Tk support and the pinned build dependencies:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r src\texture_swapper\requirements-build.txt
.\.venv\Scripts\python.exe build_installer.py --manifest src/release-manifest.json --version 1.9.0 --graphics-runtime-dir graphics-runtime
```

The builder pins the graphics runtime and shared-texture choices. No offline PAK preparation tools are bundled. The legacy release manifest remains small app-update metadata; texture downloads come from the independent DDS source. See [the integration contract](docs/LOOSE_DDS.md) and [add-on build instructions](graphics-addon/BUILDING.md). Build into a fresh `--output-root`. Building does not install into EQ2 or generate textures.

## Credits and ownership

TextureQuest is an unofficial community project and is not affiliated with or endorsed by the EverQuest II developers or publisher. The original game artwork, names and trademarks belong to their respective owners. Distribution of this pack does not grant ownership of or relicense the underlying game assets. Third-party software notices are included with the installer.
