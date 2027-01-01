# Original EQ2 and TextureQuest, up close

## In game · Spaulders of Righteousness

Follow the curved ridges across the shoulders, then look at the engraved trim and the raised pattern on the breastplate. Select either screenshot to see it at full resolution.

| Original EQ2 | TextureQuest |
| :---: | :---: |
| [![Original EQ2 armor with stepped ridges on the silver shoulder plates](images/righteousness-original.png)](https://raw.githubusercontent.com/Maergoth/TextureQuest/main/docs/images/righteousness-original.png) | [![TextureQuest armor with smooth, sharply defined ridges and detailed silver trim](images/righteousness-texturequest.png)](https://raw.githubusercontent.com/Maergoth/TextureQuest/main/docs/images/righteousness-texturequest.png) |

## 3D previews

The comparisons below use the same camera, lighting and original game geometry on both sides. **Original stock** shows the native textures, often 512 × 512. **TextureQuest** shows the textures from the released pack. Select any image for a closer look.

Lighting and poses approximate what you see in game. Sharper textures can reveal existing seams and repeating patterns.

### Armor

Faydark plate armor on its complete original chest mesh, with embossed metal, scrollwork and fitted trim. Both source tint masks use neutral customization.

![Original stock and TextureQuest Faydark ornate plate armor, side by side](images/armor-faydark-plate.png)

### Weapons and shields

Qeynos Guard, viewed from the front: shield body, gem and rune material are all included. Both tint masks use neutral customization; the two scrolling rune layers share the same frozen instant.

![Original stock and TextureQuest Qeynos Guard shield, side by side](images/shield-qeynos-guard.png)

Dragon Sharp blade on its complete original weapon mesh, with its color, bump and specular inputs.

![Original stock and TextureQuest Dragon Sharp weapon, side by side](images/weapon-dragon-sharp.png)

### Monsters

The Leviathan, with the complete original 5,054-triangle body mesh and unchanged bump and specular maps on both sides. The close-up shows the mouth, teeth and scales. Left: native 1024 × 1024 color texture. Right: the actual 4096 × 4096 DDS texture from the released 1.1 pack, with its color finish and compression.

![Original 1K and TextureQuest 1.1 4K Leviathan, side by side](images/monster-leviathan-main-4k.png)

[Leviathan comparison provenance](leviathan-4k-provenance.json) records the released DDS, source, complete geometry, shared camera and exact browser export.

Hell Boar, with both original head and body materials. The camera focuses on the face and upper body; all original geometry remains in the scene.

![Original stock and TextureQuest Hell Boar, side by side](images/monster-hell-boar.png)

Flesh Golem, including both the head/chest and arms/legs material groups. The close framing emphasizes skin and facial detail.

![Original stock and TextureQuest Flesh golem, side by side](images/monster-flesh-golem.png)

### Player faces

Dark Elf, with the complete original female model and its separate eye and mouth material. Left: native 512-square skin and 256-square eye/mouth artwork. Right: the exact released 1024-square DDS textures. The close-up uses the same pose, customization, camera and lighting on both sides.

![Original stock and released TextureQuest Dark Elf face, side by side](images/face-dark-elf.png)

[Face comparison provenance](face-comparison-provenance.json) records native sources, released DDS identities, complete geometry, the shared camera and exact browser export.

### Architecture and signage

Bakery artwork on the complete original easel assembly, including the sign, canvas backing and iron stand.

![Original stock and TextureQuest Bakery sign and easel, side by side](images/signage-bakery.png)

Freeport wooden door, with original wood grain, iron braces and rivets, plus the protected bump and specular maps.

![Original stock and TextureQuest Freeport wooden door, side by side](images/wooden-door.png)

### Terrain

Darklight Woods grass on a contiguous patch of its actual terrain mesh. The base texture and terrain overlay use their original separate UV sets. This is a close-up patch, not a recreation of the whole zone.

![Original stock and TextureQuest Darklight Woods layered terrain, side by side](images/terrain-darklight.png)

## How the 3D previews were made

Examples were decoded from the released DDS files, including the pack's color finish and compression. The previews apply no extra color correction. Original geometry, UV coordinates, cameras and lighting are shared. Proven color layers, tint masks and protected surface maps are included; scrolling layers use a shared frozen instant. Exact game lighting, animation, particles and supplied mip chains are not reproduced.

[Image and source provenance](gallery-provenance.json) records the exact release checksum, sampled source identities, materials, cameras and exported image hashes. Only the needed retained samples were decoded; no second full collection of stock textures was created.
