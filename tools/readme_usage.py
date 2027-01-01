"""Build the README counters from public GitHub release metadata only.

Run with Python 3 and an authenticated gh CLI to preview the SVG on stdout.
The workflow updates usage.svg on the readme-stats branch, never main.
"""
import argparse
import base64
import json
import re
import subprocess
import sys

REPO = "Maergoth/TextureQuest"
BRANCH = "readme-stats"
FILE = "usage.svg"
INSTALLER = re.compile(r"TextureQuest-Installer-[0-9]+\.[0-9]+\.[0-9]+-windows-x64\.zip")
TAG = re.compile(r"v([0-9]+)\.([0-9]+)\.([0-9]+)")
FIRST_CHECK = (1, 1, 1)


def totals(pages):
    """Count ZIPs and manifest requests separately across stable releases."""
    downloads = checks = 0
    seen = set()
    found_zip = found_manifest = False
    for page in pages:
        for release in page:
            tag = TAG.fullmatch(release["tag_name"])
            if (not tag or release["draft"] or release["prerelease"]
                    or not release["published_at"] or release["id"] in seen):
                continue
            seen.add(release["id"])
            version = tuple(map(int, tag.groups()))
            for asset in release["assets"]:
                if asset["state"] != "uploaded" or asset["size"] <= 0:
                    continue
                if INSTALLER.fullmatch(asset["name"]):
                    found_zip = True
                    downloads += asset["download_count"]
                elif asset["name"] == "release-manifest.json" and version >= FIRST_CHECK:
                    # The launcher also fetches texturequest-version.json during
                    # self-update. Only the manifest tracks a normal check once.
                    found_manifest = True
                    checks += asset["download_count"]
    if not found_zip or not found_manifest:
        raise ValueError("Missing installer or manifest data. Keeping the last good counters.")
    return downloads, checks


def badge(downloads, checks):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="420" height="62" viewBox="0 0 420 62" role="img" aria-labelledby="title">
  <title id="title">{downloads:,} installer downloads and an estimated {checks:,} update checks</title>
  <rect x=".5" y=".5" width="419" height="61" rx="10" fill="#10232d" stroke="#52605e"/>
  <path d="M210 9v15m0 14v15" stroke="#8d7953"/>
  <path d="M210 26l4 5-4 5-4-5z" fill="#dfb765"/>
  <g text-anchor="middle" font-family="Segoe UI,Arial,sans-serif">
    <g font-size="22" font-weight="bold" fill="#ffdb8e">
      <text x="105" y="26">{downloads:,}</text>
      <text x="315" y="26">{checks:,}</text>
    </g>
    <g font-size="14" fill="#eef3f2">
      <text x="105" y="48">Installer downloads</text>
      <text x="315" y="48">Estimated update checks</text>
    </g>
  </g>
</svg>
""".encode("utf-8")


def api(path, *args, data=None):
    body = json.dumps(data).encode() if data else None
    return json.loads(subprocess.check_output(
        ["gh", "api", f"repos/{REPO}/{path}", *args], input=body))


def publish(svg):
    current = api(f"contents/{FILE}?ref={BRANCH}")
    if base64.b64decode(current["content"]) == svg:
        print("README counters are current.")
        return
    # Only replace the snapshot we just read. A concurrent edit must fail.
    api(f"contents/{FILE}", "--method", "PUT", "--input", "-", data={
        "branch": BRANCH, "sha": current["sha"],
        "message": "Refresh TextureQuest download and check totals",
        "content": base64.b64encode(svg).decode("ascii"),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    counts = totals(api("releases?per_page=100", "--paginate", "--slurp"))
    svg = badge(*counts)
    if args.publish:
        print(f"{counts[0]:,} installer downloads and {counts[1]:,} estimated update checks")
        publish(svg)
    else:
        sys.stdout.buffer.write(svg)
