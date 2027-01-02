<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="src/assets/texturequest-banner.png">
    <img src="docs/images/texturequest-harbor.webp" width="100%" alt="TextureQuest. Lucan and Antonia overlook Freeport and Qeynos beneath the shattered moon.">
  </picture>
</p>

<div align="center">

**Sharper armor, creatures and landscapes for EverQuest II.**
Keep EQ2’s original lighting or add new lights, shadows and anti-aliasing.

[![Download TextureQuest for Windows (64-bit ZIP installer)](docs/images/download-windows.svg)][windows-installer]

[![Installer downloads and estimated update checks. How are these counted?](https://raw.githubusercontent.com/Maergoth/TextureQuest/readme-stats/usage.svg)](#updates)

[Install](#download-and-install) · [Before and after](docs/GALLERY.md) · [Graphics](#graphics-setup) · [Update or repair](#updates) · [What’s new](CHANGELOG.md)

</div>

[windows-installer]: https://github.com/Maergoth/TextureQuest/releases/download/v1.13.40/TextureQuest-Installer-1.13.40-windows-x64.zip

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/tower-of-the-moon-still.webp">
    <img src="docs/media/tower-of-the-moon.webp" width="704" alt="Lights circle a golden orrery, then a swirling spell casts blue and violet light across the walls and floor.">
  </picture>
  <br>
  <strong>In-game lighting</strong> · <a href="https://raw.githubusercontent.com/Maergoth/TextureQuest/main/docs/media/tower-of-the-moon.mp4">Download the full-resolution video (15 seconds, 52 MB)</a>
</p>

## Download and install

**First install** · Windows 64-bit · About **33 GB** to download and **27 GB** on disk, plus temporary space. The [installer ZIP][windows-installer] is about 240 MB. The launcher downloads the texture pack during setup.

1. **Patch EQ2**, then close the game and its launcher. If you used an older pack that replaced PAKs, run **Advanced Tools → Validate Game Assets** in the official launcher first.
2. **Extract the ZIP** to a permanent folder outside your game folder. Open **TextureQuest.exe**.
3. Select **Choose folder** if prompted. Pick the folder containing `EverQuest2.exe` and `paks`.
4. Leave **Low** selected for upgraded textures with EQ2’s lighting. For extra effects, select **Graphical Effects / DLSS** and choose a [higher preset](#graphics-setup).
5. Select **Install TextureQuest**. When the bottom-right button changes to **Play EQ2**, you’re ready.

After setup, you can launch EQ2 normally and leave TextureQuest closed. Keep the launcher folder and its **data** folder in place. TextureQuest loads replacements through a ReShade add-on and leaves your game’s PAKs intact.

> **Already installed?** Close EQ2 and choose **Update TextureQuest**. Keep your **data** folder. The first update to 1.13.40 compresses saved textures on your PC. This can take a while. You can pause and resume without downloading the pack again.

## In-game controls

| Key | What it does |
| --- | --- |
| <kbd>Numpad *</kbd> | Switch between original and enhanced visuals. Use **Shortcut** in the launcher to choose another key. |
| <kbd>Home</kbd> | Open or close ReShade. Select the **TextureQuest** tab to adjust graphics, show FPS or enable Frame Gen. |

## Graphics setup

| Preset | What you get | Anti-aliasing |
| --- | --- | --- |
| **Low** · Default | Higher-resolution textures and material maps with EQ2’s own lighting and shadows | Off |
| **Medium** | Adds ambient occlusion, object lights, character shadows and sharper textures at an angle | Spatial |
| **High** | Adds sunlight and particle lighting with more detailed moving shadows | Spatial |
| **Max** | More simultaneous lights and the highest shadow detail | Temporal |

Try a lower preset in busy zones or when running multiple clients. In the launcher, close EQ2 before choosing **Apply changes**. In game, change presets under **Home → TextureQuest**.

Frame Gen and Neural Rendering start off. For supported hardware, individual effects and troubleshooting, see the [graphics guide](docs/GRAPHICS_FEATURES.md). Keep EQ2’s native lighting, material shaders and GPU shadows enabled when using the added effects.

## Updates

Close EQ2 first. **Update TextureQuest** verifies the download and restarts the launcher when needed. If the same button reappears, select it again to finish. You can pause a texture download and choose **Resume setup** later.

| I want to… | Open **Settings** and choose |
| --- | --- |
| See if a newer version is available | **Check for updates** |
| Check saved files without changing them | **Verify local files** |
| Fix missing textures or refresh matches after an EQ2 patch | **Repair textures** |
| Remove the add-on and keep saved textures | **Uninstall TextureQuest…** |

The launcher clears temporary app copies after a successful restart. It also checks for completed updates left by older versions. If an update fails, keep the recovery files.

**How are the counters calculated?** GitHub counts downloads of the installer ZIP across public releases. We estimate update checks from downloads of the file the launcher reads at startup and when you choose **Check for updates**. The totals refresh periodically and can include repeat checks, manual downloads and tests. They don’t measure individual players or completed installs.

<details>
<summary><strong>Troubleshooting and compatibility</strong></summary>

- **Setup is already running.** Look for the first launcher window. A second window can follow progress. Pause or resume from the first window.
- **Another graphics add-on is installed.** TextureQuest can reuse a compatible ReShade add-on build. If it reports a conflicting `dxgi.dll` or `d3d11.dll`, check which program owns it before making changes.
- **Something looks wrong.** Use <kbd>Numpad *</kbd> to compare. The full pack covers 40,978 texture names, mostly at 1K or 2K. Shared textures, model seams and AI-generated details can affect appearances. Game patches can change which textures match.
- **Still stuck?** [Report an issue](https://github.com/Maergoth/TextureQuest/issues/new/choose) with the launcher version, zone or item, a screenshot and your verification result. Leave out account details and private logs.

</details>

## Examples

[![Faydark plate armor comparison on the same chest mesh, original and TextureQuest](docs/images/armor-faydark-plate.png)](docs/GALLERY.md#armor)

[Compare the Spaulders of Righteousness in game](docs/GALLERY.md) or [browse 3D previews of armor, faces, creatures and terrain](docs/GALLERY.md#3d-previews).

[Download the full 60 FPS launcher video (MP4, 6.6 MB)](https://raw.githubusercontent.com/Maergoth/TextureQuest/main/src/assets/texturequest-banner.mp4).

## Credits and ownership

TextureQuest is an unofficial community project. Daybreak has not approved the graphics hook, and account safety cannot be guaranteed. Game artwork, names and trademarks belong to their respective owners. The pack grants no rights to the underlying assets.

The graphics component integrates [Sichii’s EQ2 Graphics](https://github.com/Sichii/Eq2GraphicsAddonRS). Third-party notices are included with the installer.

[Releases and checksums](https://github.com/Maergoth/TextureQuest/releases/latest) · [Technical guide](docs/TECHNICAL.md) · [How the add-on works](docs/GRAPHICS_HOOK.md) · [Contributing to the changelog](docs/CHANGELOG-WORKFLOW.md)
