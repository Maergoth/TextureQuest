"""Build the public Windows portable app with PyInstaller (no game access).

Use Python from an isolated environment with src/texture_swapper/requirements-build.txt.
All outputs and caches stay under this checkout's ignored build/ and dist/ folders.
"""
from __future__ import annotations
import hashlib
import argparse
import importlib.metadata
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
BUILD = ROOT / "build"
DEST = ROOT / "dist"
NAME = "TextureQuest"
BANNER = Path("assets/texturequest-banner.png")
MOVIE = BANNER.with_suffix(".mp4")
COMPACT = Path("assets/compact-v1.bin")
sys.path.insert(0, str(SRC))
from texturequest_version import APP_VERSION
VERSION = APP_VERSION


def version_metadata(app_version, manifest, manifest_hash):
    from texturequest_latest import version_number
    from texturequest_version_check import texture_version
    version_number(app_version)
    if not isinstance(manifest_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", manifest_hash):
        raise ValueError("Invalid build manifest pin")
    return {"schema": "texturequest-version-v1", "app_version": app_version,
            "texture_version": texture_version(manifest), "manifest_version": manifest["version"],
            "manifest_sha256": manifest_hash,
            "installer_name": f"TextureQuest-Installer-{app_version}-windows-x64.zip"}


def build_pin(app_version, manifest, manifest_hash, changelog_hash=None):
    metadata = version_metadata(app_version, manifest, manifest_hash)
    pin = (f'MANIFEST_SHA256 = "{manifest_hash}"\nAPP_VERSION = "{metadata["app_version"]}"\n'
           f'TEXTURE_VERSION = "{metadata["texture_version"]}"\nVERSION = APP_VERSION\n')
    if changelog_hash is not None:
        if not re.fullmatch(r"[0-9a-f]{64}", changelog_hash):
            raise ValueError("Invalid changelog build pin")
        pin += f'CHANGELOG_SHA256 = "{changelog_hash}"\n'
    return pin


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stage_changelog(source, destination, app_version):
    from texturequest_changelog import validate_changelog
    raw = source.read_bytes()
    validate_changelog(raw, app_version)
    destination.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def stage_banner(stage, source_hashes, asset=BANNER):
    """Keep the launcher's relative asset path in both source and frozen builds."""
    source = SRC / asset
    target = stage / asset
    source_hashes[source.relative_to(ROOT).as_posix()] = sha(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    return str(target) + ":" + BANNER.parent.as_posix()


def graphics_runtime_pins(manager, graphics, runtime_dir):
    """Admit every separate profile before staging its exact payload files."""
    rows = list(graphics["files"])
    if graphics.get("dlss") is not None:
        rows += manager._dlss_profile(graphics, full=True)["files"]
    if graphics.get("renderer") is not None:
        # The renderer verifier always performs a fresh full file hash.
        rows += manager._renderer_profile(graphics)["files"]
    return {"RUNTIME.json": sha(runtime_dir / "RUNTIME.json"),
            **{row["name"]: row["sha256"] for row in rows}}


def main():
    global BUILD, DEST
    parser = argparse.ArgumentParser(description="Build a manifest-pinned TextureQuest installer")
    parser.add_argument("--manifest", type=Path, default=SRC / "release-manifest.json")
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--version", default=VERSION)
    parser.add_argument("--loader-runtime-dir", type=Path,
                        help="Explicit reviewed descriptor + sideload payload directory (otherwise loader unavailable)")
    parser.add_argument("--graphics-runtime-dir", type=Path,
                        help="Explicit verified TextureQuest add-on and ReShade runtime directory")
    args = parser.parse_args()
    output_root = ROOT
    if args.output_root:
        output = args.output_root.resolve()
        output_root = output
        BUILD, DEST = output / "build", output / "dist"
    if (DEST / NAME / "data").exists():
        raise RuntimeError("Preserve portable user data before rebuilding this output")
    for path in (DEST, BUILD, BUILD / "tmp", BUILD / "pyinstaller-cache"):
        path.mkdir(parents=True, exist_ok=True)
    manifest = args.manifest.resolve()
    sys.path.insert(0, str(SRC))
    from texturequest_release import load_manifest
    release = load_manifest(manifest)
    metadata = version_metadata(args.version, release, sha(manifest))
    loader = None
    if args.loader_runtime_dir:
        raise ValueError('Graphics-only builds no longer bundle the old PAK/Memory hook runtime. Omit --loader-runtime-dir.')
    graphics = None
    if args.graphics_runtime_dir:
        from texturequest_graphics import GraphicsManager
        graphics_manager = GraphicsManager(BUILD / "unused-state", runtime_dir=args.graphics_runtime_dir)
        graphics = graphics_manager._runtime()
        if graphics is None:
            raise ValueError("Missing graphics runtime descriptor")
        graphics_pins = graphics_runtime_pins(graphics_manager, graphics, args.graphics_runtime_dir)
        resources_graphics = BUILD / "graphics-runtime"
        if resources_graphics.exists():
            raise RuntimeError("Preserve previous graphics build resources")
        for name in graphics_pins:
            (resources_graphics / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(args.graphics_runtime_dir / name, resources_graphics / name)
    stage = BUILD / "source"
    (stage / "texture_swapper").mkdir(parents=True, exist_ok=True)
    sources = sorted([*SRC.glob("*.py"), SRC / "texture_swapper/core.py", SRC / "texture_swapper/__init__.py",
                      SRC / "texture_swapper/requirements-build.txt"])
    source_hashes = {p.relative_to(ROOT).as_posix(): sha(p) for p in sources}
    manifest_hash = sha(manifest)
    for source in sources:
        shutil.copy2(source, stage / source.relative_to(SRC))
    for source in (ROOT / "build_installer.py", ROOT / "INSTALLER.txt"):
        source_hashes[source.relative_to(ROOT).as_posix()] = sha(source)
    bundled_manifest = stage / "release-manifest.json"
    shutil.copy2(manifest, bundled_manifest)
    bundled_changelog = stage / "CHANGELOG.md"
    changelog_hash = stage_changelog(ROOT / "CHANGELOG.md", bundled_changelog, args.version)
    source_hashes["CHANGELOG.md"] = changelog_hash
    (stage / "texturequest_build_pin.py").write_text(
        build_pin(args.version, release, manifest_hash, changelog_hash), encoding="utf-8")
    env = dict(os.environ, TEMP=str(BUILD / "tmp"), TMP=str(BUILD / "tmp"),
               PYINSTALLER_CONFIG_DIR=str(BUILD / "pyinstaller-cache"),
               PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1")
    command = [sys.executable, "-B", "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed", "--noupx",
               "--name", NAME, "--paths", str(stage), "--distpath", str(DEST), "--workpath", str(BUILD / "pyinstaller"),
               "--specpath", str(BUILD), "--add-data", str(bundled_manifest) + ":.",
               "--add-data", str(bundled_changelog) + ":.",
               "--add-data", stage_banner(stage, source_hashes),
               "--add-data", stage_banner(stage, source_hashes, MOVIE),
               "--add-data", stage_banner(stage, source_hashes, COMPACT),
               "--hidden-import", "zstandard.backend_c"]
    if importlib.metadata.version("zstandard") != "0.25.0":
        raise ValueError("Unexpected compact texture codec version")
    if loader is not None:
        resources = BUILD / "loader-resources"
        # A build never mutates the admitted native input tree.
        resources.mkdir(parents=True, exist_ok=True)
        descriptor = resources / "texturequest-sideload-runtime.json"
        shutil.copy2(loader["descriptor"]["path"], descriptor)
        payload = resources / "sideload"
        if payload.exists():
            raise RuntimeError("Preserve the previous staged loader payload; use a fresh output root")
        shutil.copytree(loader["payload_root"], payload)
        staged_loader = admit_portable_payload(resources)
        if staged_loader["spec"] != loader["spec"] or sha(descriptor) != loader["descriptor"]["sha256"]:
            raise RuntimeError("Loader resources changed while staging")
        command += ["--add-data", str(descriptor) + ":.", "--add-data", str(payload) + ":sideload",
                    "--hidden-import", "dataclasses", "--hidden-import", "zlib"]
    for name in ("torch", "transformers", "diffusers", "scipy", "matplotlib", "pandas", "nightly", "nightly_fast", "texture_swapper.app", "texture_swapper.explorer", "texture_swapper.self_check"):
        command += ["--exclude-module", name]
    if graphics:
        command += ["--add-data", str(resources_graphics) + ":graphics-runtime"]
    cpu_codec = ROOT / 'cpu-codec'
    codec_doc = json.loads((cpu_codec / 'CODEC.json').read_text(encoding='utf-8'))
    if sha(cpu_codec / 'texconv.exe') != codec_doc['texconv_sha256']:
        raise ValueError('Local CPU codec differs from its reviewed reference')
    for name, expected in codec_doc['dependencies'].items():
        if importlib.metadata.version(name) != expected:
            raise ValueError('CPU reconstruction dependency differs: ' + name)
    for name in ('texconv.exe', 'CODEC.json', 'DirectXTex-LICENSE.txt'):
        source_hashes['cpu-codec/' + name] = sha(cpu_codec / name)
    command += ['--add-data', str(cpu_codec) + ':cpu-codec']
    shared_choices = ROOT / 'src' / 'shared-texture-choices.json'
    shutil.copy2(shared_choices, stage / shared_choices.name)
    source_hashes['src/shared-texture-choices.json'] = sha(shared_choices)
    command += ['--add-data', str(stage / shared_choices.name) + ':.', '--hidden-import', 'xxhash']
    subprocess.run([sys.executable, '-B', str(ROOT / 'tools/generate_quality_presets.py'), '--check'], check=True)
    quality_presets = SRC / 'quality-presets.json'
    shutil.copy2(quality_presets, stage / quality_presets.name)
    source_hashes['src/quality-presets.json'] = sha(quality_presets)
    source_hashes['tools/generate_quality_presets.py'] = sha(ROOT / 'tools/generate_quality_presets.py')
    source_hashes['graphics-renderer/quality_presets.hpp'] = sha(ROOT / 'graphics-renderer/quality_presets.hpp')
    command += ['--add-data', str(stage / quality_presets.name) + ':.']
    command += [str(stage / "texturequest_app.py")]
    subprocess.run(command, cwd=ROOT, env=env, check=True)
    if (sha(manifest) != manifest_hash or sha(bundled_manifest) != manifest_hash
            or sha(bundled_changelog) != changelog_hash
            or any(sha(ROOT / name) != expected for name, expected in source_hashes.items())):
        raise RuntimeError("Source changed during build")
    if loader is not None:
        fresh = admit_portable_payload(args.loader_runtime_dir)
        if fresh != loader or admit_portable_payload(resources) != staged_loader:
            raise RuntimeError("Loader resources changed during build")
    folder = DEST / NAME
    for asset in (BANNER, MOVIE, COMPACT):
        if sha(folder / "_internal" / asset) != source_hashes["src/" + asset.as_posix()]:
            raise RuntimeError("Packaged launcher art differs from source: " + str(asset))
    if sha(folder / "_internal/CHANGELOG.md") != changelog_hash:
        raise RuntimeError("Packaged changelog differs from its canonical source")
    if sha(folder / '_internal/quality-presets.json') != source_hashes['src/quality-presets.json']:
        raise RuntimeError('Packaged quality presets differ from the renderer contract')
    if graphics:
        for name, expected in graphics_pins.items():
            if (sha(args.graphics_runtime_dir / name) != expected or sha(resources_graphics / name) != expected or
                    sha(folder / "_internal/graphics-runtime" / name) != expected):
                raise RuntimeError("Graphics runtime changed during build or packaging")
    if loader is not None:
        packaged = admit_portable_payload(folder / "_internal")
        if packaged["spec"] != loader["spec"] or packaged["descriptor"]["sha256"] != loader["descriptor"]["sha256"]:
            raise RuntimeError("Packaged loader resources differ from their admitted inputs")
    shutil.copy2(ROOT / "INSTALLER.txt", folder / "START-HERE.txt")
    licenses = folder / "licenses"
    licenses.mkdir(exist_ok=True)
    # The native add-on uses a small MIT-licensed subset of NVIDIA's NVAPI ABI.
    shutil.copy2(ROOT / "graphics-addon/nvapi_reflex_types.hpp", licenses / "NVIDIA-NVAPI.txt")
    versions = {}
    zstd_license = ROOT / "graphics-addon/deps/zstd/LICENSE"
    shutil.copy2(zstd_license, licenses / "Zstandard.txt")
    source_hashes[zstd_license.relative_to(ROOT).as_posix()] = sha(zstd_license)
    for name in ("psutil", "truststore", "xxhash", "numpy", "zstandard", "Pillow", "opencv-python-headless", "pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "pywin32-ctypes"):
        dist = importlib.metadata.distribution(name)
        versions[name] = dist.version
        for item in dist.files or []:
            if ".dist-info" in str(item) and any(word in item.name.lower() for word in ("license", "copying", "notice")):
                source = Path(dist.locate_file(item))
                if source.is_file():
                    target = licenses / name / Path(*item.parts[1:])
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target)
    for name in ("LICENSE.txt", "LICENSE"):
        source = Path(sys.base_prefix) / name
        if source.is_file():
            shutil.copy2(source, licenses / "PYTHON-LICENSE.txt")
            break
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    receipt = {"application": NAME, "version": args.version, "texture_version": metadata["texture_version"],
               "manifest_version": release["version"], "runtime": sys.version, "dependencies": versions,
               "release_manifest_sha256": manifest_hash,
               "source_sha256": source_hashes,
               "graphics_runtime": None if graphics is None else graphics_pins,
               "loader_runtime": None if loader is None else dict(payload_id=loader["spec"]["payload_id"],
                    descriptor_sha256=loader["descriptor"]["sha256"], files=loader["spec"]["files"]),
               "files": [{"path": p.relative_to(folder).as_posix(), "bytes": p.stat().st_size, "sha256": sha(p)} for p in files]}
    receipt_path = folder / "BUILD-MANIFEST.json"
    receipt_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    archive = DEST / metadata["installer_name"]
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zipout:
        for path in files + [receipt_path]:
            zipout.write(path, (Path(NAME) / path.relative_to(folder)).as_posix())
    version_asset = DEST / "texturequest-version.json"
    version_asset.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    result = {"zip": archive.relative_to(output_root).as_posix(), "bytes": archive.stat().st_size, "version": args.version,
              "texture_version": metadata["texture_version"], "manifest_version": release["version"],
              "version_asset": version_asset.relative_to(output_root).as_posix(), "version_asset_sha256": sha(version_asset),
              "release_manifest_sha256": manifest_hash,
              "sha256": sha(archive), "executable": (folder / (NAME + ".exe")).relative_to(output_root).as_posix()}
    (BUILD / "installer-receipt.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
