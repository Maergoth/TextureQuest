# Changelog

This is the canonical history bundled with the installer. Develop entries are
development builds, not announcements of public binary releases. Controlled
checks described here do not establish complete in-game appearance or FPS.

## 1.13.40 — Smaller texture cache

- A typical full cache now uses about 27 GB, down from 51 GB. Pack 1.3.6 and its downloads stay the same.
- Close EQ2 and choose **Update TextureQuest**. After updating the add-on, the launcher compresses existing files locally and checks each one before removing the older copy. You can pause and resume. If you closed the launcher partway through, use **Settings → Repair textures** to finish.
- Textures keep their resolution. Color textures, reflections and the custom Righteousness and Marr maps keep their exact pixels. Some 1K normal and gloss maps use slightly less precision in the added detail.
- The add-on reads compact files in the background. EQ2 can keep displaying the original texture while a replacement loads.

## 1.13.39 — Clean up completed app updates

- Successful app updates now remove their temporary files and previous app copies after the updated launcher confirms startup and the updater exits.
- The launcher also checks for completed updates left beside the app by older versions. It skips unfinished updates, recovery files and folders with unexpected contents.
- Future downloads and staging folders stay inside the portable app folder, separate from your saved data. Graphics, settings and textures are unchanged.

## 1.13.38 — Smoother launcher animation

- The harbor now plays from a silent 60 FPS video bundled with the launcher. Wind moves Lucan's ponytail and Antonia's hair as the fire and water shift.
- Video playback runs independently of setup. The launcher combines repeated progress messages so large updates leave the controls responsive.
- Playback pauses when the launcher loses focus or is minimized. Windows animation effects can still be turned off for a static banner.
- The graphics add-ons, Reflex settings and 1.3.6 texture pack are unchanged.

## 1.13.37 — Frame Gen, shadows and a new launcher

- NVIDIA Reflex with Frame Gen requests low-latency pacing on supported drivers while EQ2 is in the foreground. Frame Gen still starts off.
- The sun shadow filter checks the outer edge of soft shadows to reduce angular patches on the ground.
- The launcher now puts Play EQ2 at the bottom right. The animated Freeport and Qeynos banner pauses while EQ2 runs or the launcher is in the background.
- Includes the local preview's particle shadows for NPCs and 6× particle light default for new profiles. Existing brightness settings and the 1.3.6 texture pack are unchanged.

## 1.13.36 — Launcher and particle shadows (local preview)

- One main button shows the next step, from installation and updates to playing EQ2. Verification, repair and confirmed removal are in Settings.
- The launcher features new harbor artwork. It keeps your game folder, quality settings, texture downloads and progress display.
- Characters lit by particles can cast shadows even where EQ2 draws no lamp pass. Particle light strength now starts at 6× on new profiles. Existing choices are preserved.

## 1.13.35 — Faster particle shadows and texture loading

- Clear moving shadows for groups of particle lights together. Small groups keep the original path. Light limits, shadow resolution and filtering are unchanged.
- Reduce work in ambient occlusion and reuse shader information across repeated draws. The renderer refreshes that information when the game replaces a shader.
- Recognize and prepare packed gloss maps faster during texture loading. The replacement bytes and texture pack are unchanged.
- Low stays textures and material maps only. Keep your existing settings and 1.3.6 texture files. This update changes the graphics add-ons.

## 1.13.34 — Smoother edges, steadier shadows and faster lighting

- **Low** is now textures and material maps only. It keeps native EQ2 lighting, shadows and filtering. Fresh installs and profiles matching the old stock Low settings get the new Low. Switching back to a higher preset restores interface smoothing and surface color preferences.
- Choose **None**, **Spatial** or **Temporal** under **Home → TextureQuest → Advanced → Anti-aliasing**. Low starts with None, Medium and High use Spatial, and Max uses Temporal. The HUD stays sharp.
- Sun shadows use more precise filtering and blend across distance changes. Ambient occlusion now uses the current view when you turn. Nearby moving shadows scale from 512 pixels on Medium to 768 on High and 1024 on Max when memory permits.
- Dense groups of glowing objects and particles share more shadow work. The light limits and brightness controls are unchanged. Switching graphics off and on in the same scene can reuse the lights already found.
- Replacement textures load in the background. The original stays visible until the replacement is ready. Each client can cache up to 1 GiB of verified texture data in system memory.
- Close EQ2 and apply the graphics update in TextureQuest. If your textures are already at 1.3.6, keep your existing files.

## 1.13.33 — See what texture setup is doing

- Follow setup through release checks, texture files, matching EQ2 and final verification. Each stage shows counts and elapsed time when available. Downloads show their own byte progress.
- Opening another launcher on the same portable folder during setup shows the active window’s progress. Pause from the original window. A blocked operation no longer leaves a stale preparing message.
- GitHub downloads use Windows certificate verification. The launcher now distinguishes certificate failures, timeouts, server responses and an occupied cache.
- This launcher update keeps texture pack 1.3.6 and the same graphics add-on.

## 1.13.32 — Ceremonial Tunic of Marr and compressed maps

- The Ceremonial Tunic of Marr and items sharing its design now use three custom 2K maps. These give the scrollwork deeper relief and cleaner highlights. The sharpened Righteousness maps stay in place.
- Texture pack 1.3.6 adds about 11 MB of downloads for a complete 1.3.5 setup. Each of the three files downloads separately.
- The other 15,629 lighting maps stay compressed on disk. The graphics add-on expands them in memory as needed. A full set of texture files takes about 51.25 GB plus metadata.
- Close EQ2 and finish upgrading the graphics add-on. Keep your data folder and choose **Verify / Update textures** to convert your existing 1K maps locally.

## 1.13.31 — Compressed 1K material cache (local preview)

- The launcher stores new 1K maps in individual lossless files. The updated graphics add-on expands a map in memory on first use. The comparison shortcut still uses the original detail levels.
- The 15,632 maps use 23.37 GB on disk. A complete 1.3.5 texture cache uses about 51.2 GB, saving 64.05 GB. Leave additional space for metadata and temporary files. Download sizes are unchanged.
- Already downloaded pack 1.3.5? Close EQ2 and finish upgrading the graphics add-on first. Choose **Verify / Update textures** to convert existing maps in place without downloading them again. Each smaller file is checked before its larger copy is retired.
- Offline tests checked the decoded bytes against the released files. First loads take additional CPU time. In-game performance and appearance remain unverified.

## 1.13.30 — 1K surface detail, gloss and reflections

- Texture pack 1.3.5 adds 5,978 normal maps, 9,579 gloss maps and 75 reflection maps at 1024 × 1024. These use regular upscaling. Righteousness keeps its previously released 2K surface detail.
- The updated graphics add-on uses the original detail levels for the in-game comparison toggle. The launcher rebuilds each map from the new detail and your local game data. Checks on the reconstructed files do not confirm in-game appearance.
- The 62 grouped downloads add 14.95 GB to a complete 1.3.4 installation and can grow the local cache by 87.4 GB. A fresh setup downloads about 32.6 GB and can use about 115.2 GB for textures. The launcher shows the estimated cache size. Leave additional room for temporary files.
- Close EQ2 and choose **Get app update**. After the launcher restarts, select **Verify / Update textures**, then **Finish upgrade** if prompted.

## 1.13.29 — Righteousness armor and Grindhoof

- The Mistmoore Vanguard armor used for Righteousness has sharper raised trim and reflections. The new detail maps are 2048 × 2048 for surface direction and 1024 × 1024 for gloss. Items sharing the same surfaces also receive these changes.
- The Kunark monster rhino has a closer color match across its neck and a restored fold behind its ear.
- Texture pack 1.3.4 adds four downloads totaling 14.16 MB on top of 1.3.3. The launcher rebuilds the armor maps from new detail levels and your original game data.
- Close EQ2, apply the app update, then verify or update textures and finish the upgrade if prompted.

## 1.13.28 — Veeshan’s Peak dirt and paving

- Texture pack 1.3.3 restores the original tones of the rippled dirt and decorative paving while retaining fine surface detail. This reduces the contrast that made the small checker pattern stand out where the two surfaces meet.
- The launcher lets EQ2 use its original dirt blend mask for these Veeshan’s Peak materials. The pack reuses earlier downloads and adds two individual color updates. The app uses the graphics runtime from 1.13.27.
- Select **Get app update**. After the launcher restarts, close EQ2 and select **Verify / Update textures** or **Finish upgrade** if prompted. The floor repair was compared offline at the angle of the reported screenshot.

## 1.13.27 — Smaller texture updates and three repaired textures

- Texture updates now reuse verified downloads from the base pack and fetch missing patch files individually. New installations use the same base and patches to prepare the current pack.
- Texture pack 1.3.2 restores the original pattern of climbing scuffs in Butcherblock Mountains and replaces two Veeshan's Peak floor textures, 001 and 004.
- On an existing installation, choose **Get app update** first. After the launcher restarts, use **Verify / Update textures** or **Finish upgrade** when prompted. The app update preserves your portable data folder. This release uses the graphics runtime from app 1.13.26.

## 1.13.26 — Maximum particle radius by default

- Set fresh particle-light radius to the existing slider maximum, 3.2x, in both the launcher and native renderer. This uses the existing 256-world-unit maximum reach; the radius scale and limits are unchanged.
- Preserve saved radius choices and keep appearance preferences independent of quality presets. Low and Medium still disable particle lights; enabling them on a fresh profile uses the wider default.
- Preserve historical installer settings leases, other lighting controls and texture data 1.3.0.

## 1.13.25 — Feature-based quality presets and wider particle lights

- Max enables all preset-controlled lighting features at full supported budgets. High enables the same features at half those light and shadow counts. Medium disables particle lights; Low also disables character shadows, retaining ambient occlusion, native point-light shadows and 16x anisotropic filtering.
- Particle-off tiers stop particle sampling and particle shadow work, including particle/character interactions. Low also disables object emission. Counts halve at each step; inactive features retain dormant valid limits for manual adjustments.
- Double actual particle illumination reach at every radius setting, including saved settings: 1x now reaches twice as far as in 1.13.24. Keep the slider value, strength, source grouping and near-source shadow exclusion unchanged; the maximum particle reach increases from 128 to 256 world units.
- Keep brightness, radius, softness and other appearance preferences independent of presets. Saved/custom settings survive updates; choose a preset again to apply its new switches. The installer and in-game menu use the same definitions.
- Preserve historical installer settings leases and texture data 1.3.0. The tier ordering follows renderer work removed, not measured FPS guarantees for the named GPU classes.

## 1.13.24 — Particle light radius baseline

- Make particle light radius 1× equal the previous 5× reach. Fresh profiles start at this wider 1× baseline.
- Convert existing saved radii without changing their reach: old 5× becomes 1×, old 1× becomes 0.2×. The displayed range is 0.05×–3.2×, retaining the same physical minimum, maximum and world-distance cap.
- Keep radius independent of Low/Medium/High/Max presets. Preserve saved strength, source movement, shadow behavior and historical installer settings leases.
- Retain the 1.13.23 idle-overhead fixes and texture data 1.3.0. Existing texture preparation is reused; no texture-content or native EQ2 INI changes.

## 1.13.23 — Lower idle hook overhead

- Stop repeated owned-effect searches and depth queries after disabled or absent effects have been reconciled. Reloads, setting changes and technique events invalidate that result; active effects continue to use current handles and depth readiness.
- Skip FPS sampling when Show FPS is off. Keep separate FPS samples for each runtime, and reset the sample window when the counter is shown again.
- Let the bundled ReShade provider skip an otherwise unnecessary GUI frame when the TextureQuest FPS overlay is hidden. Home, other overlays and ReShade's normal GUI triggers remain available. Callback registrations remain stable across toggles.
- Skip renderer device queries, timing and sampler lookups for disabled filtering, and skip diagnostic frame clocks/context queries while no recording or pending transition exists.
- Preserve all texture bytes, mipmaps, filtering quality, lighting/shadow settings and budgets. This removes identified idle work; it does not establish the cause of a reported 10 FPS loss or promise zero ReShade overhead. Texture data remains 1.3.0.

## 1.13.22 — Particle light baseline

- Set particle light strength 1× to the brightness of 0.5× in 1.13.21. Fresh installations start at this gentler 1× baseline.
- Preserve existing brightness when converting saved values: 0.5× becomes 1×, 1× becomes 2×, and zero stays off. The displayed maximum becomes 51.2× with the same physical ceiling. Quality presets continue to preserve this appearance preference.
- Keep object emission, particle radius, shadows, texture data 1.3.0 and native EQ2 settings unchanged.

## 1.13.21 — Particle shadow motion and independent visual preferences

- Publish the finer particle-shadow updates tested locally in 1.13.20. The source and its shadow map now follow smaller movements together, with a bounded extra update budget and conservative caster-list reuse. The local in-game report confirms substantially less snapping; busy scenes and source reassignment remain limitations. The failed shadow crossfade stays removed.
- Make particle light strength **1× equal the former 5×**. Migrate explicit saved values once to preserve their actual brightness, including zero. New installations start at the stronger 1× baseline. The maximum becomes 25.6×, retaining the former physical maximum.
- Make Low/Medium/High/Max own performance features and light/shadow capacities. Selecting a preset now preserves light strength, radius, shadow strength/softness, colour, painted-emission balance, AO tuning and compatibility choices. Those preferences no longer mark a matching performance preset Custom. Sun-softening enable follows the preset while its saved amount is retained.
- Separate fresh-install defaults from preset application. Preserve historical installer settings leases and existing custom values. Keep the same preset budgets, 16x AF, independent Frame Gen/Neural Rendering choices, Home settings shortcut and bundled changelog.
- Restore sun-shadow softness for three captured native shader variants, preserving each variant's filter alignment. Older GPU-shadow support remains intact. Controlled native-shader comparisons pass; this does not claim to fix the separate native tree-shadow instability while moving.
- Keep texture data 1.3.0 and reuse unchanged texture preparation. No texture-content or native EQ2 INI changes.

## 1.13.20 — Local particle-shadow motion candidate (not published)

- Let particle shadows follow smaller movements of the already-smoothed light source. Previously, a shadow map could hold its old position until the source moved 0.1 world units, hiding much of that smoothing and then jumping.
- Add a bounded allowance for finer particle-shadow updates after normal required updates. Reuse conservative particle caster lists while valid to reduce repeated CPU searches. This trades extra shadow rendering for smoother motion; crowded scenes and source reassignment can still step.
- Keep the failed 150 ms shadow fade removed. A controlled software-rendered scene shows smaller shadow-position errors and jumps, but actual EQ2 appearance and GPU cost still need comparison.
- Retain the shared Low/Medium/High/Max presets, 16x anisotropic filtering, existing custom settings and textures 1.3.0. No texture re-download or unchanged DDS/map scan is required.

## 1.13.19 — Lighting quality presets

- Promote the qualified object/particle source observations, independent per-light shadow visibility and conservative receiver-tile lighting work from the local comparison builds. Remove the comparison checkbox. Retain optional surface-light smoothing under Advanced.
- Revert the 150 ms shadow crossfade from 1.13.18 after the in-game result did not improve the reported shadow jumping. Remove its retained-map memory and blending work. Particle grouping and the existing source-position smoothing remain; this release does not claim to eliminate every grouping or shadow-map step.
- Add shared **Low, Medium, High, Max** quality presets to both the installer and the top of the TextureQuest panel. Use the same versioned preset contract for both. Manual changes show Custom; selecting a preset explicitly applies its complete lighting profile without changing Frame Gen or Neural Rendering.
- Budget Low around an RTX 2060, Medium around an RTX 3070, High around an RTX 4080 and Max around an RTX 5090. Max enables the highest supported light/shadow capacities. These are starting points, not measured hardware FPS guarantees; artistic light strength, radius and shadow softness are kept consistent across tiers.
- Keep **Show FPS**, **Frame Gen** and **Quality Presets** at the top. Move individual graphics controls to **Advanced** and diagnostics, captures and performance logging to **Debug**. Remove experimental labels from active controls. Keep anisotropic filtering on at 16x in every preset.
- Preserve textures 1.3.0, portable data, saved custom settings and unchanged texture preparation. Frame Gen and Neural Rendering stay off on a fresh install and remain independent of quality presets. Upscaling and Reflex driver mode remain retired.

## 1.13.18 — Local experimental shadow transitions (not published)

- Rename the existing Advanced comparison checkbox to **Experimental improvements**. It still starts unchecked each launch, preserves saved graphics preferences, and retains the same current/candidate comparison and opt-in CSV logging.
- Blend compatible old/current emissive-shadow endpoints over 150 ms when the same light keeps its owner and shadow-pool slot. Each endpoint pairs its static map with the moving-caster snapshot and source position/metadata actually used. Keep current animated light colour rather than fading old emission colour.
- Require valid same-owner/same-slot history. Ranking or slot turnover remains current-only; missing, partial or incompatible history uses valid current shadowing. Reassignment, invalid history and settings/epoch/zone changes abort the fade. A frozen moving silhouette can briefly trail or double during the 150 ms blend. Retain normal map updates, resolution, filtering and limits; six logical transitions share lazy history pools capped at 84 MiB.
- Add `transition_lights` to comparison CSV, `mean_transition_lights` to summaries and a mean transitioning-lights row in the UI. Retain the 1.13.17 candidate's qualified object/particle source observations and independent visibility. The unchecked path remains current 1.13.16 lighting.
- This is a private comparison candidate. Controlled validation and final renderer provenance are required before packaging; live EQ2 appearance and hardware performance remain to be compared. Texture data remains 1.3.0, with saved settings and unchanged texture preparation reused by the normal updater.

## 1.13.17 — Local lighting comparison candidate (not published)

- Add **Home → TextureQuest → Advanced → Test lighting improvements**. Unchecked retains the current 1.13.16 renderer; checked selects the candidate. Changes commit at frame boundaries and rebuild source caches. The experiment starts off each launch and does not overwrite saved graphics preferences.
- Add opt-in **Record comparison performance (CSV)**, a current/candidate table, and a summary file on stop. Record asynchronous GPU lighting times, game Present intervals, light counts, resolution, settings identity, warm-up and fallback markers. Exclude at least three seconds and 180 frames after switches from summaries. GPU lighting covers list construction, lighting and reconstruction; it excludes emitter measurement and shadow-map rendering.
- For two verified particle vertex profiles, measure source geometry before the native camera-distance size clamp. Preserve native animated material colour, UVs, alpha behavior and light retention. Unsupported profiles keep their existing measurement path.
- For one verified painted-object shader pair, sample complete material triangles using the native material shader and stable source anchors. Preserve alpha discard and source animation while avoiding camera-visible colour averages. Unsupported material modes retain their existing path.
- Give each admitted light its own shadow visibility instead of borrowing it from other lights. Conservatively bound negligible shadow contributions over receiver tiles; small light sets use the exact independent path. Keep shadow resolution and sampling unchanged.
- Controlled native-shader/software Direct3D and CPU checks cover source invariance, contribution bounds, state restoration and logging. They do not establish game FPS or resolve every native source. Shadow-sampling replacements remain research; no Tensor Core runtime is added. Texture data remains 1.3.0.

## 1.13.16 â€” Local lighting candidate (not published)

- Keep object-emission measurements attached to observed world cells. Unknown areas no longer inherit a newly visible colour from a parent or a whole-object average. Combine known energy consistently across lighting hierarchy levels, retain it off screen, and reject older readbacks after a newer result.
- Wait for the emitter's geometry before sampling, avoiding an initial measurement that cannot be placed in the world. A sparse first observation may initialize a local cell; established cells retain their colour until a measurement has enough support. Correct tiny, unambiguous grid-boundary reprojection errors without borrowing colour across unknown areas. Particle animation and the existing retention interval stay unchanged.
- Avoid static shadow submissions to cube faces that a mesh's bounds cannot intersect. Preserve map resolution, filtering, moving-object updates and all light/shadow budgets.
- Reject invalid or unrelated-surface samples during emissive-light reconstruction. Add **Advanced â†’ Smooth emissive lighting (experimental)** as a separately compiled, optional surface-lighting filter. It starts off because it costs extra shader work; texture colour and frame history are not filtered.
- Controlled CPU and software Direct3D checks cover energy conservation, culling and reconstruction. This is a local test candidate: actual EQ2 appearance, the reported camera-motion flicker and hardware FPS still require comparison. Unknown native emitters and partial observations within one world cell remain limitations.

## 1.13.15 â€” Graphics release

- Bring the Develop particle grouping, retained-source, material-normal replay and bounded self-shadow work into the public installer. Texture data remains 1.3.0; no unfinished generations are included.
- Show **Graphical Effects / DLSS (experimental)** in the launcher and clearly explain that **Home** shows or hides settings.
- Default ambient occlusion on. Default frame generation, neural rendering, smooth interface text, point lights, emissive lights, sun lighting and sun shadow softening off. Preserve saved choices and numeric customizations for retained features.
- Remove Upscaling and Reflex driver mode from the controls and active runtime paths. Ignore legacy SR enable requests; retain the binary API layout for compatibility.
- Add **Low, Med, Max** Shadow quality and Light quality presets, including particle shadow/light budgets. Keep custom numeric controls under Advanced and explain the shared shadow-pool limit.
- Version the installer's default-settings leases so old installations can still restore their exact owned settings without adopting the new defaults.
- Sun-direction movement flicker, unsupported material/particle paths and sources the game never submits remain limitations. The latest source-core visual improvement is scene-dependent; no universal appearance or FPS improvement is claimed.

## 1.13.14 â€” Develop graphics candidate

- Add a bounded, particle-only exclusion core to shadow depth sampling. Its radius is `min(0.35, 0.5 Ã— weighted positive-emission centroid RMS)` world units, with smoothed source metadata.
- Keep built light position and exclusion core together across static and moving shadow maps, so each path uses the core that produced the static map.
- This excludes nearby cloud occluders spatially; it does not identify the emitter's owner or apply a global shadow bias. Unrelated geometry inside the small core can also be ignored; blockers outside it remain eligible.
- Pass 1,381 focused CPU checks, a strict native build and 35 controlled hardware checks. Seven other native payloads, texture data 1.3.0 and saved controls are retained. Actual EQ2 appearance and performance still need comparison; this is not a public binary release or a universal self-shadow fix.

## 1.13.13 â€” Develop app update

- Add **What's new** inside the installer, showing this bundled history with the installed app version clearly identified.
- Bundle and pin the same canonical changelog used on GitHub. Require an entry for the app's current version when building the installer.
- Backfill the 1.13.10â€“1.13.12 graphics history and document how developers keep future entries current.
- App-only update: retain the 1.13.12 renderer, all other native payloads and texture data 1.3.0. No new native graphics fix or public binary release is claimed by this entry.

## 1.13.12 â€” Develop graphics update

- Replace centroid-grid particle identities with deterministic world-anchor association and ownership hysteresis, reducing identity changes at grid boundaries.
- Filter the representative light position over time while retaining current RGB energy, exact observed moments and native dark pulses. Commit grouping, history and field state together.
- Preserve the existing two-second hold, one-second fade and service-gap behavior. Shadow maps keep their 0.1-unit movement threshold and normal rebuild scheduler; continuous shadow updates are not claimed.
- Pass a strict native build and 1,271 focused CPU checks. Fixture timings are not game FPS; ambiguous source histories, native culling and costly adversarial cases remain limitations. Seven other native payloads and texture data 1.3.0 are unchanged.

## 1.13.11 â€” Develop graphics update

- Preserve committed particle light and map identities when allocation service is unavailable, while still honoring real zero budgets, fade, expiry, reduced limits, zero strength, Off and scene resets.
- Group nearby particle contributions before selection to reduce duplicated fine-cell lights. The fixed voxel identity rule introduced here is replaced by stable association in 1.13.12.
- Restore weighted T0 material-normal replay for two verified opaque native base shader pairs, retaining smooth basis interpolation. Unknown, alpha-tested and unsupported paths keep geometric fallback.
- Pass focused production CPU checks and a targeted hardware normal-replay case. These checks do not establish every model seam, offscreen effect or FPS; unchanged hardware suites were not replayed. Other seven native payloads and texture data 1.3.0 remain unchanged.

## 1.13.10 â€” Develop graphics update

- Add a dedicated particle character-shadow pool, independent of the nearest 16 native moving-shadow slots. **Advanced â†’ Particle shadow limit** selects up to 128 eligible particle lights when **Character shadows** is enabled.
- Apply the existing shadow strength and softness controls to emissive shadows, preserving the saved legacy softness convention. The native 16 Ã— 512-pixel pool remains; the new 256-pixel banks allocate up to 192 MiB of depth storage.
- Retain previously observed particle cells for two seconds, then fade them for one second, in a bounded 256-entry cache. Held observations do not refresh their timestamps or create unseen sources.
- Temporarily use geometric fallback for base-pass normals instead of unverified replay; 1.13.11 restores the verified normal-mapped base profiles. Targeted hardware/cache checks passed, with live appearance and performance still requiring comparison.

## 1.13.9 â€” private Develop candidate

- Raise particle-light limit to 128, intensity ceiling to 128Ã—, and radius-control ceiling to 16Ã— / 128 world units.
- Keep later fitting particle draws when another draw exceeds bounded capture capacity or has unsupported data. Isolate per-draw failures while retaining global scene/epoch/readback failure guards.
- Correct particle WORLD shadow caster gathering and lookup. Moving character shadow maps retain nearest-16-light coverage; higher particle limits do not expand that coverage.
- Preserve saved controls, texture data 1.3.0 and the other seven native payloads. Focused controlled checks passed; full game appearance and FPS remain unproved. No public tag/release or main update.

## 1.13.8 â€” graphics candidate

- Increase complete particle capture capacity to 512 draws / 32,768 triangles for the captured combat workload. Add independent particle-light strength and radius controls.
- Raise emissive and particle light ceilings to 512 and 64, retaining absent defaults of 64 and 4. Shadow maps above 256 allocate on demand and can add 384 MiB of GPU memory.
- Apply Painted emission kept as a constant share on strictly qualified native world passes, independent of optional emitter measurement and the camera-dependent light mask.
- Increase the supported material-normal draw cache to 512 and allow better material records to replace base records even when full.
- Preserve an original keyboard hook's handled F10 result, addressing the demonstrated redundant Windows menu activation path. Keep Home and existing Alt handling.
- Reconcile the selected Graphical Effects group with all available bundles during normal refresh, including legacy effects-only selections that omitted the DLSS panel.
- Preserve texture data 1.3.0 and the AIO/DLSS native payloads. Actual game behavior, complete beam coverage and FPS remain unproved; see the 1.13.8 handoff. This candidate is not a new public release.

## 1.13.7

- Reuse the committed texture preparation during app and graphics-hook updates when the texture version and preparation identity are unchanged. Avoid rescanning every DDS file during setup, hook activation and cache cleanup.
- Keep full verification for a new texture version and the explicit Verify / Update textures command. Changed saved metadata requests repair before the installed hook is replaced.
- Graphics binaries and texture data remain unchanged from 1.13.6.

## 1.13.6

- Keep frame generation off when its native setting is missing, as well as in the installer defaults. Preserve explicit saved choices.
- Give both shadow-softness controls a 1â€“10 display range while retaining existing native values and appearance until adjusted.
- Restore the upstream material-colour saturation control, with independent demand tracking and the common Original toggle.
- Stop finite distant or oversized particle primitives from cancelling nearby emissive sources in the same sample. Retain strict rejection of malformed or incomplete samples.
- Add Advanced emissive and particle light budgets. Defaults remain 64 and 4; both share the global Shadowed lights pool.
- Correct sun-filter map-edge sampling and invalid reduced-shadow neighbours. Extend bounded frame-capture diagnostics for the remaining sun-direction flicker.
- Continue experimental graphics fixes with source and controlled-test limits documented for the maintainer handoff. Texture data remains 1.3.0.

## 1.13.5

- Measure supported particle materials per triangle and accumulate their light in world space, replacing screen-coverage normalization and transient draw-batch tracking. Preserve animated fire.
- Require current native cascade/caster evidence for the sun-direction correction and fade changes instead of using the abrupt timeout.
- Merge compatible upstream window projection, lamp fade, loading-scene reset and distance-consistent sun filtering fixes.
- Preserve saved controls, native bloom choices, texture/DLSS/Reflex functionality and the normal launcher update flow. Local preview; visual stability and performance still need an in-game check.
- Use the selected graphics defaults for absent settings while retaining existing custom values, legacy off choices and conditional uninstall restoration.

## 1.13.4 â€” private graphics preview

- Combine supported static and painted emissive surfaces with captured spell-particle lighting under one bounded light budget.
- Correct particle sample-expiry and pending-readback timing gaps; fade disappearing sources briefly instead of dropping them immediately.
- Apply compatible upstream transparent/small-caster cache fixes. Preserve the existing private window-shadow path and saved settings.
- Experimental local candidate; complete particle coverage, visual stability and performance remain in-game checks.

## 1.8.0

- Graphics hook is now an add-on for stock ReShade; no modified ReShade or private texture cache.
- Upscaled textures load at creation from the downloaded archives using a published texture map.
- Numpad * comparison keeps working; Original loads stock copies on demand.
- Existing ReShade installs are never changed; the add-on build is used as is, and a standard build stops installation with an explanation.


## 1.7.2 â€” texture catalog 1.2.4

Fae/Arasai body and Qeynos stone-trim corrections, including the paired map. Graphics runtime unchanged. Other released textures preserved.

## 1.7.1

- Fix Graphics hook installation failing with "output must be inside the loader component".
- Keep offline pack preparation inside its owned component; retain separate graphics cache and ownership receipts.
- Add fresh-install integration coverage through the bundled preparer and READY verification.
- Graphics binaries and texture pack unchanged.

## 1.7.0

- Normal game-folder graphics proxy; no external graphics injector or watcher.
- On-demand hotkey switching, configurable Numpad * default.
- Updated installer help, legacy migration and owned-file uninstall.
- Publish modified provider source/build overlay; texture pack unchanged.

## 1.6.0

- Two install choices: Graphics hook or Replace PAK files.
- Remove Dual-load option; new installs use on-demand comparisons.
- Keep an uninstall-only path for old Memory hook installations.

## 1.5.1

- Shorter installer/README help: automatic startup after reboot, normal launches, folder retention and uninstall behavior.
- Wording only; runtime and texture pack unchanged.

## 1.5.0

- Full-pack Graphics hook, now the default, with Original/Upscaled switching.
- Customizable foreground shortcut, default Numpad *.
- Optional bounded Dual-load comparison cache and on-demand mode.
- Three exclusive install modes with updated hover help.
- Texture pack 1.2.3 and all released archive bytes/URLs unchanged.

## 1.3.2

- Overall download/install percentage, bytes and PAK count; current-file status remains visible.
- Includes the fast streamed verification/copy path without per-texture decompression or repeated finished-file scans.
- Texture1.2.0 and all310 existing public VPK identities/URLs remain unchanged.

## 1.1.1

- The installer checks the latest published texture release in the app and before downloads.
- Downloads are saved and reused automatically; no existing texture ZIP is required.
- Installed archives remain writable. After a game patch, rerun the installer.
- Identical prepared packs are reused across installer-only updates without another full archive copy.
- Texture content is unchanged from 1.1.0.

## 1.1.0

- Forty selected textures at a 4K longest edge, including the Leviathan body and related creatures, dragons, armor and stretched terrain. Rectangular proportions are preserved.
- Complete updated PAKs retain all other textures and existing character repairs.
- The new installer reuses verified unchanged archives and downloads the required update. Fresh installations obtain the existing base automatically.
- Sideload is displayed as unavailable while a compatible texture-injection backend is investigated.

See the latest GitHub release for the available installer.

## 1.0.0

Initial complete TextureQuest release for EverQuest II Origins.

- 23,277 upscaled textures across 310 complete replacement archives.
- Resolution selected at 1K or 2K, with rectangular texture proportions retained.
- Pattern-artifact correction, selected terrain edge/broad-color work, and additional color/overlay coverage.
- Approved human/Erudite seam, vampire, Nightblood and Ratonga eye-socket v2 repairs.
- One +15% contrast and +15% saturation finish.
- Verified source DDS formats, alpha/mips and protected stock entries in the build pipeline.
- Original PNG generations preserved during pack-only finishing.

Known limitations are described in the README. This release does not claim every seam, appearance or in-game artifact is fixed.
