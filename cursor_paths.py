"""Locate Cursor installation (custom path, registry, defaults)."""
from __future__ import annotations

import configparser
import os
import platform
import sys
from pathlib import Path
from typing import List, Optional

from new_signup import get_user_documents_path


def _config_file() -> Path:
    return Path(get_user_documents_path()) / ".cursor-free-vip" / "config.ini"


def _ensure_config() -> configparser.ConfigParser:
    cfg = configparser.ConfigParser()
    path = _config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        cfg.read(path, encoding="utf-8")
    return cfg


def resolve_cursor_app_dir(input_path: str | Path) -> Optional[Path]:
    """Resolve user-selected path to resources/app (supports exe, install root, or app dir)."""
    p = Path(input_path).expanduser()
    if not p.exists():
        return None
    if p.is_file():
        name = p.name.lower()
        if name in ("cursor.exe", "cursor"):
            p = p.parent
        elif name == "main.js":
            p = p.parent.parent if p.parent.name == "out" else p.parent
        elif name == "package.json":
            p = p.parent

    candidates = [
        p,
        p / "resources" / "app",
        p / "Resources" / "app",
        p / "Cursor.app" / "Contents" / "Resources" / "app",
        p / "Contents" / "Resources" / "app",
    ]
    for c in candidates:
        if _is_valid_app_dir(c):
            return c.resolve()
    return None


def _is_valid_app_dir(p: Path) -> bool:
    if not p.is_dir():
        return False
    if (p / "package.json").is_file():
        return True
    if (p / "app.asar").is_file():
        return True
    return False


def win_candidate_bases() -> List[Path]:
    bases: List[Path] = []
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        bases.extend(
            [
                Path(local) / "Programs" / "Cursor" / "resources" / "app",
                Path(local) / "Programs" / "cursor" / "resources" / "app",
            ]
        )
    for key in ("ProgramFiles", "ProgramFiles(x86)"):
        prog = os.environ.get(key, "")
        if prog:
            bases.extend(
                [
                    Path(prog) / "Cursor" / "resources" / "app",
                    Path(prog) / "cursor" / "resources" / "app",
                ]
            )
    return bases


def win_bases_from_registry() -> List[Path]:
    if sys.platform != "win32":
        return []
    bases: List[Path] = []
    try:
        import winreg
    except ImportError:
        return bases

    roots = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (
            winreg.HKEY_LOCAL_MACHINE,
            r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        ),
    ]
    for hive, sub in roots:
        try:
            parent = winreg.OpenKey(hive, sub)
        except OSError:
            continue
        i = 0
        while True:
            try:
                child_name = winreg.EnumKey(parent, i)
                i += 1
            except OSError:
                break
            try:
                ck = winreg.OpenKey(parent, child_name)
                display = winreg.QueryValueEx(ck, "DisplayName")[0]
            except OSError:
                continue
            if "cursor" not in str(display).lower():
                continue
            install_dir = ""
            try:
                install_dir = winreg.QueryValueEx(ck, "InstallLocation")[0] or ""
            except OSError:
                pass
            install_dir = install_dir.strip().strip('"')
            if not install_dir:
                try:
                    icon = winreg.QueryValueEx(ck, "DisplayIcon")[0]
                    install_dir = str(Path(icon.split(",")[0].strip('"')).parent)
                except OSError:
                    pass
            if install_dir:
                cand = Path(install_dir) / "resources" / "app"
                if cand.is_dir():
                    bases.append(cand)
    return bases


def candidate_cursor_bases() -> List[Path]:
    seen = set()
    out: List[Path] = []
    for p in list_candidate_paths():
        key = str(p).lower()
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def list_candidate_paths() -> List[Path]:
    out: List[Path] = []
    custom = get_saved_cursor_app_dir()
    if custom:
        out.append(custom)
    if sys.platform == "win32":
        out.extend(win_candidate_bases())
        out.extend(win_bases_from_registry())
    elif sys.platform == "darwin":
        out.append(Path("/Applications/Cursor.app/Contents/Resources/app"))
    else:
        out.extend(
            [
                Path("/opt/Cursor/resources/app"),
                Path("/usr/share/cursor/resources/app"),
            ]
        )
    return out


def find_cursor_app_dir() -> Optional[Path]:
    for base in candidate_cursor_bases():
        if _is_valid_app_dir(base):
            return base.resolve()
    return None


def get_saved_cursor_app_dir() -> Optional[Path]:
    cfg = _ensure_config()
    section = {"Windows": "WindowsPaths", "Darwin": "MacPaths", "Linux": "LinuxPaths"}.get(
        platform.system(), "WindowsPaths"
    )
    if cfg.has_section(section) and cfg.has_option(section, "cursor_path"):
        raw = cfg.get(section, "cursor_path").strip()
        if raw:
            resolved = resolve_cursor_app_dir(raw)
            if resolved:
                return resolved
            p = Path(raw)
            if _is_valid_app_dir(p):
                return p.resolve()
    return None


def save_cursor_app_dir(app_dir: Path, translator=None) -> Path:
    """Persist resources/app directory to config.ini."""
    app_dir = app_dir.resolve()
    if not _is_valid_app_dir(app_dir):
        raise ValueError(f"Invalid Cursor app directory: {app_dir}")

    cfg = _ensure_config()
    section = {"Windows": "WindowsPaths", "Darwin": "MacPaths", "Linux": "LinuxPaths"}.get(
        platform.system(), "WindowsPaths"
    )
    if not cfg.has_section(section):
        cfg.add_section(section)
    cfg.set(section, "cursor_path", str(app_dir))
    with open(_config_file(), "w", encoding="utf-8") as f:
        cfg.write(f)
    return app_dir


def get_cursor_app_dir(translator=None) -> Path:
    """Return validated Cursor resources/app path or raise OSError."""
    found = find_cursor_app_dir()
    if found:
        return found
    msg = (
        translator.get("config.cursor_path_not_found")
        if translator
        else "未找到 Cursor 安装目录，请在设置中手动选择 Cursor 安装路径（含 Cursor.exe 的文件夹或 resources/app）"
    )
    raise OSError(msg)


def pick_cursor_app_dir_with_gui(parent=None, translator=None) -> Optional[Path]:
    import tkinter as tk
    from tkinter import filedialog, messagebox

    root = parent or tk.Tk()
    owns_root = parent is None
    if owns_root:
        root.withdraw()

    path = filedialog.askdirectory(
        title=translator.get("config.pick_cursor_dir") if translator else "选择 Cursor 安装目录",
        parent=root if not owns_root else None,
    )
    if owns_root:
        root.destroy()
    if not path:
        return None

    resolved = resolve_cursor_app_dir(path)
    if not resolved:
        messagebox.showerror(
            "Cursor Free VIP",
            translator.get("config.cursor_dir_invalid") if translator else "无法识别为 Cursor 安装目录",
        )
        return None
    try:
        save_cursor_app_dir(resolved, translator)
    except Exception as exc:
        messagebox.showerror("Cursor Free VIP", str(exc))
        return None
    return resolved
