# TextureQuest 1.13.26 — Meaningful lighting presets and wider particle lights

This release brings the locally verified 1.13.24–1.13.26 changes to the public installer.

| Preset | Light and shadow budgets | Particle lights | Character shadows |
| --- | --- | --- | --- |
| Max | Full supported limits | On | On |
| High | Half Max | On | On |
| Medium | Quarter Max | Off | On |
| Low | Eighth Max | Off | Off |

Low also disables object emission. Ambient occlusion, point-light shadows and 16x anisotropic filtering remain enabled across tiers. High and Max enable the same preset-controlled lighting features. Disabled particle lighting stops its capture/readback and shadow work, including particle/character interactions; count reductions alone did not stop sampling.

**Particle-light reach is wider.** 1.13.24 normalized the radius display so old 5x became 1x without changing reach. 1.13.25 then deliberately doubled physical reach at each setting, including saved settings. Fresh profiles in 1.13.26 default to the existing maximum **3.2x**, reaching up to 256 world units. Existing saved radius choices remain intact; intensity, source grouping and the small near-source shadow exclusion are unchanged.

The launcher and in-game menu share the same presets. **After updating, select Low or Medium again to apply their revised switches**: updates preserve saved/custom controls, and an older tier can display Custom until reselected. Light strength, radius, colour and softness remain independent of preset choice. Frame Gen and Neural Rendering remain separate and start off on fresh profiles.

Press **Home** to show or hide settings, then select **TextureQuest**. The installer's **What's new** displays the bundled changelog.

Texture data remains **1.3.0**. This is an app/hook update using the same installer already verified locally; existing texture preparation is reused. Native EQ2 INIs and the portable data folder are preserved.

Strict renderer builds, focused native/default/installer-compatibility checks, independent review, packaged UI verification and normal local installation passed. Hardware-class labels are starting points, not measured FPS guarantees. Larger particle reach can increase work in dense scenes.

[Full changelog](https://github.com/Maergoth/TextureQuest/blob/main/CHANGELOG.md) · [Graphics and preset guide](https://github.com/Maergoth/TextureQuest/blob/main/docs/GRAPHICS_FEATURES.md)
