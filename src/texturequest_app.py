"""Dedicated consumer UI. Shared installer engine; no developer workspace."""
from __future__ import annotations
import argparse
import hashlib
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import queue
import shutil
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser
from urllib.error import URLError
import texturequest_style as theme
from texturequest_home import next_action
from texturequest_style import BG, PANEL as WHITE, INK, MUTED, GREEN, GOLD, DARK, LINE, BUTTON, HOVER, ERROR
import texturequest_network
import texturequest_activity as activity
from texturequest_version_check import error_message
from texture_swapper import core
from texturequest_release import load_manifest, prepare_release, download, Paused
from texturequest_updates import prepare_update
from texturequest_direct import DirectSwapper
from texturequest_channels import ChannelStore as DDSStore, fetch_source as fetch_dds_source
from texturequest_latest import fetch_latest
from texturequest_launch import game_executable, launch_game as start_game
from texturequest_graphics import GraphicsManager
from texturequest_shortcut import normalize as shortcut_spec,label as shortcut_label,from_tk as shortcut_from_tk
from texturequest_version import APP_VERSION
import texturequest_components as components
import texturequest_quality as quality
from texturequest_version_check import check_updates as check_versions, texture_version, pack_identity, saved_manifest
from texturequest_changelog import load_changelog, show_changelog

LOADER_IMPORT_ERROR = ""
try:
    from texturequest_sideload import LoaderManager
except ImportError as error:
    LoaderManager = None
    if not isinstance(error, ModuleNotFoundError) or error.name != "texturequest_sideload":
        LOADER_IMPORT_ERROR = "Background loader unavailable: " + str(error)

try:
    from texturequest_build_pin import APP_VERSION
except ImportError:
    if getattr(sys, "frozen", False):
        raise ValueError("Installer is missing its application version pin")
VERSION = APP_VERSION
SIDELOAD_WARNING = "We don't know what's more legal, replacing the game files or hooking the process. If Daybreak hates you, they might ban you. Be warned."
UPDATES = "https://github.com/Maergoth/TextureQuest/releases/latest"
INSTALL_SUCCESS_MESSAGE = "Textures Installed. Launch via the EQ2 EXE, not the launcher!"
INSTALL_MODE_INFO = (
    ("Graphics hook", "graphics", "Loads with EQ2. Numpad * switches quality.",
     "Downloads only our generated channels, then builds textures using your local game files. "
     "Uses a stock ReShade add-on. "
     "Existing game EXE and PAK files stay unchanged. No background watcher. "
     "Install once, then launch EQ2 normally, even after reboot. Keep the data folder in place.\n\n"
     "Numpad * switches Original/Upscaled. Change it with Shortcut. "
     "An existing ReShade full add-on build is reused; the standard build needs upgrading. "
     "Close EQ2 before installing, uninstalling or activating texture updates. "
     "Graphics hooks are not officially approved; account-policy risk is unknown."),
)



class HoverInfo:
    """An owned, nonmodal hint that never takes keyboard focus."""

    def __init__(self, widget, text, delay_ms=250):
        self.widget, self.text, self.delay_ms = widget, text, delay_ms
        self.window = self.pending = None
        self.owner = widget.winfo_toplevel()
        for event in ("<Enter>", "<FocusIn>"):
            widget.bind(event, self.schedule, add="+")
        for event in ("<Leave>", "<ButtonPress>", "<FocusOut>", "<KeyPress>"):
            widget.bind(event, self.hide, add="+")
        widget.bind("<Destroy>", self.destroy, add="+")
        self.owner_click = self.owner.bind("<ButtonPress>", self.hide, add="+")
        self.owner_unmap = self.owner.bind("<Unmap>", self.hide, add="+")

    def schedule(self, _event=None):
        self.hide()
        self.pending = self.widget.after(self.delay_ms, self.show)

    def show(self):
        self.pending = None
        if self.window is not None or not self.widget.winfo_viewable():
            return
        desktop_x, desktop_y = self.widget.winfo_vrootx(), self.widget.winfo_vrooty()
        left = max(desktop_x, self.owner.winfo_rootx())
        top = max(desktop_y, self.owner.winfo_rooty())
        width = min(desktop_x + self.widget.winfo_vrootwidth(),
                    self.owner.winfo_rootx() + self.owner.winfo_width()) - left
        height = min(desktop_y + self.widget.winfo_vrootheight(),
                     self.owner.winfo_rooty() + self.owner.winfo_height()) - top
        window = self.window = tk.Toplevel(self.owner, takefocus=False, bg=LINE)
        window.withdraw()
        window.overrideredirect(True)
        window.transient(self.owner)
        window.bind("<ButtonPress>", self.hide, add="+")
        tk.Label(window, text=self.text, justify="left", anchor="w", bg=WHITE, fg=INK,
                 font=("Segoe UI", 9), wraplength=max(1, min(370, width - 40)),
                 padx=10, pady=8).pack(padx=1, pady=1)
        window.update_idletasks()
        tip_width = min(window.winfo_reqwidth(), max(1, width - 16))
        tip_height = min(window.winfo_reqheight(), max(1, height - 16))
        x = max(left + 8, min(self.widget.winfo_rootx(), left + width - tip_width - 8))
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 5
        if y + tip_height > top + height - 8:
            y = self.widget.winfo_rooty() - tip_height - 5
        y = max(top + 8, min(y, top + height - tip_height - 8))
        window.geometry(f"{tip_width}x{tip_height}+{x}+{y}")
        window.deiconify()

    def hide(self, _event=None):
        if self.pending is not None:
            self.widget.after_cancel(self.pending)
            self.pending = None
        if self.window is not None:
            self.window.destroy()
            self.window = None

    def destroy(self, event):
        if event.widget is self.widget:
            self.hide()
            self.owner.unbind("<ButtonPress>", self.owner_click)
            self.owner.unbind("<Unmap>", self.owner_unmap)


def window_size(screen_width, screen_height, dpi):
    """Fit the compact dashboard inside the display, including desktop chrome."""
    scale = max(1.0, dpi / 96.0)
    return (min(round(1000 * scale), max(1, screen_width - round(48 * scale))),
            min(round(700 * scale), max(1, screen_height - round(80 * scale))))


def resource(name):
    path = Path(__file__).resolve().parent / name
    return path if path.is_file() else path.parent.parent / name


def state_directory():
    return Path(sys.executable).parent / "data" if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1] / "build/data"


def human_bytes(value):
    return f"{value / 1_000_000_000:.1f} GB" if value >= 1_000_000_000 else f"{value / 1_000_000:.1f} MB"


def installation_current(status, manifest):
    actual = {r.get("name", "").casefold(): r for r in status.get("archives", [])}
    for expected in manifest["archives"]:
        row = actual.get(expected["name"].casefold(), {})
        if (row.get("integrity") != "intact" or row.get("actual_sha256") != expected["sha256"]
                or row.get("actual_bytes") != expected["bytes"]):
            return False
    return bool(manifest["archives"])


def installation_summary(status, manifest):
    if installation_current(status, manifest):
        return "TextureQuest is installed."
    if status.get("managed_count"):
        return "Installed files need attention. Reinstall TextureQuest after patching."
    return "TextureQuest has not been installed by this app yet."


def can_install(busy, prepared, preflight):
    return bool(not busy and prepared and preflight and not preflight.get("missing"))


def default_install_mode(loader_status, graphics_status=None):
    if graphics_status and graphics_status.get("installed") is True:
        return "graphics"
    return "graphics"


def initial_loader_game(manager, initial_game):
    return initial_game if initial_game is not None or manager is None else manager.installed_game()


def update_messages(result, app_version):
    app, pack = result.get("installer", {}), result.get("pack", {})
    if app.get("status") == "verified":
        app_text = (f"App update available: {app['version']} (running {app_version})." if app["update_available"] else
                    f"Running app {app_version}; GitHub has {app['version']}." if app["local_newer"] else
                    f"App {app_version} is current.")
    else:
        app_text = "App update check unavailable." if app.get("status") == "unavailable" else "App updates have not been checked."
    if pack.get("status") == "verified":
        pack_text = (f"New textures available: {pack['version']}. Choose Update TextureQuest." if pack["update_available"] else
                     f"Latest textures: {pack['version']}.")
    else:
        pack_text = "Texture update check unavailable." if pack.get("status") == "unavailable" else "Texture updates have not been checked."
    return app_text, pack_text


def download_space_needed(manifest, folder, prepared_cache=False):
    final, partial = folder / "Texture-Pack.zip", folder / "Texture-Pack.zip.download"
    saved = final.stat().st_size if final.is_file() else partial.stat().st_size if partial.is_file() else 0
    remaining = max(0, manifest["archive"]["bytes"] - saved)
    return remaining + (0 if prepared_cache else sum(row["bytes"] for row in manifest["archives"])) + 64 * 1024**2


def game_space_needed(preflight):
    growth = 0
    largest = 0
    for row in preflight["archives"]:
        current = core._plain(row["target"]).stat().st_size
        growth += max(0, row["bytes"] - current)
        largest = max(largest, row["bytes"])
    return growth + largest + 64 * 1024**2


def display_events(events):
    """Collapse successive progress snapshots without crossing any state transition."""
    updates = {'progress', 'setup-progress', 'app-update-progress', 'download-progress', 'overall-progress'}
    pending = None
    for _ in range(1024):
        try:
            current = events.get_nowait()
        except queue.Empty:
            break
        if pending and pending[0] != current[0]:
            yield pending
            pending = None
        if current[0] in updates:
            pending = current
        else:
            yield current
    if pending:
        yield pending


class TextureQuestApp:
    def __init__(self, root, state_dir=None, initial_game=None, initial_pack=None, startup_check=True):
        self.root = root
        self.state_dir = core._plain(state_dir or state_directory())
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.core = DirectSwapper(self.state_dir)  # Legacy receipts only; no PAK installation path.
        self.dds_store = DDSStore(self.state_dir)
        self.dds_source = None
        self.cache_guard = None
        self.loader_manager = None
        self.graphics_manager = GraphicsManager(self.state_dir)
        self.loader_error = LOADER_IMPORT_ERROR
        self.loader_status_unknown = False
        self.last_loader_refresh = 0
        if LoaderManager is not None:
            try:
                self.loader_manager = LoaderManager(self.state_dir)
            except Exception as error:
                self.loader_error = "Background loader unavailable: " + str(error)
        from texturequest_upgrade import Upgrade
        self.upgrade = Upgrade(self.state_dir, self.graphics_manager, self.loader_manager)
        self.upgrade_auto_attempted = False
        self.post_update_setup = False
        try:
            from texturequest_build_pin import MANIFEST_SHA256
        except ImportError:
            if getattr(sys, "frozen", False):
                raise ValueError("Installer is missing its bundled release pin")
            MANIFEST_SHA256 = None
        self.release = load_manifest(resource("release-manifest.json"), MANIFEST_SHA256)
        self.bundled_release = self.release
        self.core.trusted_manifest = self.bundled_release
        if getattr(sys, "frozen", False):
            from texturequest_build_pin import TEXTURE_VERSION
            if TEXTURE_VERSION != texture_version(self.release):
                raise ValueError("Installer texture version differs from its bundled manifest")
        self.app_version = APP_VERSION
        self.update_check = {}
        self.known_pack_versions = {pack_identity(self.release): texture_version(self.release)}
        try:
            self.release = saved_manifest(self.state_dir, self.release)
            self.known_pack_versions[pack_identity(self.release)] = texture_version(self.release)
        except (OSError, ValueError, TypeError, KeyError):
            pass  # Preserve unknown receipts. A fresh check is still required.
        try:
            saved = core._load(self.state_dir / "texturequest-versions.json")
            if saved.get("schema") != "texturequest-local-versions-v1" or not isinstance(saved.get("packs"), dict) or len(saved["packs"]) > 1000:
                raise ValueError("Invalid saved texture version history")
            from texturequest_latest import version_number
            import re
            for identity, version in saved["packs"].items():
                if not re.fullmatch(r"[0-9a-f]{64}", identity):
                    raise ValueError("Invalid saved texture identity")
                version_number(version)
                if identity in self.known_pack_versions and self.known_pack_versions[identity] != version:
                    raise ValueError("Saved texture version disagrees with known bytes")
            self.known_pack_versions.update(saved["packs"])
        except (FileNotFoundError, ValueError, OSError, KeyError, TypeError):
            pass  # History is display-only; never use it to authorize installation.
        self.release_checked = False
        self.events = queue.Queue()
        self.busy = None
        self.prepared = self.preflight = None
        self.restore_saved_ready()
        self.installed = {}
        self.pause = threading.Event()
        self.closing = self.close_after_pause = False
        self.last_progress = 0
        self.last_overall_progress = 0
        self.overall_active = False
        self.setup_state = None
        self.setup_tick = 0
        self.controls = []
        self.install_success_dialog = None
        try:
            initial_game = initial_loader_game(self.loader_manager, initial_game)
            initial_game = initial_loader_game(self.graphics_manager, initial_game)
            initial_game = initial_loader_game(self.upgrade, initial_game)
        except Exception as error:
            self.loader_status_unknown = True
            self.loader_error = "Cannot discover the owned background loader: " + str(error)
        self.component_snapshot = None
        self.component_error = ''
        self.component_effects = tk.BooleanVar(value=False)
        self.component_textures = tk.BooleanVar(value=True)
        self.component_dlss = tk.BooleanVar(value=False)
        self.component_graphics = tk.BooleanVar(value=False)
        self.quality_choice = tk.StringVar(value='Low')
        self.quality_snapshot = dict(choice=None, record_sha256=None)
        self.quality_error = ''
        self.game = tk.StringVar(value=str(initial_game or ""))
        self.load_components()
        self.game.trace_add("write", lambda *_: self.game_changed())
        self.install_mode = tk.StringVar(value=default_install_mode(self.loader_status(self.game.get()), self.graphics_status(self.game.get())))
        self.shortcut=shortcut_spec(self.graphics_status(self.game.get()).get('shortcut'))
        self.install_mode.trace_add("write", lambda *_: self.refresh_controls() if hasattr(self, "install_button") else None)
        root.title("TextureQuest")
        width, height = window_size(root.winfo_screenwidth(), root.winfo_screenheight(), root.winfo_fpixels("1i"))
        root.geometry(f"{width}x{height}")
        scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        root.minsize(min(round(820 * scale), width), min(round(520 * scale), height))
        root.resizable(True, True)
        root.configure(bg=BG)
        root.option_add("*Font", ("Segoe UI", 10))
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(80, self.poll)
        self.initial_pack = initial_pack
        if startup_check and not self.follow_setup():
            root.after(200, self.check_updates)

    def label(self, parent, text, size=10, color=INK, bold=False, **kwargs):
        label = tk.Label(parent, text=text, bg=parent.cget("bg"), fg=color, anchor="w",
                         font=("Segoe UI Semibold" if bold else "Segoe UI", size), **kwargs)
        if "wraplength" in kwargs:
            def resize_wrap(event):
                if label.winfo_manager() != "grid":
                    return  # Packed dialog text keeps its explicit wrap width.
                target = max(1, event.width - 2)
                if int(label.cget("wraplength")) != target or int(label.cget("width")) != 1:
                    # Content must not repeatedly resize the grid that wraps it.
                    label.configure(width=1, wraplength=target)
            label.bind("<Configure>", resize_wrap)
        return label

    def button(self, parent, text, command, primary=False, track=True):
        button = tk.Button(parent, text=text, command=command, bg=GREEN if primary else BUTTON,
                           fg=DARK if primary else INK, activebackground="#8ae4c7" if primary else HOVER,
                           activeforeground=DARK if primary else INK, disabledforeground="#718491",
                           font=("Segoe UI Semibold", 10), relief="flat", borderwidth=0, cursor="hand2",
                           highlightthickness=1, highlightbackground=LINE, highlightcolor=GREEN, padx=14, pady=8)
        button.bind("<Enter>", lambda _: button.configure(bg=HOVER) if button["state"] == "normal" and not primary else None)
        button.bind("<Leave>", lambda _: button.configure(bg=BUTTON) if not primary else None)
        button.quest_primary = primary
        if track:
            self.controls.append(button)
        return button

    def button_state(self, button, enabled):
        if hasattr(button, 'inactive'):
            button.configure(state="normal" if enabled else "disabled", cursor="hand2" if enabled else "arrow",
                             image=button.normal if enabled else button.inactive)
            return
        button.configure(state="normal" if enabled else "disabled",
                         bg=GREEN if enabled and button.quest_primary else BUTTON,
                         fg=DARK if enabled and button.quest_primary else INK)

    def build(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("Quest.Horizontal.TProgressbar", troughcolor="#091218", background="#e68b39",
                        lightcolor=GOLD, darkcolor="#a14a17", bordercolor=LINE,
                        troughrelief="flat", borderwidth=1, thickness=11)
        style.configure("Quest.Vertical.TScrollbar", background=BUTTON, troughcolor=BG,
                        arrowcolor=MUTED, borderwidth=0, arrowsize=10)
        style.configure("Quest.TCombobox", background=BUTTON, fieldbackground=BG,
                        foreground=INK, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE,
                        arrowcolor=GOLD, padding=4)
        style.map("Quest.TCombobox", fieldbackground=[("disabled", WHITE), ("readonly", BG)],
                  foreground=[("disabled", MUTED), ("readonly", INK)],
                  selectbackground=[("readonly", BG)], selectforeground=[("readonly", INK)])
        self.root.option_add("*TCombobox*Listbox.background", BG)
        self.root.option_add("*TCombobox*Listbox.foreground", INK)
        self.root.option_add("*TCombobox*Listbox.selectBackground", DARK)
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        scale = max(1.0, self.root.winfo_fpixels("1i") / 96)
        self.banner = theme.Masthead(self.root)
        self.banner.grid(row=0, column=0, sticky="nsew")
        theme.divider(self.root, 1)

        # One primary action. Destructive operations are confined to Settings.
        band = tk.Frame(self.root, bg=WHITE, padx=24, pady=14)
        band.grid(row=2, column=0, sticky="ew")
        band.columnconfigure(1, weight=1)
        theme.seal(band, round(46 * scale)).grid(row=0, column=0, rowspan=2, padx=(0, 15))
        self.install_label = tk.Label(band, bg=WHITE, fg=INK, font=("Georgia", 17),
                                      anchor="w", width=1)
        self.install_label.grid(row=0, column=1, sticky="ew")
        status = tk.Frame(band, bg=WHITE)
        status.grid(row=1, column=1, sticky="ew", pady=(3, 0))
        status.columnconfigure(0, weight=1)
        self.message = tk.Text(status, width=1, height=2, wrap="word", state="disabled", bg=WHITE, fg=MUTED,
                               font=("Segoe UI", 10), relief="flat", borderwidth=0, highlightthickness=0,
                               selectbackground=BUTTON, selectforeground=INK, padx=2, pady=0)
        self.message.grid(row=0, column=0, sticky="ew")
        self.status_scrollbar = ttk.Scrollbar(status, orient="vertical", command=self.message.yview,
                                             style="Quest.Vertical.TScrollbar")
        self.status_scrollbar.grid(row=0, column=1, sticky="ns")
        self.message.configure(yscrollcommand=self.status_view)
        self.message.bind("<MouseWheel>", self.scroll_status)
        tools = tk.Frame(band, bg=WHITE)
        tools.grid(row=0, column=2, rowspan=2, padx=(16, 0))
        self.shortcut_button = self.button(tools, "", self.change_graphics_shortcut)
        self.shortcut_button.pack(side="left", padx=(0, 10))
        self.menu_button = tk.Menubutton(tools, text="Settings  ▾", bg=BUTTON, fg=INK,
            activebackground=HOVER, activeforeground=INK, relief="flat", cursor="hand2",
            font=("Segoe UI Semibold", 10), padx=12, pady=7, highlightthickness=0, takefocus=True)
        self.menu_button.pack(side="left")
        self.build_settings_menu()
        self.primary_action = None
        self.paused_setup = False
        self.status_override = False

        body = tk.Frame(self.root, bg=BG, padx=26, pady=15)
        body.grid(row=3, column=0, sticky="ew")
        for col in (0, 2):
            body.columnconfigure(col, weight=1, uniform="settings")
        tk.Frame(body, bg=LINE, width=1).grid(row=0, column=1, sticky="ns", padx=24, pady=4)
        def section(col, text):
            area = tk.Frame(body, bg=BG)
            area.grid(row=0, column=col, sticky="new")
            area.columnconfigure(0, weight=1)
            tk.Label(area, text=text, font=("Georgia", 14), fg=GOLD, bg=BG, anchor="w").grid(
                row=0, column=0, sticky="w", pady=(0, 9))
            return area
        files = section(0, "Game folder")
        row = tk.Frame(files, bg=BG)
        row.grid(row=1, column=0, sticky="ew")
        row.columnconfigure(0, weight=1)
        self.game_entry = tk.Entry(row, textvariable=self.game, bg="#0a1219", fg=INK, relief="flat",
            insertbackground=GREEN, font=("Segoe UI", 10), highlightthickness=1,
            highlightbackground=LINE, highlightcolor=GOLD, selectbackground=GREEN, selectforeground=DARK,
            disabledbackground=WHITE, disabledforeground=MUTED)
        self.game_entry.grid(row=0, column=0, sticky="ew", ipady=7)
        self.game_entry.bind("<Return>", lambda _: self.verify_installation(full=False))
        self.browse_button = self.button(row, "Browse…", self.choose_game)
        self.browse_button.grid(row=0, column=1, padx=(8, 0))
        HoverInfo(self.game_entry, INSTALL_MODE_INFO[0][3])
        self.pack_versions_label = self.label(files, "", size=10, color=INK, bold=True)
        self.pack_versions_label.grid(row=2, column=0, sticky="ew", pady=(13, 1))
        self.pack_description = self.label(files, "", size=9, color=MUTED, wraplength=410, justify="left")
        self.pack_description.grid(row=3, column=0, sticky="ew")
        self.download_label = self.label(files, "", size=9, color=MUTED, wraplength=410, justify="left")
        self.download_label.grid(row=4, column=0, sticky="ew")

        effects = section(2, "Graphics")
        self.component_controls = {}
        for key, caption, variable, hint in [
            ('textures', 'Textures (required)', self.component_textures, 'Texture and material maps are included in every preset.'),
            ('effects', 'Graphical Effects / DLSS', self.component_graphics, 'Optional lighting, shadows and anti-aliasing. DLSS features require supported hardware and are configured separately in game.')]:
            row = tk.Frame(effects, bg=BG)
            row.grid(row=1 if key == 'textures' else 2, column=0, sticky="ew")
            check = tk.Checkbutton(row, text=caption, variable=variable, command=self.components_changed,
                bg=BG, fg=INK, activebackground=BG, activeforeground=GOLD, selectcolor=WHITE,
                disabledforeground=MUTED, font=('Segoe UI', 10), anchor='w', highlightthickness=0, pady=0)
            check.pack(side="left")
            self.component_controls[key] = check
            info = self.label(row, 'ⓘ', size=10, color=GOLD, cursor='question_arrow', takefocus=True)
            info.pack(side="left", padx=4)
            HoverInfo(info, hint)
        quality_row = tk.Frame(effects, bg=BG)
        quality_row.grid(row=3, column=0, sticky="ew", pady=(7, 4))
        self.label(quality_row, 'Quality preset', size=10).pack(side='left', padx=(0, 12))
        self.quality_dropdown = ttk.Combobox(quality_row, textvariable=self.quality_choice,
            values=(*quality.NAMES, quality.CUSTOM), state='readonly', width=12, style="Quest.TCombobox")
        self.quality_dropdown.pack(side='left', fill='x', expand=True)
        self.quality_dropdown.bind('<<ComboboxSelected>>', self.quality_changed)
        self.quality_note = self.label(effects, '', size=9, color=MUTED, wraplength=410, justify='left')
        self.quality_note.grid(row=4, column=0, sticky='ew')
        self.quality_hint = HoverInfo(self.quality_dropdown, "")
        self.graphics_settings_note = self.label(effects, 'Press Home to show or hide settings. Choose TextureQuest.',
            size=9, color=MUTED, wraplength=410, justify='left')
        self.graphics_settings_note.grid(row=5, column=0, sticky='ew')

        tk.Frame(self.root, bg=LINE, height=1).grid(row=4, column=0, sticky="ew")
        self.build_footer(scale)
        self.refresh_controls()

    def build_settings_menu(self):
        self.menu = tk.Menu(self.menu_button, tearoff=False, bg=WHITE, fg=INK,
                            activebackground=GREEN, activeforeground=DARK, font=("Segoe UI", 10))
        self.menu_button.configure(menu=self.menu)
        self.menu_actions = {}
        def item(name, caption, command):
            self.menu.add_command(label=caption, command=command)
            self.menu_actions[name] = self.menu.index("end")
        item("check", "Check for updates", self.check_updates)
        item("verify", "Verify local files", self.verify_installation)
        item("repair", "Repair textures", self.repair_textures)
        item("play", "Launch EQ2 directly", self.launch_game)
        self.menu.add_separator()
        item("keys", "Reset ReShade shortcuts", self.repair_reshade_shortcuts)
        item("help", "Instructions", lambda: webbrowser.open("https://github.com/Maergoth/TextureQuest#download-and-install"))
        self.menu.add_separator()
        item("legacy", "Uninstall old Memory hook…", self.uninstall_legacy_loader)
        item("remove", "Uninstall TextureQuest…", self.confirm_remove)

    def build_footer(self, scale):
        footer = tk.Frame(self.root, bg=WHITE, padx=24, pady=12)
        footer.grid(row=5, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        self.launcher_info = tk.Frame(footer, bg=WHITE)
        self.launcher_info.grid(row=0, column=0, sticky="w")
        self.version_label = self.label(self.launcher_info, "App " + self.app_version, size=9, color=MUTED)
        self.version_label.pack(side="left", padx=(0, 14))
        self.changelog_button = self.button(self.launcher_info, "What's new", self.open_changelog, track=False)
        self.changelog_button.pack(side="left")

        self.progress_panel = tk.Frame(footer, bg=WHITE)
        self.progress_panel.grid(row=0, column=0, sticky="ew")
        self.progress_panel.columnconfigure(0, weight=1)
        self.progress = ttk.Progressbar(self.progress_panel, mode="determinate", maximum=100,
                                       style="Quest.Horizontal.TProgressbar")
        self.stage_strip = tk.Frame(self.progress_panel, bg=WHITE)
        self.stage_strip.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.stage_labels = []
        for index, text in enumerate(activity.STAGES):
            self.stage_strip.columnconfigure(index, weight=1, uniform="step")
            step = tk.Label(self.stage_strip, text=f"{index+1}   {text}", bg=WHITE, fg=MUTED, width=1,
                            font=("Segoe UI", 9, "bold"), pady=3)
            step.grid(row=0, column=index, sticky="ew", padx=(0, 3 if index < 3 else 0))
            self.stage_labels.append(step)
        self.stage_strip.grid_remove()
        self.progress.grid(row=1, column=0, sticky="ew")
        self.overall_label = self.label(self.progress_panel, "", size=9, color=GREEN, width=1,
                                        wraplength=600, justify="left")
        self.overall_label.grid(row=2, column=0, sticky="ew", pady=(4, 0))

        # Anchor every action at the same corner, even when the progress text wraps.
        actions = tk.Frame(footer, bg=WHITE)
        actions.grid(row=0, column=1, sticky="se", padx=(22, 0))
        rim, self.install_button = theme.primary(actions, self.run_primary, scale)
        rim.grid(row=0, column=0)
        self.controls.append(self.install_button)
        self.pause_button = self.button(actions, "Pause setup", self.request_pause, track=False)
        self.pause_button.configure(font=("Georgia", 13, "bold"), fg=GOLD)
        self.pause_button.grid(row=0, column=0, sticky="nsew")
        self.pause_button.grid_remove()

    def set_message(self, text, error=False):
        self.status_override = True
        text = str(text).replace("Verify / Update textures", "Settings → Repair textures").replace("Finish upgrade", "Update TextureQuest")
        if self.message.get("1.0", "end-1c") == text and self.message.cget("fg") == (ERROR if error else MUTED):
            return
        self.message.configure(state="normal", fg=ERROR if error else MUTED)
        try:
            self.message.delete("1.0", "end")
            self.message.insert("1.0", text)
            self.message.yview_moveto(0)
        finally:
            self.message.configure(state="disabled")

    def scroll_status(self, event):
        self.message.yview_scroll(-int(event.delta / 120), "units")
        return "break"

    def status_view(self, first, last):
        self.status_scrollbar.set(first, last)
        if float(first) <= 0 and float(last) >= 1:
            self.status_scrollbar.grid_remove()
        else:
            self.status_scrollbar.grid()

    def launch_game(self):
        if self.busy:
            return False
        try:
            start_game(self.game.get().strip())
        except (OSError, ValueError, RuntimeError) as error:
            self.set_message(str(error), error=True)
            messagebox.showerror("Couldn't launch EverQuest II", str(error),
                                 parent=self.install_success_dialog or self.root)
            return False
        self.set_message("EverQuest II launched using EverQuest2.exe.")
        return True

    def show_install_success(self):
        if self.install_success_dialog is not None and self.install_success_dialog.winfo_exists():
            self.install_success_dialog.lift()
            return self.install_success_dialog
        dialog = self.install_success_dialog = tk.Toplevel(self.root)
        dialog.withdraw()
        dialog.title("Textures installed")
        dialog.configure(bg=WHITE)
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.attributes("-alpha", self.root.attributes("-alpha"))
        body = tk.Frame(dialog, bg=WHITE, padx=24, pady=22)
        body.pack(fill="both", expand=True)
        self.label(body, "Ready for Norrath", size=18, bold=True, color=GREEN).pack(anchor="w")
        self.label(body, INSTALL_SUCCESS_MESSAGE, size=10, wraplength=420,
                   justify="left").pack(fill="x", pady=(12, 20))
        buttons = tk.Frame(body, bg=WHITE)
        buttons.pack(fill="x")

        def dismiss():
            self.install_success_dialog = None
            dialog.destroy()

        def launch():
            if self.launch_game():
                dismiss()

        self.success_close_button = self.button(buttons, "Close", dismiss, track=False)
        self.success_close_button.pack(side="right")
        self.success_launch_button = self.button(buttons, "Launch Game", launch, primary=True, track=False)
        self.success_launch_button.pack(side="right", padx=(0, 10))
        try:
            game_executable(self.game.get().strip())
            enabled = not self.busy
        except (OSError, ValueError):
            enabled = False
        self.button_state(self.success_launch_button, enabled)
        dialog.protocol("WM_DELETE_WINDOW", dismiss)
        dialog.bind("<Escape>", lambda _: dismiss())
        dialog.bind("<Return>", lambda _: launch() if enabled else dismiss())
        dialog.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - dialog.winfo_reqwidth()) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - dialog.winfo_reqheight()) // 2)
        dialog.geometry(f"+{x}+{y}")
        if self.root.winfo_viewable():
            dialog.deiconify()
            dialog.grab_set()
            (self.success_launch_button if enabled else self.success_close_button).focus_set()
        return dialog

    def game_changed(self):
        self.status_override = self.paused_setup = False
        self.preflight, self.installed = None, {}
        self.load_components()
        if hasattr(self, "install_button"):
            self.refresh_controls()

    def load_components(self):
        self.component_snapshot, self.component_error = None, ''
        self.component_effects.set(False)
        self.component_dlss.set(False)
        self.component_graphics.set(False)
        game = self.game.get().strip()
        if not game: return
        try:
            self.component_snapshot = components.load(self.state_dir, game)
            self.component_effects.set(self.component_snapshot['selection']['effects'])
            self.component_dlss.set(self.component_snapshot['selection']['dlss'])
            self.component_graphics.set(components.graphics_selected(self.component_snapshot['selection']))
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.component_error = 'Saved component choices need attention: ' + str(error)

    def load_quality(self):
        self.quality_error = ''
        game = self.game.get().strip()
        if not game:
            self.quality_snapshot = dict(choice=None, record_sha256=None)
            self.quality_choice.set('Low')
            return
        try:
            self.quality_snapshot = quality.load_pending(self.state_dir, game)
            ini = core._plain(Path(game) / 'ReShade.ini', core._plain(game))
            if ini.exists() and ini.stat().st_size > 4 * 1024**2:
                raise ValueError('ReShade settings are too large; they were preserved.')
            effective = quality.detect(ini.read_bytes() if ini.exists() else b'')
            self.quality_choice.set(self.quality_snapshot['choice'] or effective)
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.quality_choice.set(quality.CUSTOM)
            self.quality_error = 'Quality settings need attention: ' + str(error)

    def quality_changed(self, _event=None):
        try:
            if self.busy or not self.game.get().strip():
                raise ValueError('Choose a game folder before changing quality.')
            selected = self.quality_choice.get()
            self.quality_snapshot = quality.save_pending(self.state_dir, self.game.get().strip(),
                None if selected == quality.CUSTOM else selected, expected=self.quality_snapshot)
            self.set_message('Quality choice saved. Close EQ2 before applying it.' if selected != quality.CUSTOM
                             else 'Keeping your current in-game settings.')
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
            self.set_message(str(error), error=True)
        self.refresh_controls()

    def apply_pending_quality(self, game, request):
        if request is None or request['choice'] is None:
            return None
        if quality.load_pending(self.state_dir, game) != request:
            raise ValueError('Quality choice changed before it could be applied. Reload the launcher.')
        result = self.graphics_manager.apply_quality(game, request['choice'], progress=self.report)
        quality.save_pending(self.state_dir, game, None, expected=request)
        return result

    def selected_components(self, *, apply_graphics=False, capabilities=None):
        value = components.normalize()
        value['effects'] = self.component_effects.get()
        value['dlss'] = self.component_dlss.get()
        if apply_graphics:
            status = capabilities if capabilities is not None else self.graphics_status(self.game.get().strip())
            return components.with_graphics(value, self.component_graphics.get(),
                effects_available=status.get('effects_available'), dlss_available=status.get('dlss_available'))
        return components.normalize(value)

    def save_components(self, selection):
        self.component_snapshot = components.save(self.state_dir, self.game.get().strip(), selection,
                                                   expected_before=self.component_snapshot)
        self.component_effects.set(selection['effects'])
        self.component_dlss.set(selection['dlss'])
        self.component_graphics.set(components.graphics_selected(selection))
        self.component_error = ''

    def components_changed(self):
        game = self.game.get().strip()
        try:
            if self.busy or not game:
                raise ValueError('Choose a game folder before changing components.')
            status = self.graphics_status(game)
            if status.get('unknown'):
                raise ValueError(status.get('message') or 'Graphics status is unknown. Saved choices were kept.')
            self.save_components(self.selected_components(apply_graphics=True, capabilities=status))
            self.set_message('Choice saved. Close EQ2 before applying it.')
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
            self.load_components()
            self.set_message(str(error), error=True)
        self.refresh_controls()

    def restore_saved_ready(self):
        saved = self.dds_store.summary()
        if saved is None:
            return False
        self.prepared = saved
        return True

    def saved_zip_path(self):
        prepared = self.prepared
        if not prepared:
            pointer = self.state_dir / "texturequest-prepared.json"
            try:
                prepared = core._load(pointer) if pointer.exists() else {}
            except (ValueError, OSError, KeyError):
                prepared = {}
        for source in prepared.get("source_paths", []):
            try:
                path = core._plain(source)
                if path.is_file():
                    return path
            except (ValueError, OSError):
                pass
        return None

    def refresh_controls(self):
        for button in self.controls:
            self.button_state(button, not self.busy)
        self.game_entry.configure(state="disabled" if self.busy else "normal")
        game = self.game.get().strip()
        if not self.busy:
            self.load_quality()
        graphics = self.graphics_status(game)
        component_pending = not graphics.get('unknown') and graphics.get('installed') and components.normalize(graphics.get('components')) != self.selected_components(apply_graphics=True, capabilities=graphics)
        quality_pending = bool(self.quality_snapshot['choice'] and self.component_graphics.get()
                               and graphics.get('renderer_available'))
        self.component_controls['textures'].configure(state='disabled')
        # Keep old choices switchable even if an optional bundle is unavailable.
        graphics_choice = graphics.get('effects_available') or graphics.get('dlss_available') or self.component_graphics.get()
        self.component_controls['effects'].configure(state='normal' if not self.busy and game and graphics_choice and not graphics.get('unknown') and not self.component_error else 'disabled')
        self.quality_dropdown.configure(state='readonly' if not self.busy and game and
            self.component_graphics.get() and graphics.get('renderer_available') and not self.quality_error else 'disabled')
        self.quality_note.configure(text=self.quality_error or (
            quality.description(self.quality_choice.get()).split(". ")[0] + "." if self.component_graphics.get() else
            "Original EQ2 lighting with enhanced textures and maps."))
        if hasattr(self, "quality_hint"):
            self.quality_hint.text = quality.description(self.quality_choice.get())
        if self.component_graphics.get() and not self.busy:
            self.graphics_settings_note.grid()
        else:
            self.graphics_settings_note.grid_remove()
        loader = self.loader_status(game)
        legacy = self.loader_in_use(loader)
        if not self.busy and graphics.get('installed'):
            self.shortcut = shortcut_spec(graphics.get('shortcut'))
        self.shortcut_button.configure(text="Shortcut: " + shortcut_label(self.shortcut), state='disabled' if self.busy else 'normal')
        upgrading = self.upgrade_pending()
        try:
            game_executable(game)
            valid = True
        except (OSError, ValueError):
            valid = False
        app = self.update_check.get("installer", {})
        offered = app.get("status") == "verified" and app.get("update_available") is True
        problem = self.component_error or self.quality_error or (loader.get("message") if loader.get("unknown") else "")
        self.primary_action = next_action(
            busy=self.busy, updates=self.update_check, saved=self.prepared, game=game, valid=valid,
            graphics=graphics, upgrading=upgrading, pending=component_pending or quality_pending,
            legacy=legacy, problem=problem, paused=self.paused_setup)
        action = self.primary_action
        self.install_button.configure(text=action.label, font=("Georgia", 18 if action.key == "play" else 13, "bold"))
        self.button_state(self.install_button, bool(action.key))
        self.install_label.configure(text=action.title)
        if not self.busy and not self.status_override:
            self.set_message(action.detail)
            self.status_override = False
        if self.busy:
            self.launcher_info.grid_remove()
            self.progress_panel.grid()
        else:
            self.progress_panel.grid_remove()
            self.launcher_info.grid()
        settings = {
            "check": True, "play": valid, "verify": valid and bool(self.prepared),
            "keys": bool(graphics.get("installed")), "legacy": loader.get("installed"),
            "remove": graphics.get("installed") and not graphics.get("unknown") and not graphics.get("installed_newer_app"),
            "repair": valid and not offered and not problem and not graphics.get("unknown")
                      and not graphics.get("installed_newer_app") and bool(graphics.get("available"))
                      and bool(graphics.get("installed") or self.prepared),
        }
        for key, allowed in settings.items():
            self.menu.entryconfigure(self.menu_actions[key], state="normal" if allowed and not self.busy else "disabled")
        self.version_label.configure(text="Launcher " + self.app_version)
        self.app_notice, self.pack_notice = update_messages(self.update_check, self.app_version)

        source = self.update_check.get('dds_source') or self.dds_source or {}
        count = source.get('named_texture_count') or (self.prepared or {}).get('named_textures') or self.release.get('texture_count') or 0
        size = source.get('compressed_download_bytes', 32_652_489_881)
        if 'full_download_bytes' in source:
            repairs = size + sum(chunk['bytes'] for chunk in source.get('inherited_chunks', []))
            grouped = source.get('material_download_bytes', 0)
            description = (f"{count:,} textures · {human_bytes(source['full_download_bytes'])} full download"
                           + (f" · {human_bytes(grouped)} in 1K maps" if grouped else
                              f" · {human_bytes(repairs)} in individual updates"))
        else:
            description = f"{count:,} textures · {human_bytes(size)} download"
        self.pack_description.configure(text=description)
        fresh_source = self.update_check.get('dds_source')
        if fresh_source:
            self.pack_notice = "Latest textures: " + fresh_source['texture_version']
        if self.update_check.get("dds_error"):
            self.pack_notice = self.update_check['dds_error']
        pending = (self.prepared or {}).get('coverage', {}).get('pending_groups', 0)
        total_cache = source.get('reconstructed_local_bytes', 27_143_709_860)
        # The public descriptor describes decoded DDS bytes. This size is the
        # measured cache for this release only. Saved caches report actual bytes.
        if source.get('index',{}).get('sha256') == 'd250eb0a212fe6d4fb0f1ebaa53a40748ac07f9db562dc20215c38b1f77804ec':
            total_cache = 51_187_181_298
        elif source.get('index',{}).get('sha256') == '350b8e031ef84f68ee2f900a48cfc08365b564bd63ae19ab910971a398bc4e81':
            total_cache = 27_143_709_860
        cache_label = f"About {human_bytes(total_cache)} local cache"
        saved_version = (self.prepared or {}).get('texture_version')
        if saved_version and pending:
            storage = human_bytes(self.prepared['stored_bytes']) + ' on disk' if self.prepared.get('stored_bytes') else 'Saved texture cache'
            cache_label = f"{storage} · {pending:,} changed source groups stay original"
        elif saved_version and saved_version == source.get('texture_version'):
            if source.get('material_chunks') and 'packed_maps' not in self.prepared:
                cache_label = "After upgrading, choose Settings → Repair textures to compress saved maps."
            elif self.prepared.get('stored_bytes'):
                cache_label = f"Saved texture cache · {human_bytes(self.prepared['stored_bytes'])} on disk"
            else:
                cache_label = "Saved texture cache"
        # Keep the full-download estimate distinct from actual disk space.
        if saved_version:
            self.pack_versions_label.configure(text="Texture pack   " + saved_version)
            stored = self.prepared.get('stored_bytes')
            self.pack_description.configure(text=f"{count:,} textures" + (f"  ·  {human_bytes(stored)} on disk" if stored else "  ·  Saved locally"))
            if (self.prepared.get("texture_version") == "1.3.6" and not self.prepared.get("compact_cache")
                    and graphics.get("installed_app_version") == self.app_version and not self.busy):
                cache_label = "To finish compression, update all add-ons and choose Settings → Repair textures."
            self.download_label.configure(text=cache_label if pending or cache_label.startswith(("After upgrading", "To finish")) else "")
        else:
            self.pack_versions_label.configure(text="Texture pack   " + str(source.get("texture_version") or texture_version(self.release)))
            self.download_label.configure(text=cache_label if source else "Download size available after checking for updates.")
            if not source:
                self.pack_description.configure(text="Textures and material maps")

    def run_primary(self):
        """A delayed click must never change intent while status is refreshing."""
        if self.busy or not self.primary_action:
            return False
        key = self.primary_action.key
        self.status_override = False
        self.refresh_controls()
        if not key or self.primary_action.key != key:
            return False
        if key == "textures":
            request = dict(self.quality_snapshot) if self.component_graphics.get() and self.quality_snapshot['choice'] else None
            return self._download_latest(auto_install=True, quality_request=request)
        return {"folder": self.choose_game, "app": self.open_app_update, "play": self.launch_game,
                "check": self.check_updates, "install": self.manage_graphics, "upgrade": self.manage_graphics,
                "apply": self.manage_graphics}[key]()

    def repair_textures(self):
        if self.busy:
            return
        if messagebox.askyesno("Repair textures",
                "Check all saved textures and download missing or damaged files? Close EQ2 first. "
                "This can take a while and will also apply saved component choices.", parent=self.root):
            self._download_latest()

    def confirm_remove(self):
        if self.busy:
            return False
        game = self.game.get().strip()
        status = self.graphics_status(game)
        if not status.get("installed") or status.get("unknown") or status.get("installed_newer_app"):
            self.refresh_controls()
            return False
        if not messagebox.askyesno("Uninstall TextureQuest",
                f"Remove the TextureQuest add-on from {game}? Your downloaded textures will stay on disk.",
                default="no", parent=self.root):
            return False
        def remove():
            fresh = self.graphics_status(game)
            if (fresh.get("unknown") or not fresh.get("installed") or fresh.get("installed_newer_app")
                    or fresh.get("installation_revision") != status.get("installation_revision")):
                raise RuntimeError("The installation changed. Check the game folder before removing TextureQuest.")
            if self.loader_in_use(self.loader_status(game)):
                raise RuntimeError("Close the old loader and its active sessions first.")
            return self.graphics_manager.uninstall(game, progress=self.report)
        self.begin("graphics-uninstall", "Removing TextureQuest…", remove)
        return True


    def open_changelog(self):
        dialog = getattr(self, "changelog_dialog", None)
        if dialog is not None and dialog.winfo_exists():
            dialog.lift()
            return dialog
        try:
            try:
                from texturequest_build_pin import CHANGELOG_SHA256
            except ImportError:
                if getattr(sys, "frozen", False):
                    raise ValueError("Installer is missing its changelog build pin")
                CHANGELOG_SHA256 = None
            text, digest = load_changelog(resource("CHANGELOG.md"), self.app_version, CHANGELOG_SHA256)
            self.changelog_dialog = show_changelog(self.root, self.app_version, text,
                                                  self.update_check.get("installer"))
            self.changelog_dialog.changelog_sha256 = digest
            return self.changelog_dialog
        except (OSError, UnicodeError, ValueError) as error:
            self.set_message("Couldn't open the bundled changelog: " + str(error), error=True)
            return None

    def open_app_update(self):
        if self.busy:
            return False
        app = self.update_check.get("installer", {})
        if app.get("status") != "verified" or app.get("update_available") is not True:
            return False
        if not getattr(sys, "frozen", False):
            self.set_message("Automatic app updates are available in the distributed TextureQuest app. Install the latest app once to enable them.", error=True)
            return False
        game = self.game.get().strip()
        remove_loader = self.cache_in_use("legacy_in_use")
        update_manager = self.graphics_manager if self.graphics_manager.legacy_in_use() else self.loader_manager
        if remove_loader:
            status = self.graphics_status(game) if update_manager is self.graphics_manager else self.loader_status(game)
            if status.get("unknown") or not status.get("installed") or status.get("active_sessions", 0):
                self.set_message("Close loaded EQ2 sessions and choose the installed loader's game folder before updating. Saved textures are kept.", error=True)
                return False
            if not messagebox.askyesno("Update TextureQuest",
                    "Uninstall the active hook before replacing this app. "
                    "Continue? Your downloads and game archives are kept. "
                    "The updated app will prepare and refresh the hook automatically.", parent=self.root):
                return False
        app_dir = Path(sys.executable).resolve().parent
        def work():
            from texturequest_self_update import stage_update, launch_updater
            request = stage_update(dict(app), app_dir=app_dir, data_dir=self.state_dir,
                current_version=self.app_version, report=lambda value: self.events.put(("app-update-progress", dict(value))))
            if remove_loader:
                update_manager.uninstall(game)
            if self.cache_in_use("legacy_in_use"):
                raise RuntimeError("The hook is using these app files. Uninstall it and close EQ2 before updating.")
            ready = launch_updater(request)
            if (type(ready) is not dict or ready.get("status") != "helper_ready"
                    or ready.get("request_path") != request.get("request_path") or ready.get("nonce") != request.get("nonce")):
                raise ValueError("The app updater did not confirm the matching restart request. TextureQuest remains open.")
            return ready
        self.begin("app-update", "Downloading and verifying the app update…", work)
        return True

    def remember_pack_version(self):
        return  # DDS preparation has its own versioned receipt; legacy PAK receipts are preserved.

    def show_setup(self, doc):
        step, caption, percent, note = activity.render(doc)
        self.setup_state = doc
        self.setup_tick = time.monotonic()
        self.stage_strip.grid()
        for i, label in enumerate(self.stage_labels):
            label.configure(bg=GREEN if i == step else DARK if i < step else WHITE,
                            fg=DARK if i == step else GREEN if i < step else MUTED)
        if percent is None:
            if str(self.progress.cget('mode')) != 'indeterminate':
                self.progress.configure(mode='indeterminate', maximum=100)
                self.progress.start(15)
        else:
            if str(self.progress.cget('mode')) == 'indeterminate':
                self.progress.stop()
            self.progress.configure(mode='determinate', maximum=100, value=percent)
        self.overall_label.configure(text=caption, fg=GREEN)
        if self.busy == 'watch':
            note = 'In progress in another window. Use that window to pause.  ' + note
        elif doc['task'] == 'Applying textures':
            self.pause_button.configure(text='Finishing…', state='disabled')
        elif self.pause.is_set():
            note = 'Pausing safely. Completed files will be kept.'
        elif self.busy == 'update' and doc['task'] == 'Compressing saved textures':
            self.pause_button.configure(text='Pause setup', state='normal')
        self.set_message(note)

    def follow_setup(self):
        doc = activity.read(self.state_dir)
        if doc is None:
            return False
        if self.busy != 'watch':
            self.busy = 'watch'
            self.pause_button.grid_remove()
            self.refresh_controls()
        self.show_setup(doc)
        return True

    def begin(self, kind, message, action):
        if self.busy:
            return
        self.busy = kind
        self.set_message(message)
        self.refresh_controls()
        self.overall_active = False
        self.last_progress = self.last_overall_progress = 0
        self.overall_label.configure(text="", fg=GREEN)
        if kind in ("download", "update", "install", "app-update"):
            self.progress.configure(mode="determinate", value=0, maximum=100)
            caption = ("App update" if kind == "app-update" else "Overall install" if kind == "install"
                       else "Texture setup" if kind == "update" else "Overall download")
            self.overall_label.configure(text="Checking for other texture operations…" if kind == "update"
                                         else caption + " · Starting…")
        if kind in ("download", "update"):
            self.pause.clear()
            self.progress.configure(mode="determinate", value=0, maximum=100)
            self.pause_button.configure(text="Pause setup", state="normal")
            self.pause_button.grid()
        elif kind not in ("install", "app-update"):
            self.progress.configure(mode="indeterminate")
            self.progress.start(12)
        def work():
            try:
                self.events.put(("done", kind, action()))
            except Exception as error:
                self.events.put(("error", kind, error))
        threading.Thread(target=work, daemon=True).start()

    def report(self, text):
        self.events.put(("progress", str(text)))

    def report_overall(self, message, done, total, completed, files):
        now = time.monotonic()
        if now - self.last_overall_progress > .1 or completed == files or done == 0:
            self.events.put(("overall-progress", message, done, total, completed, files))
            self.last_overall_progress = now

    def finish_progress(self, kind):
        self.progress.configure(value=100)
        objects = self.dds_store.object_rows(self.prepared) if self.prepared else []
        stored = (self.prepared or {}).get('stored_bytes', sum(r['bytes'] for r in objects))
        self.overall_label.configure(text=f"Textures ready · 100% · {len(objects):,} files · {human_bytes(stored)} on disk")

    def inspect(self, game, prepared=None, verify=False):
        if not game:
            return {}, None
        core.validate_game(game)
        if prepared:
            self.dds_store.verify(prepared, full=verify)
        return {}, None

    def choose_game(self):
        folder = filedialog.askdirectory(title="Choose the folder containing EverQuest2.exe and paks", initialdir=self.game.get() or None)
        if folder:
            self.game.set(folder)

    def verify_installation(self, full=True):
        game, prepared = self.game.get().strip(), self.prepared
        if not game:
            self.set_message("Choose your EverQuest II folder first.")
            return
        self.restore_saved_ready()
        prepared = self.prepared
        self.begin("verify", "Checking your game folder and installed textures…", lambda: self.inspect(game, prepared, verify=full))

    def prepare_zip(self, path):
        self.set_message("Choose Install TextureQuest to prepare your files.")

    def download_pack(self):
        self._download_latest()

    def cache_in_use(self, graphics_check="cache_in_use"):
        # Called by download/update workers: never read a Tk variable here.
        # graphics_check names the GraphicsManager test: cache_in_use, downloads_in_use or legacy_in_use.
        manager = getattr(self, "loader_manager", None)
        try:
            return bool(getattr(self, "loader_error", "") or
                        getattr(self, "loader_status_unknown", False) or
                        (manager is not None and manager.cache_in_use()) or
                        getattr(self.graphics_manager, graphics_check)() or
                        (getattr(self, "cache_guard", None) is not None and self.cache_guard()))
        except Exception:
            return True  # Unknown ownership must not authorize deleting/replacing cached files.

    def downloads_in_use(self):
        # Legacy hooks may own old downloads; DDS activation also needs EQ2 closed.
        return self.cache_in_use("downloads_in_use")

    def graphics_selected(self):
        return self.install_mode.get() == "graphics"

    def graphics_status(self, game):
        try:
            return dict(self.graphics_manager.status(game), unknown=False)
        except Exception as error:
            return dict(installed=False, running=False, active_sessions=0, available=False, unknown=True,
                        message="Cannot check Graphics hook: " + str(error), dual_load=False)

    def manage_graphics(self):
        if self.busy or not self.graphics_selected():
            return False
        game = self.game.get().strip()
        status = self.graphics_status(game)
        if not game or not status["available"] or status["unknown"]:
            if status.get('unknown'):
                self.load_components()
            self.set_message(status["message"] if game else "Choose your game folder first.", error=True)
            return False
        try:
            selection = self.selected_components(apply_graphics=True, capabilities=status)
            self.save_components(selection)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
            self.load_components()
            self.set_message(str(error), error=True)
            return False
        quality_request = (dict(self.quality_snapshot) if selection['effects'] and
                           self.quality_snapshot['choice'] else None)
        if self.upgrade_pending():
            self._download_latest(auto_install=True, upgrading=True, selection=selection, quality_request=quality_request)
            return True
        changing = status['installed'] and components.normalize(status.get('components')) != selection
        quality_only = bool(status['installed'] and not changing and quality_request)
        if status["installed"] and not changing and not quality_only:
            self.refresh_controls()
            return False
        if (changing or quality_only) and status.get('installed_newer_app'):
            self.set_message('This hook belongs to a newer TextureQuest app. Update the app before applying component changes.', error=True)
            return False
        if not quality_only and (not self.prepared or not self.release_checked):
            self._download_latest(auto_install=True, selection=selection, quality_request=quality_request)
            return True
        def work():
            if self.loader_in_use(self.loader_status(game)):
                raise RuntimeError("Uninstall Memory hook and close its active sessions first.")
            fresh = self.graphics_status(game)
            if (fresh["unknown"] or fresh["installed"] != status['installed'] or
                    fresh.get('installation_revision') != status.get('installation_revision')):
                raise RuntimeError("Graphics installation state changed. Check status before another action.")
            if fresh["running"] or fresh["active_sessions"]:
                raise RuntimeError("Close the previous graphics-hook sessions first.")
            if quality_only:
                return self.apply_pending_quality(game, quality_request)
            # Verify optional binaries, paths and collisions before removing
            # a working installation. Install repeats this under its lock.
            self.graphics_manager.preflight_components(game, selection)
            if changing:
                # Display-only receipts may describe files that have since
                # disappeared. Validate them before removing a working hook.
                self.dds_store.verify(self.prepared, full=True)
                removed = self.graphics_manager.uninstall(game, progress=self.report, preserve_dlss_controls=True)
                if any(name.casefold() != 'reshade.ini' for name in removed.get('kept', [])):
                    raise ValueError('Changed hook files were kept. Resolve the listed files before installing the new choices.')
            result = self.graphics_manager.install(game, self.prepared, dual_load=False, progress=self.report, shortcut=self.shortcut, components=selection)
            quality_result = self.apply_pending_quality(game, quality_request)
            if quality_result:
                result['message'] += ' ' + quality_result['message']
            if self.prepared.get('distribution') == 'generated-channels-only':
                self.upgrade.complete(game, self.prepared, self.report)
            return result
        self.begin("graphics-quality" if quality_only else "graphics-install",
                   "Applying quality preset…" if quality_only else "Installing Graphics hook…", work)
        return True

    def repair_reshade_shortcuts(self):
        if self.busy: return False
        game = self.game.get().strip()
        if not game:
            self.set_message('Choose your game folder first.', error=True)
            return False
        self.begin('repair-shortcuts', 'Resetting ReShade shortcuts…',
                   lambda: self.graphics_manager.repair_shortcuts(game, progress=self.report))
        return True

    def change_graphics_shortcut(self):
        if self.busy or not self.graphics_selected():return
        dialog=tk.Toplevel(self.root);dialog.title('Texture shortcut');dialog.transient(self.root)
        dialog.configure(bg=WHITE);dialog.resizable(False,False)
        self.label(dialog,'Press a key or key combination.',size=12,bg=WHITE).pack(padx=24,pady=(22,5))
        self.label(dialog,'Ctrl, Alt and Shift are optional. Escape cancels.\nThe shortcut is active only while EQ2 is focused.',size=9,bg=WHITE).pack(padx=24,pady=(0,10))
        error=self.label(dialog,'Current: '+shortcut_label(self.shortcut),size=9,bg=WHITE,wraplength=390)
        error.pack(padx=24,pady=(0,22))
        def capture(event):
            if event.keysym=='Escape':dialog.destroy();return 'break'
            if event.keycode in {16,17,18,91,92,160,161,162,163,164,165}:return 'break'
            try:binding=shortcut_from_tk(event)
            except ValueError as problem:error.configure(text=str(problem));return 'break'
            dialog.destroy();self.apply_graphics_shortcut(binding);return 'break'
        dialog.bind('<KeyPress>',capture);dialog.protocol('WM_DELETE_WINDOW',dialog.destroy)
        dialog.grab_set();dialog.focus_force()

    def apply_graphics_shortcut(self,binding):
        binding=shortcut_spec(binding)
        status=self.graphics_status(self.game.get())
        self.shortcut=binding
        if status.get('installed'):
            game=self.game.get()
            self.begin('graphics-shortcut','Saving shortcut: '+shortcut_label(binding),
                lambda:self.graphics_manager.set_shortcut(game,binding,progress=self.report))
        else:self.shortcut_button.configure(text='Shortcut: '+shortcut_label(binding))

    def loader_status(self, game):
        manager = getattr(self, "loader_manager", None)
        fallback = dict(installed=False, running=False, active_sessions=0, available=False,
                        message=getattr(self, "loader_error", "") or "The background loader is not included in this app build.",
                        unknown=bool(getattr(self, "loader_error", "")))
        if manager is None:
            return fallback
        try:
            value = manager.status(game)
            if (type(value) is not dict or any(type(value.get(key)) is not bool for key in
                    ("installed", "running", "available")) or type(value.get("active_sessions")) is not int
                    or value["active_sessions"] < 0 or type(value.get("message")) is not str):
                raise ValueError("The background loader returned an invalid status.")
            self.loader_status_unknown = False
            return dict(value, unknown=False)
        except Exception as error:
            self.loader_status_unknown = True
            return dict(fallback, message="Cannot check the background loader: " + str(error), unknown=True)

    @staticmethod
    def loader_in_use(status):
        return bool(status.get("unknown") or status["installed"] or status["running"] or status["active_sessions"])

    def require_pak_mode_available(self, game):
        if self.loader_in_use(self.loader_status(game)) or self.cache_in_use():
            raise RuntimeError("Uninstall the background loader and close its active game sessions before replacing PAK files.")

    def install_selected(self):
        return self.manage_graphics()

    def uninstall_legacy_loader(self):
        if self.busy:
            return False
        game = self.game.get().strip()
        status = self.loader_status(game)
        if not game or status.get("unknown") or not status["installed"]:
            self.set_message(status["message"] if status.get("unknown") else "No old Memory hook is installed here.", error=True)
            return False
        def work():
            fresh = self.loader_status(game)
            if fresh.get("unknown") or not fresh["installed"]:
                raise RuntimeError("Memory hook state changed. Check status before uninstalling.")
            self.loader_manager.uninstall(game, progress=self.report)
            final = self.loader_status(game)
            if final.get("unknown") or final["installed"]:
                raise RuntimeError(final["message"] or "Memory hook removal was not confirmed.")
            return dict(final, message="Old Memory hook removed. Close any open EQ2 session before installing Graphics hook.")
        self.begin("loader-uninstall", "Removing old Memory hook…", work)
        return True

    def download_update(self, base_zip=None):
        self._download_latest(base_zip)

    def check_updates(self):
        if self.busy:
            return
        release, app_version, state_dir = self.release, self.app_version, self.state_dir
        minimum = (self.prepared or {}).get('texture_version', '1.3.0')
        def work():
            result = {}
            with ThreadPoolExecutor(max_workers=2) as workers:
                checks = {workers.submit(check_versions, release, app_version, state_dir): 'versions',
                          workers.submit(fetch_dds_source, minimum=minimum): 'source'}
                for future in as_completed(checks):
                    try:
                        if checks[future] == 'versions':
                            partial = future.result()
                        else:
                            partial = {'dds_source': future.result()}
                    except Exception as error:
                        if checks[future] == 'versions':
                            unavailable = {'status': 'unavailable', 'message': str(error) or 'Version check unavailable.'}
                            partial = {'installer': dict(unavailable), 'pack': dict(unavailable)}
                        else:
                            partial = {'dds_error': 'Texture check unavailable. ' + error_message(error)}
                    result.update(partial)
                    self.events.put(('version-progress', partial))
            return result
        self.update_check = {}
        self.begin("check", "Looking for new launcher and texture versions…", work)

    def upgrade_pending(self):
        try:
            return self.upgrade.needed(self.game.get().strip())
        except (OSError, ValueError, KeyError, TypeError):
            return False  # Normal status/install checks explain unknown records.

    def _download_latest(self, base_zip=None, auto_install=False, upgrading=False, selection=None, quality_request=None):
        if self.busy:
            return
        offered = self.update_check.get('installer', {})
        if offered.get('status') == 'verified' and offered.get('update_available') is True:
            self.set_message('Choose Update TextureQuest first. Your add-on and saved textures are kept.')
            return False
        game = self.game.get().strip()
        if not game:
            self.set_message("Choose your game folder first so the texture map can match its stock files.")
            return
        minimum = (self.prepared or {}).get('texture_version', '1.3.0')
        binding = dict(self.shortcut)
        # A normal refresh applies the same umbrella choice as Install/Apply;
        # legacy single-bundle flags must not omit another available bundle.
        try:
            status = self.graphics_status(game)
            if (status.get('unknown') or type(status.get('effects_available')) is not bool
                    or type(status.get('dlss_available')) is not bool):
                raise ValueError(status.get('message') or 'Graphics status is unknown. Saved choices were kept.')
            if selection is None:
                selection = self.selected_components(apply_graphics=True, capabilities=status)
            else:
                selection = components.with_graphics(selection, components.graphics_selected(selection),
                    effects_available=status.get('effects_available'), dlss_available=status.get('dlss_available'))
            self.save_components(selection)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
            self.load_components()
            self.set_message(str(error), error=True)
            return False
        def setup(session):
            from texturequest_setup import prepare_graphics
            choices = core._json(resource('shared-texture-choices.json').read_bytes())
            if (upgrading and status.get('installed') and not status.get('installed_app_version')
                    and self.graphics_manager.legacy_in_use() is True):
                raise ValueError("An older graphics hook is using this cache. Close EQ2 and choose "
                                 "Settings → Uninstall TextureQuest, then install again. The hook was kept.")
            source, prepared = prepare_graphics(game, fetch_dds_source, choices, self.dds_store,
                self.graphics_manager, self.upgrade, minimum=minimum, binding=binding,
                in_use=self.downloads_in_use, auto_install=auto_install, upgrading=upgrading, components=selection,
                report=session.note, overall=session.overall, pause=self.pause.is_set)
            # The automatic app refresh does not pass a request. Only a user's
            # Install/Apply action may consume a saved pending quality choice.
            self.apply_pending_quality(game, quality_request)
            self.dds_source = source
            return self.release, prepared, {}, None
        def work():
            with core._lock(self.state_dir / 'upgrade.lock'):
                with activity.Session(self.state_dir, lambda doc: self.events.put(('setup-progress', doc))) as session:
                    return setup(session)
        self.begin("update", "Checking saved textures and preparing the download…", work)
        return True

    def request_pause(self):
        if self.busy in ("download", "update"):
            self.pause.set()
            self.pause_button.configure(text="Pausing…", state="disabled")
            self.set_message("Pausing safely. Downloaded data will be kept.")

    def install(self):
        return self.manage_graphics()

    def return_to_stock(self):
        self.set_message("Uninstall the graphics hook to stop texture replacement. If you used an old PAK install, restore stock files with the official patcher.")

    def clear_cache(self):
        self.set_message("Saved DDS files are kept for updates and reinstalling. Uninstalling the hook leaves them intact.")

    def poll(self):
        try:
            for event in display_events(self.events):
                if event[0] == 'setup-progress':
                    if self.busy == 'update':
                        self.show_setup(event[1])
                    continue
                if event[0] == "progress":
                    self.set_message(event[1])
                    continue
                if event[0] == 'version-progress':
                    if self.busy == 'check':
                        self.update_check.update(event[1])
                        self.refresh_controls()
                    continue
                if event[0] == "app-update-progress":
                    value = event[1]
                    if self.busy != "app-update" or type(value) is not dict:
                        continue
                    done, total = value.get("done"), value.get("total")
                    if type(done) in (int, float) and type(total) in (int, float) and total > 0 and 0 <= done <= total:
                        percent = min(99.9, 100 * done / total)
                        self.progress.configure(mode="determinate", value=percent, maximum=100)
                        self.overall_label.configure(text=f"App update: {percent:.1f}%")
                    else:
                        self.overall_label.configure(text="App update: " + str(value.get("phase", "preparing")))
                    self.set_message(str(value.get("message") or "Preparing the app update…"))
                    continue
                if event[0] == "download-progress":
                    _, message, done, total = event
                    if not self.overall_active:
                        self.progress.configure(value=100 * done / max(total, 1))
                    if total > 1:
                        self.download_label.configure(text=f"Current file: {100 * done / total:.1f}% · {human_bytes(done)} of {human_bytes(total)}")
                    self.set_message(message)
                    continue
                if event[0] == "overall-progress":
                    _, message, done, total, completed, files = event
                    self.overall_active = True
                    # Commit/final preparation may still fail after the last byte.
                    percent = min(100 * done / max(total, 1), 99.9)
                    self.progress.configure(mode="determinate", value=percent)
                    if message in ('Checking the texture release', 'Verifying replacement textures'):
                        caption = message + ' · installed hook kept until ready'
                    elif message in ('Building local textures', 'Verified cached textures'):
                        caption = f"Local setup: {percent:.1f}% · {completed:,}/{files:,} textures"
                    elif message == 'Checking saved textures':
                        caption = f"Checking saved cache: {completed:,}/{files:,} · downloading differences as found"
                    elif message == 'Downloading custom channels':
                        caption = f"Download: {percent:.1f}% · {human_bytes(done)} of {human_bytes(total)}"
                    else:
                        name = "Overall install" if self.busy == "install" else "Overall download"
                        unit = 'PAKs' if message.lower().endswith('.vpk') else 'DDS files'
                        caption = f"{name}: {percent:.1f}% · {completed}/{files} {unit} · {human_bytes(done)} of {human_bytes(total)}"
                    self.overall_label.configure(text=caption)
                    self.set_message(message)
                    continue
                event_type, kind, value = event
                self.busy = None
                saved_progress = float(self.progress.cget("value"))
                self.progress.stop()
                self.progress.configure(mode="determinate", maximum=100,
                                        value=saved_progress if kind in ("download", "update", "install", "app-update") else 0)
                self.pause_button.grid_remove()
                if kind == 'update':
                    self.setup_state = None
                    self.stage_strip.grid_remove()
                if event_type == "error":
                    conflict = str(value) == 'Another Texture Swapper operation is active'
                    if conflict and self.follow_setup():
                        continue
                    if conflict:
                        self.progress.configure(value=0)
                        self.overall_label.configure(text="Another texture operation is active", fg=GOLD)
                        self.set_message("Wait for the other operation to finish, then try again.")
                    else:
                        if kind in ('update','download','app-update','install'):
                            paused = isinstance(value, Paused)
                            self.paused_setup = paused and kind in ("download", "update")
                            self.overall_label.configure(text="Paused" if paused else "Update stopped", fg=GOLD if paused else ERROR)
                        self.set_message(error_message(value) if isinstance(value, (ConnectionError, TimeoutError, URLError))
                                         else str(value), error=not isinstance(value, Paused))
                    if kind in ("install", "stock") and self.game.get().strip():
                        self.recover_message = str(value)
                        game, prepared = self.game.get().strip(), self.prepared
                        self.begin("recover", str(value), lambda: self.inspect(game, prepared))
                elif kind == "app-update":
                    if type(value) is not dict or value.get("status") != "helper_ready":
                        self.set_message("The app updater did not confirm it is ready. TextureQuest remains open.", error=True)
                    else:
                        self.set_message("Restarting TextureQuest to finish the app update…")
                        self.closing = True
                        self.root.destroy()
                        return
                elif kind == "download":
                    if not self.close_after_pause:
                        self.prepare_zip(value)
                elif kind in ("prepare", "update"):
                    if kind == "update":
                        self.release, self.prepared, self.installed, self.preflight = value
                        self.release_checked = True
                        if self.dds_source:
                            self.update_check["dds_source"] = self.dds_source
                            self.update_check.pop("dds_error", None)
                        self.paused_setup = False
                    else:
                        self.prepared, self.installed, self.preflight = value
                    self.remember_pack_version()
                    if self.update_check.get("pack", {}).get("status") == "verified":
                        self.update_check["pack"]["update_available"] = False
                    pending = self.prepared.get('coverage', {}).get('pending_groups', 0)
                    self.set_message(("Ready to play. " + shortcut_label(self.shortcut) + " switches Original/Upscaled." if
                        self.graphics_status(self.game.get().strip()).get('installed') else
                        "Textures ready. Close EQ2, then install the graphics hook.") +
                        (f" {pending} stock matches need attention; see the preparation receipt." if pending else ""))
                    self.finish_progress("download")
                elif kind == "check":
                    self.update_check = value
                    pack = value["pack"]
                    if pack.get("status") == "verified":
                        if pack_identity(pack["manifest"]) != pack_identity(self.release):
                            self.prepared = self.preflight = None
                        self.release = pack["manifest"]
                        self.release_checked = True
                        self.remember_pack_version()
                    else:
                        self.restore_saved_ready()
                    failures = [channel["message"] for channel in (value["pack"], value["installer"]) if channel.get("status") == "unavailable"]
                    if value.get('dds_error') and not failures:
                        failures.append(value['dds_error'])
                    self.set_message(" ".join(dict.fromkeys(failures)) if failures else
                                     "Version checks complete.", error=bool(failures))
                    self.status_override = bool(failures)
                    offered = value.get('installer', {})
                    if offered.get('status') == 'verified' and offered.get('update_available') is True:
                        self.set_message('Choose Update TextureQuest to restart the launcher. Saved textures are kept.')
                    elif (getattr(self, 'post_update_setup', False) and self.release_checked
                          and offered.get('status') == 'verified' and self.game.get().strip()):
                        # Only a validated app-update startup arms this one-shot
                        # continuation. Ordinary version checks never arm it.
                        self.post_update_setup = False
                        self._download_latest(auto_install=True, upgrading=True)
                        continue
                    if self.release_checked and self.initial_pack:
                        initial, self.initial_pack = self.initial_pack, None
                        self.prepare_zip(initial)
                elif kind in ("verify", "recover"):
                    self.installed, self.preflight = value
                    self.set_message(self.recover_message if kind == "recover" else
                                     "Game folder and saved textures verified." if self.prepared else "Game folder found.",
                                     error=kind == "recover")
                    if kind == "verify" and not self.prepared:
                        self.status_override = False
                elif event_type == "done" and kind == "install":
                    self.installed = value
                    self.remember_pack_version()
                    self.set_message("TextureQuest is ready. The graphics hook uses individual DDS files.")
                    self.finish_progress("install")
                    self.show_install_success()
                elif kind in ("graphics-install", "graphics-uninstall", "graphics-shortcut", "graphics-quality", "repair-shortcuts"):
                    self.set_message(value["message"])
                elif kind in ("loader-install", "loader-uninstall"):
                    self.set_message(value["message"] or
                        ("Background loader installed. It automatically detects future EverQuest II sessions; your open game session is unchanged."
                         if value["installed"] else "Background loader uninstalled. Any active game session keeps its textures until it exits."))
                elif kind == "stock":
                    self.installed = value
                    guidance = "Run the official EQ2 patcher to restore the original textures. Modified bytes remain until the patcher replaces them."
                    self.set_message(guidance)
                    messagebox.showinfo("Next: run the official patcher", guidance, parent=self.root)
                elif kind == "clear":
                    self.prepared = self.preflight = None
                    self.set_message("Downloaded files cleared. Game textures and installation records were kept.")
                self.refresh_controls()
                if self.close_after_pause and not self.busy:
                    self.closing = True
                    self.root.destroy()
                    return
        except queue.Empty:
            pass
        if getattr(self, 'setup_state', None) and time.monotonic() - self.setup_tick >= 1:
            if self.busy == 'watch':
                if not self.follow_setup():
                    self.busy = self.setup_state = None
                    self.stage_strip.grid_remove()
                    self.progress.stop()
                    self.progress.configure(mode='determinate', value=0)
                    self.overall_label.configure(text='The other texture operation has ended.')
                    self.restore_saved_ready()
                    self.refresh_controls()
                    self.check_updates()
            elif self.busy == 'update':
                self.show_setup(self.setup_state)
        if (not self.busy and
                time.monotonic() - getattr(self, "last_loader_refresh", 0) >= 2):
            self.last_loader_refresh = time.monotonic()
            self.refresh_controls()
        if not self.closing:
            self.root.after(100 if self.events.empty() else 10, self.poll)

    def close(self):
        if self.busy == 'watch':
            self.closing = True
            self.root.destroy()
        elif self.busy in ("download", "update"):
            self.close_after_pause = True
            self.request_pause()
        elif self.busy:
            self.set_message("Please let this operation finish before closing. Your progress is being recorded.")
        else:
            self.closing = True
            self.root.destroy()


class LocalBuildInstallUI:
    """Explicit packaged CLI install intent, using the normal updater engine."""
    def __init__(self, root, archive, install_dir):
        self.root, self.archive, self.install_dir = root, archive, install_dir
        self.events = queue.Queue()
        self.started = self.busy = self.closing = False
        root.title("TextureQuest — Install local build")
        root.geometry("620x220")
        root.minsize(540, 200)
        root.configure(bg=BG)
        body = tk.Frame(root, bg=BG, padx=24, pady=20)
        body.pack(fill="both", expand=True)
        tk.Label(body, text="Install local build " + APP_VERSION, bg=BG, fg=INK,
                 font=("Segoe UI", 17, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text=str(install_dir), bg=BG, fg=MUTED, anchor="w",
                 wraplength=560).pack(fill="x", pady=(6, 12))
        self.status = tk.Label(body, text="Preparing local installation…", bg=BG, fg=INK,
                               anchor="w", justify="left", wraplength=560)
        self.status.pack(fill="x")
        self.progress = ttk.Progressbar(body, mode="indeterminate")
        self.progress.pack(fill="x", pady=(12, 8))
        self.close_button = ttk.Button(body, text="Close", command=self.close)
        self.close_button.pack(side="right")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after_idle(self.start)
        root.after(100, self.poll)

    def start(self):
        if self.started:
            return
        self.started = self.busy = True
        self.close_button.configure(state="disabled")
        self.progress.start(12)
        def work():
            try:
                from texturequest_self_update import stage_local_build_install, launch_updater
                request = stage_local_build_install(self.archive, app_dir=self.install_dir, running_version=APP_VERSION,
                    report=lambda value: self.events.put(("progress", dict(value))))
                ready = launch_updater(request)
                self.events.put(("ready", request, ready))
            except Exception as error:
                self.events.put(("error", str(error) or type(error).__name__))
        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == "progress":
                    value = event[1]
                    self.status.configure(text=str(value.get("message") or "Preparing local installation…"))
                    done, total = value.get("done", 0), value.get("total", 0)
                    if type(done) is int and type(total) is int and total > 0:
                        self.progress.stop()
                        self.progress.configure(mode="determinate", maximum=total, value=max(0, min(done, total)))
                elif event[0] == "ready":
                    request, ready = event[1:]
                    if (not isinstance(request, dict) or not isinstance(ready, dict)
                            or ready.get("status") != "helper_ready"
                            or not request.get("nonce") or not request.get("request_path")
                            or any(ready.get(key) != value for key, value in request.items())):
                        self.events.put(("error", "The updater did not confirm this local installation. The installed app was kept."))
                        continue
                    self.status.configure(text="Restarting TextureQuest; saved textures and settings are kept.")
                    self.closing = True
                    # Only this actual candidate GUI exits. The retained helper
                    # parent handle must signal before any target root moves.
                    self.root.destroy()
                    return
                elif event[0] == "error":
                    self.busy = False
                    self.progress.stop()
                    self.status.configure(text="Local installation stopped: " + event[1], fg=ERROR)
                    self.close_button.configure(state="normal")
        except queue.Empty:
            pass
        if not self.closing:
            self.root.after(100, self.poll)

    def close(self):
        if self.busy:
            self.status.configure(text="Please let verification and the safe restart finish.")
            return
        self.closing = True
        self.root.destroy()


def finish_app_update_startup(app, request, nonce, *, failed=False, smoke_test=False):
    """Acknowledge only an initialized visible app; rollback notices never ack."""
    app.root.update_idletasks()
    if not smoke_test and not app.root.winfo_viewable():
        app.root.after(100, lambda: finish_app_update_startup(app, request, nonce, failed=failed))
        return
    try:
        from texturequest_self_update import acknowledge_startup, failure_message
        if failed:
            app.set_message(failure_message(request, nonce), error=True)
        else:
            acknowledge_startup(request, nonce, app_dir=Path(sys.executable).resolve().parent,
                data_dir=app.state_dir, version=app.app_version)
            app.set_message("App updated to " + app.app_version + ". Your saved textures and settings were kept. "
                            "Open What's new for this app's changes.")
            if not smoke_test:
                app.post_update_setup = True
                app.root.after(200, app.check_updates)
                if getattr(sys, "frozen", False):
                    from texturequest_self_update import start_cleanup
                    start_cleanup(Path(sys.executable).resolve().parent, app.state_dir, app.app_version,
                                  acknowledged=(request, nonce))
    except Exception as error:
        app.set_message("The app update could not be confirmed: " + str(error), error=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="TextureQuest portable installer")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--game-dir", type=Path)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--verify-release-access", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--verify-runtime", type=Path, help=argparse.SUPPRESS)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--apply-app-update", type=Path, help=argparse.SUPPRESS)
    modes.add_argument("--app-update-ack", type=Path, help=argparse.SUPPRESS)
    modes.add_argument("--app-update-failed", type=Path, help=argparse.SUPPRESS)
    modes.add_argument("--install-build", type=Path, metavar="ZIP", help="Install this packaged local build into an existing portable app")
    parser.add_argument("--install-dir", type=Path, help="Existing portable TextureQuest folder for --install-build")
    parser.add_argument("--update-nonce", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    texturequest_network.configure_https()
    if args.verify_release_access:
        # A packaged, read-only connectivity test for the two real channels.
        try:
            manifest = core._json(resource('release-manifest.json').read_bytes())
            result = check_versions(manifest, APP_VERSION)
            source = fetch_dds_source(minimum=texture_version(manifest))
            if (any(result[k].get('status') != 'verified' for k in ('pack','installer')) or
                    source['texture_version'] != result['pack']['version']):
                raise SystemExit(1)
        except Exception:
            raise SystemExit(1)
        return
    if args.install_build:
        if (not args.install_dir or args.data_dir or args.game_dir or args.pack or args.verify_runtime
                or args.update_nonce or args.smoke_test):
            parser.error("Local installation requires --install-dir and cannot combine other operations or custom data")
        if not getattr(sys, "frozen", False):
            parser.error("Local-build installation requires the packaged TextureQuest app")
        root = tk.Tk()
        LocalBuildInstallUI(root, args.install_build, args.install_dir)
        root.mainloop()
        return 0
    if args.install_dir:
        parser.error("--install-dir requires --install-build")
    update_mode = args.apply_app_update or args.app_update_ack or args.app_update_failed
    if bool(update_mode) != bool(args.update_nonce):
        parser.error("App update requests require their matching nonce")
    if args.apply_app_update:
        if args.data_dir or args.game_dir or args.pack or args.verify_runtime:
            parser.error("The app updater helper cannot run a GUI or another operation")
        from texturequest_self_update import apply_update
        return apply_update(args.apply_app_update, args.update_nonce, smoke_test=args.smoke_test)
    if update_mode and args.verify_runtime:
        parser.error("App update startup cannot run the runtime verifier")
    if args.verify_runtime:
        from texturequest_runtime_check import run
        try:
            run(args.verify_runtime)
        except Exception:
            # The receipt contains the failure. A windowed frozen executable
            # must exit nonzero instead of blocking a publisher on a crash dialog.
            raise SystemExit(1)
        return
    root = tk.Tk()
    app = TextureQuestApp(root, args.data_dir, args.game_dir, args.pack,
        startup_check=not args.smoke_test and not bool(update_mode))
    if args.app_update_ack or args.app_update_failed:
        root.after_idle(lambda: finish_app_update_startup(app, args.app_update_ack or args.app_update_failed,
            args.update_nonce, failed=bool(args.app_update_failed), smoke_test=args.smoke_test))
    elif getattr(sys, "frozen", False) and not args.smoke_test and not args.data_dir:
        # Retry if the previous session ended before its helper released the files.
        from texturequest_self_update import start_cleanup
        start_cleanup(Path(sys.executable).resolve().parent, app.state_dir, app.app_version)
    if args.smoke_test:
        root.update_idletasks()
        root.withdraw()
        def smoke():
            root.update_idletasks()
            # Verify that the frozen decoder can play the bundled clip offline.
            from texturequest_video import Video, CanvasOutput, FPS, FRAME_COUNT
            with Video() as video:
                first = video.pixels(960, 320)
                for _ in range(12):
                    video.next()
                assert (first != video.pixels(960, 320)).any()
                CanvasOutput()((app.banner.winfo_id(), 0, 0, 960, 320), first)
            total = sum(row['bytes'] for row in app.release['archives']) or 1000
            files = len(app.release['archives']) or 100
            app.busy = "update"
            app.events.put(("overall-progress", "Downloading fixture.dds", total // 2, total, files // 2, files))
            app.events.put(("download-progress", "Current file commit", 0, 1))
            app.poll()
            overall_download = float(app.progress.cget("value"))
            assert 49.9 < overall_download < 50.1 and "Overall download" in app.overall_label.cget("text")
            app.busy = "install"
            app.events.put(("overall-progress", "Installing graphics hook", total // 4, total, files // 4, files))
            app.poll()
            overall_install = float(app.progress.cget("value"))
            assert 24.9 < overall_install < 25.1 and "Overall install" in app.overall_label.cget("text")
            assert str(app.progress.cget("mode")) == "determinate"
            app.busy = None
            assert app.changelog_button.cget("state") != "disabled"
            app.changelog_button.invoke()
            notes = app.changelog_dialog
            assert notes.winfo_exists() and notes.changelog_text.cget("state") == "disabled"
            notes_text = notes.changelog_text.get("1.0", "end-1c")
            assert "## " + app.app_version in notes_text and root.grab_current() is None
            changelog_smoke = {"version": app.app_version, "sha256": notes.changelog_sha256,
                "current_entry": "## " + app.app_version, "title": notes.title(),
                "button": app.changelog_button.cget("text"), "read_only": True,
                "scrollable": bool(notes.changelog_text.cget("yscrollcommand")), "nonmodal": True}
            notes.destroy()
            quality_options = list(app.quality_dropdown.cget('values'))
            assert quality_options == [*quality.NAMES, quality.CUSTOM]
            quality_smoke = {'label': 'Quality preset', 'choices': quality_options,
                'selected': app.quality_choice.get(), 'fresh_default': quality.contract()['default'],
                'custom_means': 'Effective settings differ from all four presets',
                'applies_only_on_install_or_apply': True,
                'contract_sha256': hashlib.sha256(resource('quality-presets.json').read_bytes()).hexdigest()}
            import texturequest_compact as compact
            compact_rows = len(compact._index()) // compact.RECORD.size
            receipt = {"version": app.app_version, "texture_version": texture_version(app.release),
                       "compact_cache": compact_rows,
                       "changelog": changelog_smoke,
                       "banner_animation": True,
                       "video_fps": FPS, "video_frames": FRAME_COUNT,
                       "quality_presets": quality_smoke,
                       "app_update_status": app.app_notice, "texture_update_status": app.pack_notice,
                       "title": root.title(), "game": app.game.get(),
                       "install_enabled": app.install_button.cget("state") != "disabled", "primary_button": app.install_button.cget("text"),
                       "width": root.winfo_width(), "height": root.winfo_height(), "release_sha256": core._digest(app.release),
                       "scrollable_body": False,
                       "overall_download_progress": overall_download, "overall_install_progress": overall_install,
                       "overall_progress_label": app.overall_label.cget("text"), "current_file_keeps_overall": True,
                       "launch_enabled": app.primary_action.key == "play",
                       "sideload_enabled": False,
                       "game_files_touched": False, "interface": "texturequest-compact-launcher", "explorer": False}
            (app.state_dir / "ui-smoke.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
            root.destroy()
        root.after(1000, smoke)
    root.mainloop()


if __name__ == "__main__":
    raise SystemExit(main())
