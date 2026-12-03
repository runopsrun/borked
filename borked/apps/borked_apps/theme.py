"""borked theme — list, apply, and install Hyprland themes.

A theme is one directory holding colors.lua (what hyprland.lua requires),
wallpaper.png, waybar.css, wofi.css, and hyprlock.conf. The six shipped
themes live under /usr/share/borked/hypr/themes. `apply` copies a theme
into ~/.config/hypr/ (plus waybar and wofi style.css) and reloads a
running session. `install` fetches an extra theme from the project repo.
"""

from __future__ import annotations

import argparse
from contextlib import ExitStack
import fcntl
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from borked_apps.install import InstallError, user_home
from borked_apps.voice import (
    THEME_APPLIED,
    THEME_CHOICE,
    THEME_INSTALLED,
    THEME_PRESENT,
    THEME_USAGE,
    say,
)

UA = "borked-theme"
SYSTEM_THEMES = Path("/usr/share/borked/hypr/themes")
SYSTEM_SHARE = Path("/usr/share/borked/hypr")

# The files a theme is made of. colors.lua and wallpaper.png are required.
THEME_FILES = ("colors.lua", "wallpaper.png", "waybar.css", "wofi.css", "hyprlock.conf")

# Extra themes `borked theme install` knows how to fetch. They are not in
# the base image; the current files are pulled from the project repo, like
# the script and GitHub-release catalog apps. Not pinned, not signed.
EXTRA_THEMES = {
    "dracula": {"label": "Dracula", "blurb": "Vampire purple. Old reliable."},
    "rose-pine": {"label": "Rosé Pine", "blurb": "Soft, warm, faintly pastel."},
    "everforest": {"label": "Everforest", "blurb": "Mossy green, low contrast."},
}
EXTRA_URL = (
    "https://raw.githubusercontent.com/runopsrun/borked/"
    "main/borked/branding/hypr/themes-extra"
)


def run(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="borked theme",
        description="List, apply, and install Hyprland themes.",
        add_help=False,
    )
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("name", nargs="?")
    if argv[:1] == ["apply"] and len(argv) == 2:
        argv = argv[1:]
    args = parser.parse_args(argv)

    if args.help:
        print(THEME_USAGE, end="")
        return 0
    try:
        if args.install:
            return _install(args.name)
        if args.name:
            return _apply(args.name)
        if args.list or not sys.stdin.isatty():
            return _list()
        return _menu()
    except InstallError as exc:
        print(f"borked theme: {exc}")
        return 1
    except OSError as exc:
        print(f"borked theme: {exc}")
        return 1


def _home() -> Path:
    home = user_home()
    if home is None:
        raise InstallError("themes live in your home. Run `borked theme` as yourself.")
    return home


def _config() -> Path:
    return _home() / ".config"


def _user_themes() -> Path:
    return _config() / "hypr" / "themes"


def _active_id() -> str | None:
    marker = _config() / "hypr" / "theme-active"
    if not marker.is_file():
        return None
    value = marker.read_text().strip()
    return value or None


def _known_themes() -> list[dict]:
    """Shipped themes plus any installed in the user's home, in order."""
    ordered: list[str] = []
    entries: dict[str, dict] = {}
    for base in (SYSTEM_THEMES, _user_themes()):
        index = base / "index.json"
        if index.is_file():
            try:
                for item in json.loads(index.read_text()):
                    name = item.get("id")
                    if name and name not in entries:
                        entries[name] = item
                        ordered.append(name)
            except (ValueError, OSError):
                pass
        if base.is_dir():
            for child in sorted(base.iterdir()):
                name = child.name
                if (child / "colors.lua").is_file() and name not in entries:
                    entries[name] = {"id": name, "label": name, "blurb": ""}
                    ordered.append(name)
    return [entries[name] for name in ordered]


def _theme_dir(name: str) -> Path:
    user = _user_themes() / name
    if (user / "colors.lua").is_file():
        return user
    system = SYSTEM_THEMES / name
    if (system / "colors.lua").is_file():
        return system
    raise InstallError(f"no theme named {name!r}. Try `borked theme --list`.")


def _wallpaper_path(directory: Path) -> Path:
    wallpaper = directory / "wallpaper.png"
    if not wallpaper.is_file():
        raise InstallError(f"{directory} has no wallpaper.png")
    return wallpaper


def _hyprpaper_conf(wallpaper: Path) -> str:
    return (
        "splash = false\n\n"
        "wallpaper {\n"
        "    monitor =\n"
        f"    path = {wallpaper}\n"
        "    fit_mode = cover\n"
        "}\n"
    )


def _apply(name: str) -> int:
    directory = _theme_dir(name)
    wallpaper = _wallpaper_path(directory)
    hypr = _config() / "hypr"
    waybar = _config() / "waybar"
    wofi = _config() / "wofi"

    files = {
        hypr / "theme.lua": (directory / "colors.lua").read_bytes(),
        hypr / "hyprpaper.conf": _hyprpaper_conf(wallpaper).encode(),
    }
    lock = directory / "hyprlock.conf"
    if lock.is_file():
        files[hypr / "hyprlock.conf"] = lock.read_text().replace("%WALLPAPER%", str(wallpaper)).encode()
    for source, dest in (("waybar.css", waybar / "style.css"), ("wofi.css", wofi / "style.css")):
        if (directory / source).is_file():
            files[dest] = (directory / source).read_bytes()
    files[hypr / "theme-active"] = (name + "\n").encode()

    hypr.mkdir(parents=True, exist_ok=True)
    with (hypr / ".theme.lock").open("a") as guard, ExitStack() as cleanup:
        fcntl.flock(guard, fcntl.LOCK_EX)
        staged = []
        for path, content in files.items():
            dest = path.resolve()  # Keep user configuration symlinks intact.
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = Path(cleanup.enter_context(tempfile.TemporaryDirectory(dir=dest.parent)))
            previous = None
            if dest.exists():
                previous = tmp / "previous"
                shutil.copy2(dest, previous)
            new = tmp / "new"
            new.write_bytes(content)
            if previous:
                shutil.copymode(previous, new)
            staged.append((dest, new, previous))

        changed = []
        try:
            for dest, new, previous in staged:
                new.replace(dest)
                changed.append((dest, previous))
        except OSError:
            for dest, previous in reversed(changed):
                if previous is None:
                    dest.unlink()
                else:
                    previous.replace(dest)
            raise
        _reload()
    print(say(THEME_APPLIED, name=name, label=_label(name)))
    return 0


def _label(name: str) -> str:
    for entry in _known_themes():
        if entry["id"] == name:
            return entry.get("label") or name
    return EXTRA_THEMES.get(name, {}).get("label", name)


def _reload() -> None:
    if shutil.which("hyprctl") is None:
        print("Hyprland is not running here. The theme applies at next login.")
        return
    subprocess.run(["hyprctl", "reload"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(
        ["pkill", "-SIGUSR2", "-x", "waybar"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["pkill", "-x", "hyprpaper"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["hyprctl", "dispatch", "exec", "hyprpaper"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _list() -> int:
    active = _active_id()
    if not _known_themes():
        print("No themes. That's not supposed to happen.")
        return 1
    for entry in _known_themes():
        mark = " *" if entry["id"] == active else "  "
        print(f"{mark} {entry['id']:<12} {entry.get('label', '')}")
    return 0


def _menu() -> int:
    themes = _known_themes()
    if not themes:
        print("No themes. That's not supposed to happen.")
        return 1
    active = _active_id()
    print("Themes. Pick one. Esc is the coward's move.")
    for i, entry in enumerate(themes, 1):
        mark = "*" if entry["id"] == active else " "
        print(f"  [{mark}] {i}. {entry.get('label', entry['id'])} — {entry.get('blurb', '')}")
    print("Or: borked theme install <name> for more.")
    try:
        choice = input(say(THEME_CHOICE) + " ").strip()
    except EOFError:
        return 0
    if not choice:
        return 0
    try:
        index = int(choice) - 1
    except ValueError:
        print(f"borked theme: {choice} is not a number.")
        return 2
    if not 0 <= index < len(themes):
        print(f"borked theme: {choice} is not on the list.")
        return 2
    return _apply(themes[index]["id"])


def _install(name: str | None) -> int:
    if not name:
        print("borked theme install <name>. Available: " + ", ".join(sorted(EXTRA_THEMES)))
        return 2
    if name not in EXTRA_THEMES:
        raise InstallError(f"{name!r} is not a theme I know. Available: {', '.join(sorted(EXTRA_THEMES))}")
    target = _user_themes() / name
    if (target / "colors.lua").is_file():
        print(say(THEME_PRESENT, name=name))
        return _apply(name)
    target.mkdir(parents=True, exist_ok=True)
    for filename in THEME_FILES:
        _fetch(name, filename, target / filename)
    print(say(THEME_INSTALLED, name=name, label=EXTRA_THEMES[name]["label"]))
    if sys.stdin.isatty():
        answer = input(f"Apply {EXTRA_THEMES[name]['label']} now? [y/N]: ").strip().lower()
        if answer in ("y", "yes"):
            return _apply(name)
    return 0


def _fetch(name: str, filename: str, dest: Path) -> None:
    url = f"{EXTRA_URL}/{name}/{filename}"
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    dest.write_bytes(data)
