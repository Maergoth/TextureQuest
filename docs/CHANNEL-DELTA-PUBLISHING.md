# Publishing individual texture updates

The offline publisher builds a cumulative patch against an immutable, full channel release. Each new RGB payload gets one ZIP. Each published mapping identifies a texture by archive, member, original content and selected DDS hash. The launcher keeps original alpha, DDS headers and exporter tails local.

## Inputs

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

From the repository root, run the following command with the paths, digest and version for the release.

```text
python tools/build_channel_delta.py --source previous/channel-source.json --source-sha256 <digest> --base-index base/channel-index.json --previous-delta previous/channel-index.json --paks <local-original-PAK-folder> --changes changes.json --version <new-version> --output <new-publication-directory>
```

Omit `--previous-delta` for the first patch after a full release. If a correction was reverted several releases ago and is being reintroduced, `--reuse-release <older-source-json> <source-sha256> <older-delta-index>` lets the publisher reuse its original ZIP. The option can be repeated. The default minimum launcher is 1.13.27.

The publisher verifies the predecessor, checks the selected source/member and approved DDS, extracts generated RGB, and requires the shipping assembler to reconstruct the exact target from the local game source. It validates the effective catalog using the launcher’s resolver before committing the output directory. A fully unchanged proposal produces no release.

## Publish

Create a new data release under the requested version tag. Upload only the contents of the new publication directory. It contains `channel-source.json`, the compact cumulative `channel-index.json`, `SHA256SUMS.txt`, and one content-addressed ZIP per previously unavailable payload. A metadata-only revert can have zero ZIPs. The patch keeps earlier active ZIPs at their original URLs, including changes from releases a player skipped.

Verify all draft asset names, sizes and SHA-256 values against the local output before publication. When raising the minimum app version, publish the compatible launcher first. Retain the full base and referenced patch releases so clean installs can retrieve every active file. Confirm the newly published release with the normal launcher for both a complete cache and a clean installation.
