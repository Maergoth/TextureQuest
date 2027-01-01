"""Offline checks for the README counters and their launcher request pattern."""
import base64
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.response import addinfourl
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "src")]
from readme_usage import badge, publish, totals
import texturequest_latest as latest
import texturequest_version_check as versions


def asset(name, count, *, state="uploaded", size=100):
    return dict(name=name, state=state, size=size, download_count=count)


def release(number, tag, *assets, **changes):
    row = dict(id=number, tag_name=tag, published_at="2026-10-13T00:00:00Z",
               draft=False, prerelease=False, assets=list(assets))
    return {**row, **changes}


ZIP = "TextureQuest-Installer-1.1.0-windows-x64.zip"
MANIFEST = "release-manifest.json"


class ReadmeUsage(unittest.TestCase):
    def test_pagination_and_first_automatic_checks(self):
        old = release(1, "v1.1.0", asset(ZIP, 3), asset(MANIFEST, 900))
        first = release(2, "v1.1.1", asset(ZIP, 5), asset(MANIFEST, 7))
        later = release(3, "v1.13.39", asset("TextureQuest-Installer-1.13.39-windows-x64.zip", 2),
                        asset(MANIFEST, 4), asset("texturequest-version.json", 90),
                        asset(ZIP + ".sha256", 90), asset(ZIP.replace("x64", "arm64"), 90))
        self.assertEqual(totals([[old, first], [dict(first), later]]), (10, 11))

    def test_only_stable_public_releases_and_complete_assets(self):
        assets = asset(ZIP, 2), asset(MANIFEST, 3)
        rows = [release(1, "v1.2.0", *assets), release(2, "v1.2.1", *assets, draft=True),
                release(3, "v1.2.2", *assets, prerelease=True),
                release(4, "v1.2.3", *assets, published_at=None),
                release(5, "v1.2.4-beta", *assets), release(6, "1.2.5", *assets),
                release(7, "v1.2.6", asset(ZIP, 20, state="starter"), asset(MANIFEST, 30, size=0)),
                release(8, "v1.2.7", asset(ZIP, 20, size=0), asset(MANIFEST, 30, state="starter"))]
        self.assertEqual(totals([rows]), (2, 3))

    def test_incomplete_data_must_not_replace_the_counters(self):
        for row in (release(1, "v1.1.1", asset(MANIFEST, 5)),
                    release(2, "v1.1.0", asset(ZIP, 6), asset(MANIFEST, 5))):
            with self.subTest(tag=row["tag_name"]), self.assertRaises(ValueError):
                totals([[row]])

    def test_unchanged_totals_do_not_commit(self):
        svg = badge(5, 21)
        with patch("readme_usage.api", return_value={"content": base64.b64encode(svg)}) as api:
            publish(svg)
        api.assert_called_once_with("contents/usage.svg?ref=readme-stats")

    def test_changed_totals_only_replace_the_badge_on_its_own_branch(self):
        svg = badge(1234, 5678)
        self.assertIn("1,234 installer downloads and an estimated 5,678 update checks",
                      "".join(ElementTree.fromstring(svg).itertext()))
        with patch("readme_usage.api", return_value={"content": "", "sha": "old"}) as api:
            publish(svg)
        self.assertEqual(api.call_count, 2)
        self.assertEqual(api.call_args.args, ("contents/usage.svg", "--method", "PUT", "--input", "-"))
        data = api.call_args.kwargs["data"]
        self.assertEqual((data["branch"], data["sha"]), ("readme-stats", "old"))
        self.assertEqual(base64.b64decode(data["content"]), svg)

    def test_each_launcher_check_fetches_one_manifest_and_no_installer(self):
        raw = (ROOT / MANIFEST).read_bytes()
        manifest = json.loads(raw)
        self.assertEqual(manifest["schema"], "texturequest-release-v4")
        info = (ROOT / "texturequest-version.json").read_bytes()
        app = json.loads(info)
        tag = "v" + app["app_version"]
        metadata = release(1, tag, html_url=latest.REPOSITORY + "/releases/tag/" + tag)
        prefix = latest.REPOSITORY + "/releases/download/" + tag + "/"
        payloads = {MANIFEST: raw, "texturequest-version.json": info, app["installer_name"]: b"zip"}
        for name, data in payloads.items():
            metadata["assets"].append(dict(asset(name, 0, size=len(data)), browser_download_url=prefix + name,
                                           digest="sha256:" + hashlib.sha256(data).hexdigest()))
        requests = []

        def opener(request, **kwargs):
            url = request.full_url
            requests.append(url)
            data = json.dumps(metadata).encode() if url == latest.LATEST_API else payloads[url.removeprefix(prefix)]
            return addinfourl(io.BytesIO(data), {"Content-Length": str(len(data))}, url, 200)

        for _ in range(2):
            requests.clear()
            result = versions.check_updates(manifest, app["app_version"], opener=opener)
            self.assertEqual(result["installer"]["status"], "verified")
            self.assertEqual(result["pack"]["status"], "verified")
            self.assertEqual(requests.count(prefix + MANIFEST), 1)
            self.assertFalse(any(url.endswith(".zip") for url in requests))
