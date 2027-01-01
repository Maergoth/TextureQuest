"""Choose the next user action without starting downloads or modifying an install."""
from typing import NamedTuple

from texturequest_latest import version_number


class Action(NamedTuple):
    key: str
    label: str
    title: str
    detail: str


def next_action(*, busy, updates, saved, game, valid, graphics, upgrading, pending,
                legacy, problem, paused=False):
    if busy:
        title = {
            "watch": "Setup in another window", "check": "Checking for updates",
            "update": "Preparing textures", "verify": "Verifying local files",
            "app-update": "Updating TextureQuest", "graphics-install": "Installing TextureQuest",
            "graphics-quality": "Applying changes", "graphics-uninstall": "Removing TextureQuest",
        }.get(busy, "Working on your installation")
        return Action("", "Checking…" if busy == "check" else "In progress…", title, "")
    app = updates.get("installer", {})
    if app.get("status") == "verified" and app.get("update_available") is True:
        return Action("app", "Update TextureQuest", "Launcher update available",
                      f"Version {app['version']} will restart the launcher and keep your saved textures.")
    if not game or not valid:
        return Action("folder", "Choose folder", "Find EverQuest II" if not game else "Check your game folder",
                      "Select the folder containing EverQuest2.exe and the paks folder.")
    if graphics.get("installed_newer_app"):
        return Action("check", "Check for updates", "Newer installation found",
                      "Update the launcher before changing this installation.")
    if problem or graphics.get("unknown") or not graphics.get("available"):
        return Action("check", "Check again", "Setup needs attention",
                      problem or graphics.get("message") or "Check your game folder and launcher files.")
    if legacy and not upgrading:
        return Action("", "Setup unavailable", "Old loader detected",
                      "Close EQ2, then choose Settings → Uninstall old Memory hook.")
    if graphics.get("running") or graphics.get("active_sessions"):
        return Action("", "EQ2 is open", "EverQuest II is running", "Close the game to make changes.")
    if upgrading or graphics.get("refresh_required"):
        return Action("upgrade", "Update TextureQuest", "Add-on update available",
                      "Close EQ2 to refresh the add-on. Saved textures will be reused.")
    if not graphics.get("installed"):
        return Action("install", "Resume setup" if paused else "Install TextureQuest",
                      "Setup paused" if paused else "Ready to install",
                      "Close EQ2. Setup downloads missing textures and installs the add-on.")
    source = updates.get("dds_source") or {}
    pack = updates.get("pack", {})
    target = source.get("texture_version") or (pack.get("version") if pack.get("status") == "verified" else None)
    version = (saved or {}).get("texture_version")
    if paused or not version or (target and version_number(target) > version_number(version)):
        return Action("textures", "Resume setup" if paused else "Update TextureQuest",
                      "Setup paused" if paused else "Texture update available" if version else "Restore textures",
                      "Close EQ2. Setup checks saved files and downloads only what is missing.")
    if pending:
        return Action("apply", "Apply changes", "Graphics changes pending",
                      "Close EQ2 to apply your choices. Your saved textures will stay in place.")
    return Action("play", "Play EQ2", "Ready to play", "Launches EverQuest II directly with your selected graphics.")
