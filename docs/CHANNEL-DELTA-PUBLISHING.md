# Publishing individual texture updates

The offline publisher builds a cumulative patch against an immutable, full channel release. Each new RGB payload gets one ZIP. Each published mapping identifies a texture by archive, member, original content and selected DDS hash. The launcher keeps original alpha, DDS headers and exporter tails local.

## Grouped material pass in 1.3.5

The approved 1K pass is a one-time exception to individual transport. Launcher 1.13.30 recognizes 62 material ZIPs. Each map still has an individual content digest, source identity and reconstructed DDS digest. To reproduce the pass over 1.3.4, supply the reviewed list to `--changes`, plus `--material-root` for its working files, `--material-aliases` for identical-source names, `--material-staging` on the output volume and `--minimum-app 1.13.30`. Only additional mip levels travel in the ZIPs. The launcher retains the original levels and reconstructs palette controls locally.

For subsequent individual color repairs, omit the material flags and retain the current minimum app version or higher. The tool carries the material selection forward at the original URLs. A client missing part of a group downloads that group once and assembles only the missing objects. A complete group requires no download.

## Inputs

### Individual Marr replacements in 1.3.6

Use the three reviewed 2K DDS targets, the previous selected 1K digests and `--minimum-app 1.13.32`. Omit the material staging flags. The normal, gloss and signed reflection maps each receive their own ZIP. The builder validates the original grouped selection, retains its ZIP membership and replaces only the three active recipes. The original game levels, control pixels and trailers are reconstructed locally. The assembly check must match each approved DDS byte for byte. Future releases can carry these overrides forward or use `revert_to_base` to select the original 1K maps again.

Use the repository’s Python build environment, including the CPU codec and its dependencies. Obtain the previous published `channel-source.json` and its SHA-256 from the official release asset metadata. Keep a verified local copy of the full base `channel-index.json`. For a sparse predecessor, also obtain its small `channel-index.json`.

List only textures whose selection is changing. Use the same archive and member strings as the full index. Relative DDS paths resolve against the changes file. The previous hash identifies the currently active selection, which may already be an override. The target hash identifies the approved DDS.

```json
[
  {
    "owner": "zone.vpk",
    "member": "cooked/zones/sourceimages/stone.dds",
    "previous_object_sha256": "<current selected DDS SHA-256>",
    "dds_path": "approved/stone.dds",
    "dds_sha256": "<approved DDS SHA-256>"
  }
]
```

To restore the full base’s selected replacement, supply the same `owner`, `member` and `previous_object_sha256` with `"revert_to_base": true` and omit both DDS fields.

## Build

### Indexed armor materials

Launcher 1.13.29 also supports the two approved Mistmoore Vanguard PF64 maps. Use the expanded BGRA DDS as the target. For a first addition, use a JSON null for `previous_object_sha256` and pass `--minimum-app 1.13.29`. Future changes use the selected DDS digest. Unchanged material files keep their prior URLs. Revert with the same member and current digest using `revert_to_base`.

The material profiles pin the source name, digest, layout and role. The publisher sends only the two new levels of BGR normal data or a single gloss channel. Original normal control pixels, alpha, source mips and exporter tails come from local game data. The graphics map matches the expanded BGRA upload. The add-on also handles the equivalent four-bit gloss upload, preserves the client’s subresource count and reads the native levels for the original view. The map only replaces an exact upload match.

Before approving another material, check every consumer and the compositor exclusions. A matching file format alone does not establish an appropriate role. Run the normal channel tests and the material self-check with the prepared map and both locally assembled targets.

From the repository root, run the following command with the paths, digest and version for the release.

```text
python tools/build_channel_delta.py --source previous/channel-source.json --source-sha256 <digest> --base-index base/channel-index.json --previous-delta previous/channel-index.json --paks <local-original-PAK-folder> --changes changes.json --version <new-version> --output <new-publication-directory>
```

Omit `--previous-delta` for the first patch after a full release. If a correction was reverted several releases ago and is being reintroduced, `--reuse-release <older-source-json> <source-sha256> <older-delta-index>` lets the publisher reuse its original ZIP. The option can be repeated. The default minimum launcher is 1.13.27.

The publisher verifies the predecessor, checks the selected source/member and approved DDS, extracts generated RGB, and requires the shipping assembler to reconstruct the exact target from the local game source. It validates the effective catalog using the launcher’s resolver before committing the output directory. A fully unchanged proposal produces no release.

## Publish

Create a new data release under the requested version tag. Upload only the contents of the new publication directory. It contains `channel-source.json`, the compact cumulative `channel-index.json`, `SHA256SUMS.txt`, and one content-addressed ZIP per previously unavailable payload. A metadata-only revert can have zero ZIPs. The patch keeps earlier active ZIPs at their original URLs, including changes from releases a player skipped.

Verify all draft asset names, sizes and SHA-256 values against the local output before publication. When raising the minimum app version, publish the compatible launcher first. Retain the full base and referenced patch releases so clean installs can retrieve every active file. Confirm the newly published release with the normal launcher for both a complete cache and a clean installation.
