<p align="center"><img src="docs/images/texturequest-banner.png" alt="TextureQuest — an EverQuest II texture pack" width="100%"></p>

# TextureQuest

**More detail. The EverQuest II you remember.**

<div align="center">

[![Download the latest TextureQuest installer for Windows (64-bit ZIP)](docs/images/download-windows.svg)][windows-installer]

[Installation instructions](#download-and-install)

</div>

[windows-installer]: https://github.com/Maergoth/TextureQuest/releases/download/v1.13.37/TextureQuest-Installer-1.13.37-windows-x64.zip

**[Changelog / What's new](CHANGELOG.md)** · [Developer changelog workflow](docs/CHANGELOG-WORKFLOW.md)

TextureQuest is a community texture pack for **EverQuest II Origins**. Its aim is to retain the game's original style, recognizable designs and art direction while bringing out the detail in armor, creatures, signs, buildings and terrain.

The pack covers **40,978 texture names**, mostly at **1K or 2K**, with selected large creatures and heavily stretched surfaces at **4K**. Some names share the same texture. It covers equipment, characters, creatures and environments. The pack keeps the game's models and animations. Optional Graphical Effects below change lighting. Some fine detail is newly generated, and results vary by texture.

## 1.13.38 Launcher update

**Play EQ2** is at the bottom right. The Freeport and Qeynos banner plays a
local 60 FPS video independently of update progress. It pauses when the
launcher loses focus. Turn off animation effects in Windows for a still image.
Use the main launcher button to update. Keep your existing 1.3.6 texture pack.

## 1.13.37 Frame Gen and shadows

- **Advanced → NVIDIA Reflex with Frame Gen** requests low-latency pacing on supported NVIDIA drivers while you play in the foreground. Frame Gen still starts off.
- Supported NPCs can now cast particle shadows without a nearby lamp. Particle light strength defaults to **6×** on new profiles. Saved values are preserved.
- The sun shadow filter checks a wider area to reduce angular patches on the ground.

## 1.13.35 Performance update

Dense particle shadows, ambient occlusion and packed gloss maps take less work
with the same quality settings.

## 1.13.34 Lighting and anti-aliasing

**Low now keeps only the texture and material map replacements.** For added lighting, select Medium, High or Max under **Home → TextureQuest → Quality Presets**.

Use **Home → TextureQuest → Advanced → Anti-aliasing** to choose **None**, **Spatial** or **Temporal**.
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

On the launcher's main screen, select **Graphical Effects / DLSS** if you want
extra effects, then choose a **Quality preset**. Close EQ2 and choose
**Install TextureQuest** for a new setup or **Apply changes** to save new choices.

In game, press **Home** to show or hide the ReShade panel. Choose **TextureQuest**
for **Show FPS**, **Frame Gen** and **Quality Presets**. **Advanced** holds
individual controls. **Debug** includes captures, statistics and logging.

| Preset | Hardware starting point | Shared shadow maps | Emissive / particle lights | Particle character shadows | Anti-aliasing |
| --- | --- | ---: | ---: | ---: | --- |
| Low | Textures only | Off | Off / Off | Off | None |
| Medium | RTX 3070 | 128 | 128 / Off | Off | Spatial |
| High | RTX 4080 | 256 | 256 / 64 | 64 | Spatial |
| Max | RTX 5090 | 512 | 512 / 128 | 128 | Temporal |

**Low** is the default. It keeps EQ2's own lighting, shadows and filtering.
**Medium** adds 16x anisotropic filtering, ambient occlusion, object lighting,
character shadows and 512-pixel moving shadow faces. **High** adds sun and
particle lighting, smoother surface lighting and 768-pixel moving shadows.
**Max** doubles High's light limits, uses 1024-pixel moving shadows and
stabilizes distant detail with Temporal AA.

These are starting points. Performance depends on resolution, scene and number
of clients. Manual overrides can show **Custom**. Frame Gen and Neural Rendering
are independent and start off. The [graphics guide](docs/GRAPHICS_FEATURES.md)
covers memory requirements and saved preferences.

**Numpad \*** switches textures and graphics off/on without changing your choices.
Choose **Low** to leave replacement textures active with native lighting. Other
ReShade effects may still use depth.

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

1. Patch EQ2 Origins, then close the game and its launcher. If you previously replaced PAKs, use the official patcher to restore stock files first.
2. Extract the ZIP outside your game folder. Keep your existing **data** folder beside **TextureQuest.exe**.
3. Open **TextureQuest.exe** and select **Choose folder** if prompted. Pick the folder containing **EverQuest2.exe**.
4. Choose your [graphics settings](#graphics-setup) and select **Install TextureQuest**. The main button changes to **Play EQ2** when setup finishes.
5. Choose **Play EQ2** or start EQ2 normally. **Numpad \*** switches between original and upgraded visuals. Use **Shortcut** in TextureQuest to change the key.

For a fresh installation, the launcher downloads about **32.65 GB** of generated and corrected channels from [TextureQuest-Textures](https://github.com/Maergoth/TextureQuest-Textures/releases/latest). It reads protected channels, headers and tails from your own game files and builds a **local cache of about 51.25 GB** plus a lookup map. Leave extra room for temporary files. Setup reuses verified files and leaves game PAKs unchanged.

**Install once, then launch normally.** ReShade loads the add-on when EQ2 starts, including after a reboot. No background watcher, service or startup task. TextureQuest can stay closed; keep the app, **data** and downloads in place.

### Updating and maintaining TextureQuest

Close EQ2 before making changes. The main button shows **Update TextureQuest** for launcher, graphics and texture updates. A launcher update verifies the download, restarts TextureQuest and resumes setup. If the button still says **Update TextureQuest**, choose it again to finish. Older versions may call these steps **Get app update** and **Finish upgrade**.

Keep your **data** folder. Updates reuse verified downloads, preserve custom textures and settings, and remove verified obsolete caches only after success. The launcher refreshes its own graphics files and reapplies ReShade defaults. If you pause a download, choose **Resume setup** to continue.

Use **Settings** for individual checks and repairs.

| Menu item | When to use it |
| --- | --- |
| **Check for updates** | Check GitHub for a newer release without changing installed files. |
| **Verify local files** | Check saved files without downloading or replacing anything. |
| **Repair textures** | Run a full scan and repair missing or damaged textures. Use this after an EQ2 patch to refresh matches against your current game files. |
| **Uninstall TextureQuest…** | Remove unchanged files installed by TextureQuest. Saved textures, modified files and third-party ReShade installs stay in place. |

If a previous setup replaced PAK files, run the official EQ2 launcher → **Advanced Tools → Validate Game Assets** once. Close the launcher, then return to TextureQuest and follow the main button. TextureQuest cannot restore original game files itself.

ReShade's tutorial bar and stats are hidden by default. **Home** opens/closes its panel. Other configurable ReShade shortcuts are disabled, including screenshots, preset switching and effect/uniform hotkeys. **Numpad \*** (or your custom shortcut) remains the TextureQuest switch. **Settings → Reset ReShade shortcuts** reapplies these defaults with EQ2 closed. The brief ReShade startup notice may still appear.

If the patcher removes TextureQuest's files, reinstall through the main button. Setup reuses a compatible ReShade add-on build. If it finds a standard ReShade build or another program's `dxgi.dll` or `d3d11.dll`, it stops and leaves those files unchanged.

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

Please [report a problem](https://github.com/Maergoth/TextureQuest/issues/new/choose) with the game version/server, zone or item/NPC, character race/gender/appearance where relevant, a close-up screenshot, and the TextureQuest version installed. Include the result of **Settings → Verify local files**. Do not include account credentials or private logs.

## Updates

Use **Settings → Check for updates** to check the [latest release](https://github.com/Maergoth/TextureQuest/releases/latest), then **Update TextureQuest** to install it. See [Updating and maintaining TextureQuest](#updating-and-maintaining-texturequest) for repair and uninstall options.

After a game patch, unchanged textures keep matching. Changed assets stay original until a compatible texture release is available.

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
