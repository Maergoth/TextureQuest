# Graphical Effects / DLSS

Select **Graphical Effects / DLSS**, choose a **Quality Presets** setting, close EQ2
and click **Apply changes** in the launcher. The quality dropdown also works for
an existing installed hook without rebuilding textures. Launch normally.
**Press Home to show or hide settings**, then choose **TextureQuest**. Opening Home
does not pause processing.

The main panel contains **Show FPS**, **Frame Gen** and **Quality Presets**. Individual
controls are in **Advanced**. Captures, diagnostic views, statistics and performance
logging are in **Debug**. The active controls no longer carry experimental labels;
remaining implementation limits are documented here.

The component integrates [Sichii's EQ2 Graphics](https://github.com/Sichii/Eq2GraphicsAddonRS)
into EQ2's world passes before the HUD. Textures remain required.

## Quality presets

The installer and in-game panel consume the same versioned preset definition.
**Low** is the new-install default. Updating an exact match for the previous stock Low also selects the new Low. Custom settings are kept. Presets own performance features and capacities;
manual changes to those controls show **Custom** when none matches. Brightness,
radius, softness, colour and other appearance preferences are independent and
survive preset selection. Changing those does not change the preset label.

| Preset | Hardware starting point | Shared shadow maps | Emissive lights | Particle lights | Particle character shadows | Anti-aliasing |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Low | Textures only | Off | Off | Off | Off | None |
| Medium | RTX 3070 | 128 | 128 | Off | Off | Spatial |
| High | RTX 4080 | 256 | 256 | 64 | 64 | Spatial |
| Max | RTX 5090 | 512 | 512 | 128 | 128 | Temporal |

Open **Home → TextureQuest → Advanced → Anti-aliasing**. Select one mode at a time.
**None** skips scene AA. **Spatial** smooths edges in the current frame.
**Temporal** uses depth to align recent detail at a distance. It falls back to the
current frame for near objects and where previous samples are unreliable. The
interface is drawn after this step. Temporal uses about 60 MiB of extra video
memory per client at 3840 × 2054. Switching away from it releases that history.

On upgrade, a saved preset inherits its new default. An unmatched custom lighting
profile starts with Spatial, or None when all world effects are off. You can pick
another mode at any time. Applying a preset also selects its AA mode.

| Feature | Low | Medium | High | Max |
| --- | --- | --- | --- | --- |
| Anisotropic filtering | Native | 16x | 16x | 16x |
| Ambient occlusion | Off | On | On | On |
| Point-light shadows | Off | On | On | On |
| Character shadows | Off | On | On | On |
| Particle emission | Off | Off | On | On |
| Object emission | Off | On | On | On |
| Surface-light smoothing | Off | Off | On | On |
| Sun lighting / shadow softening | Off | Off | On | On |
| Rebuild lamp lighting / corrective sun direction | Preserve | Preserve | Preserve | Preserve |
| Smooth interface text | Off | Preserve | Preserve | Preserve |

**Low** leaves texture and material map replacements active. It runs no TextureQuest
lighting, shadow, surface colour, filtering or scene AA effects. Picking Low pauses
interface smoothing and surface saturation. Choosing a higher preset restores
the saved values. Separate frame generation and neural rendering controls are unchanged.

**Medium** adds object lighting and nearby moving shadows. It skips particle
measurement and readback, particle shadows and sun processing. **High** adds
these effects, smooths surface lighting and increases the moving shadow resolution.
**Max** doubles High's lighting limits, increases moving shadow resolution again
and uses temporal AA. The tiers preserve brightness, radius, shadow strength and
softness preferences. Sun softening remembers its magnitude when disabled.

Particle light strength defaults to **6×**. Existing settings keep their saved
brightness, including zero. A strength of 1× equals 0.5× in 1.13.21 (2.5× in
the original units). The maximum is 51.2×. Object light strength is unchanged.

Since 1.13.25, particle radius has twice the physical reach of 1.13.24 at the same
slider value. Radius 1× reaches 80 world units instead of 40, with a maximum of
256 instead of 128. Existing values and the displayed 0.05×–3.2× range remain
unchanged. This expands illumination and shadow-caster coverage, not the small
near-source exclusion radius; it may add work in crowded scenes. Presets preserve
the chosen radius, and Medium/Low skip particle lighting entirely.

Starting with 1.13.26, fresh profiles default to the existing slider maximum,
**3.2x** (256 world units). Existing saved radii remain unchanged. Selecting High
or Max enables particle lighting without resetting a previously chosen radius.

The shared shadow-map pool includes native and inferred lights; native lamps take
priority. An emissive light is eligible only while a suitable shared slot exists.
Consequently the displayed capacities are ceilings, not guaranteed simultaneous
counts. Particle moving shadows additionally consume their own pool.
| Preset | Moving shadow face | Static and moving point-light maps per client |
| --- | ---: | ---: |
| Low | Off | 0 MiB |
| Medium | 512 px | 864 MiB |
| High | 768 px | 1,176 MiB |
| Max | 1,024 px | 1,344–1,728 MiB |

These are the main point-light maps alone. Max allocates the last 384 MiB only
when needed. The game, textures, screen buffers, particle shadows and other effects
use additional memory. When memory is tight, the renderer can keep a smaller pool.
A lower shared light budget also lowers moving shadow resolution in Custom mode.

Frame Gen and Neural Rendering are independent. They start off on a new install;
applying any lighting preset leaves their current choices unchanged. Presets also
leave Show FPS and diagnostic recording untouched.

## Lighting behavior and limits

**Point-light shadows** preserves native lamp lighting. **Character shadows**
includes supported point and projected window lights, with a separate particle
character-shadow pool up to 128. **Emissive lights** requires Point-light shadows;
its **Particles** and **Objects** choices can be selected separately. Debug reports
observed emitters and draws rather than assuming every effect is supported.

Previously seen particle sources remain for two seconds, then fade for one second.
The cache cannot discover sources the game never submits. Persistent groups and
smoothed positions reduce source changes, but ambiguous groups can still move or
change shadow admission. The 150 ms shadow crossfade from local 1.13.18 has been
removed after visual testing. Finer particle-map updates now follow smaller
source movements, with conservative caster-list reuse. This trades bounded extra
map rendering for smoother motion; it does not promise perfectly continuous shadows. A small bounded source core reduces near-source self-occlusion spatially.
It does not identify the emitter's owner; unrelated geometry inside the small core
can also be ignored.

The promoted qualified source observations preserve animated material colour and
alpha, while reducing camera-dependent measurements for the supported profiles.
Unsupported profiles retain their previous path. Each admitted light now uses its
own shadow visibility. Conservative receiver tiles skip negligible contributions;
this correct visibility can cost more than the old shared-visibility shortcuts in
dense scenes. Static shadow-face culling avoids geometry that cannot affect a face.
These changes do not imply a universal speedup.

**Smooth emissive lighting** filters the reconstructed lighting contribution near
valid related surfaces; it does not blur texture colour or use frame history.
It costs extra sampling work and remains individually adjustable in Advanced.
Supported opaque shader pairs replay material normals. Unknown paths retain
geometric fallback, so not every model seam or faceted surface is fixed.

Visible NPCs with supported opaque models can cast particle shadows even when
EQ2 draws no lamp pass. The soft sun shadow filter checks both the centre and
perimeter of its sample area to reduce angular patches on the ground.

Sun lighting and shadow softening are separate from the corrective sun-direction
override. The latter has unresolved movement flicker and starts off on fresh
profiles. **Rebuild lamp lighting** changes falloff/brightness and also starts off.
Presets preserve these compatibility choices.
Keep native lighting, material shaders and GPU shadows enabled. Native EQ2 INIs
and the game's bloom setting remain unchanged.

## Optional DLSS processing and diagnostics

**Frame Gen** offers 2x / 3x / 4x on supported hardware. **Neural Rendering** in
Advanced has model presets and pass controls. Explicit saved opt-ins survive
updates. Motion is estimated; more neural passes cost GPU time. A game cap near
60 FPS can help pacing. These features do not reduce work EQ2 already rendered.

**Advanced → NVIDIA Reflex with Frame Gen** is checked by default. It requests
low-latency pacing on supported NVIDIA drivers once per real game frame while
Frame Gen is active. It pauses in Original mode, when EQ2 loses focus or when
Frame Gen stalls. It does not enable Boost, set a frame cap or change the driver
profile. EQ2 supplies no input or simulation markers to this add-on.

**Requested** means the driver has yet to confirm pacing. **Active** means it
confirmed low-latency mode and game sleep. **Managed externally** leaves an
existing pacing configuration alone. **Unavailable** means the required driver
support is missing. These states do not measure input latency.

**Show FPS** reports rendered Game frames and accepted compositor Output frames,
including generated frames. Output is not measured monitor scanout. Output hides
when processing is off and can show zero during a genuine stall or initialization;
a guessed multiplied rate is never substituted.

Debug performance recording is opt-in and saves CSV/summary files under
`EQ2Graphics-captures/lighting-performance` beside the game. GPU lighting timing covers light-list
construction, lighting and reconstruction, excluding source observations and map
rendering. Game Present intervals include broader work and frame caps. Compare
like scenes, resolutions, active light counts and settings, allowing warm-up.
These records alone do not establish visual quality or a hardware speedup.

Extra AIO hotkeys and window/input virtualization remain disabled. The bundled
provider retains the later F10/menu fix; EQ2's own F10 UI toggle remains.

## Switching off and updating

**Numpad \*** or your shortcut switches textures and selected graphics off/on
without losing choices. Original bypasses processing; submitted GPU work finishes
normally. Model allocations may remain in memory.

Choose Low for texture and map replacements alone. Other ReShade effects and
add-ons may still require depth. Some hook overhead remains.

The normal updater preserves portable data and unchanged texture preparation.
The [changelog](../CHANGELOG.md) is bundled in **What's new**. Developer preset
maintenance and release qualification are described in the [1.13.19 handoff](GRAPHICS-1.13.19-HANDOFF.md).

Redistribution permission for Sichii's renderer was confirmed by the maintainer;
dependency licenses and upstream notices are included separately. This does not
claim a new upstream open-source license. Historical graphics handoffs document
earlier local experiments and their validation limits.
