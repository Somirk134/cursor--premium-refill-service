"""
Read / patch JS files inside Cursor install dir (loose files or app.asar).
"""
from __future__ import annotations

import io
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Union

from asar import AsarArchive, create_archive, extract_archive

WORKBENCH_REL = Path("out/vs/workbench/workbench.desktop.main.js")
MAIN_JS_REL = Path("out/main.js")

EMOJI = {"SUCCESS": "✅", "ERROR": "❌", "INFO": "ℹ️", "WARNING": "⚠️"}


def _normalize_rel(path: Union[str, Path]) -> Path:
    return Path(str(path).replace("\\", "/"))


def get_asar_path(base_path: Union[str, Path]) -> Path:
    return Path(base_path) / "app.asar"


def list_asar_files(asar_path: Path) -> List[Path]:
    with AsarArchive(asar_path, "r") as archive:
        return list(archive.list())


def find_resource_in_cursor_app(base_path: Union[str, Path], filename: str) -> Path:
    """Find product.json / package.json on disk or inside app.asar."""
    base = Path(base_path)
    disk = base / filename
    if disk.is_file():
        return Path(filename)
    asar_path = get_asar_path(base)
    if not asar_path.is_file():
        raise FileNotFoundError(f"{filename} not found under {base}")
    with AsarArchive(asar_path, "r") as archive:
        for p in archive.list():
            if p.name == filename:
                return _normalize_rel(p)
    raise FileNotFoundError(f"{filename} not found inside {asar_path}")


def read_app_resource_text(base_path: Union[str, Path], rel: Path) -> str:
    rel = _normalize_rel(rel)
    return read_app_js(base_path, rel) if rel.suffix == ".js" else _read_text_resource(base_path, rel)


def _read_text_resource(base_path: Union[str, Path], rel: Path) -> str:
    base = Path(base_path)
    disk = base / rel
    if disk.is_file():
        return disk.read_text(encoding="utf-8", errors="ignore")
    asar_path = get_asar_path(base)
    with AsarArchive(asar_path, "r") as archive:
        return archive.read(rel).decode("utf-8", errors="ignore")


def write_app_resource_text(
    base_path: Union[str, Path], rel: Path, content: str, translator=None
) -> None:
    rel = _normalize_rel(rel)
    base = Path(base_path)
    disk = base / rel
    if disk.is_file():
        _write_loose_file(base, rel, content, translator)
    else:
        _write_inside_asar(base, rel, content, translator)


def read_app_json(base_path: Union[str, Path], filename: str) -> dict:
    import json

    rel = find_resource_in_cursor_app(base_path, filename)
    text = _read_text_resource(base_path, rel)
    return json.loads(text)


def write_app_json(
    base_path: Union[str, Path], filename: str, data: dict, translator=None
) -> None:
    import json

    rel = find_resource_in_cursor_app(base_path, filename)
    content = json.dumps(data, indent=2, ensure_ascii=False)
    write_app_resource_text(base_path, rel, content, translator)


def find_js_in_cursor_app(base_path: Union[str, Path], leaf_name: str) -> Path:
    """
    Resolve path relative to Cursor app root (inside asar or on disk).
    leaf_name: e.g. workbench.desktop.main.js or main.js
    """
    base = Path(base_path)
    preferred = []
    if leaf_name == "workbench.desktop.main.js":
        preferred = [WORKBENCH_REL]
    elif leaf_name == "main.js":
        preferred = [MAIN_JS_REL, Path("main.js")]

    for rel in preferred:
        disk = base / rel
        if disk.is_file():
            return _normalize_rel(rel)

    asar_path = get_asar_path(base)
    if not asar_path.is_file():
        raise FileNotFoundError(
            f"Neither loose {leaf_name} nor {asar_path} found under {base}"
        )

    with AsarArchive(asar_path, "r") as archive:
        matches = [p for p in archive.list() if p.name == leaf_name]
        if not matches:
            raise FileNotFoundError(f"{leaf_name} not found inside {asar_path}")
        if len(matches) == 1:
            return _normalize_rel(matches[0])
        for rel in preferred:
            for p in matches:
                if str(p).replace("\\", "/") == str(rel).replace("\\", "/"):
                    return _normalize_rel(p)
        return _normalize_rel(matches[0])


def read_app_js(base_path: Union[str, Path], rel: Path) -> str:
    base = Path(base_path)
    rel = _normalize_rel(rel)
    disk = base / rel
    if disk.is_file():
        return disk.read_text(encoding="utf-8", errors="ignore")

    asar_path = get_asar_path(base)
    with AsarArchive(asar_path, "r") as archive:
        data = archive.read(rel)
    return data.decode("utf-8", errors="ignore")


def _user_backup_dir() -> Path:
    from new_signup import get_user_documents_path

    dest = Path(get_user_documents_path()) / ".cursor-free-vip" / "backups"
    dest.mkdir(parents=True, exist_ok=True)
    return dest


def _backup_file(path: Path, translator=None) -> Path:
    from colorama import Fore, Style

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"{path.name}.bak.{timestamp}"
    candidates = [Path(f"{path}.bak.{timestamp}"), _user_backup_dir() / name]
    last_error = None
    for backup in candidates:
        try:
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup)
            msg = (
                translator.get("reset.backup_created", path=str(backup))
                if translator
                else f"Backup: {backup}"
            )
            print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {msg}{Style.RESET_ALL}")
            return backup
        except OSError as exc:
            last_error = exc
    print(
        f"{Fore.YELLOW}{EMOJI['WARNING']} "
        f"无法在安装目录创建备份，已跳过: {last_error}"
        f"{Style.RESET_ALL}"
    )
    return candidates[-1]


def _clear_readonly(path: Path) -> None:
    try:
        os.chmod(path, 0o666)
    except OSError:
        pass
    if os.name == "nt":
        try:
            import stat

            mode = path.stat().st_mode
            path.chmod(mode | stat.S_IWRITE)
        except OSError:
            pass


def _write_loose_file(
    base_path: Path, rel: Path, content: str, translator=None
) -> None:
    target = base_path / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        _backup_file(target, translator)
        _clear_readonly(target)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", errors="ignore", delete=False
    ) as tmp:
        tmp.write(content)
        tmp_path = tmp.name
    try:
        if target.exists():
            os.remove(target)
        shutil.move(tmp_path, target)
    except PermissionError:
        try:
            with open(target, "w", encoding="utf-8", errors="ignore") as handle:
                handle.write(content)
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            return
        except OSError as exc:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise PermissionError(
                "没有权限修改 Cursor 文件。"
                "请先完全退出 Cursor，再点界面底部的「以管理员身份重启」后重试。"
                f" 目标: {target}"
            ) from exc


def _repack_asar_from_dir(asar_path: Path, source_dir: Path) -> None:
    """
    Rebuild app.asar from extracted tree. Use unpack='*' so native modules stay
    in app.asar.unpacked (same behaviour as a full unpack repack).
    """
    unpacked = Path(f"{asar_path}.unpacked")
    temp_asar = asar_path.with_suffix(".asar.rebuild")
    if temp_asar.exists():
        temp_asar.unlink()
    create_archive(source_dir, temp_asar, unpack="*")
    if asar_path.exists():
        asar_path.unlink()
    shutil.move(str(temp_asar), str(asar_path))
    if unpacked.exists() and not any(unpacked.iterdir()):
        try:
            unpacked.rmdir()
        except OSError:
            pass


def _write_inside_asar(
    base_path: Path, rel: Path, content: str, translator=None
) -> None:
    asar_path = get_asar_path(base_path)
    if not asar_path.is_file():
        raise FileNotFoundError(str(asar_path))

    _backup_file(asar_path, translator)
    unpacked = Path(f"{asar_path}.unpacked")
    if unpacked.is_dir():
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_unpacked = Path(f"{unpacked}.bak.{timestamp}")
        if backup_unpacked.exists():
            shutil.rmtree(backup_unpacked)
        shutil.copytree(unpacked, backup_unpacked)
        from colorama import Fore, Style
        msg = (
            translator.get("reset.backup_created", path=str(backup_unpacked))
            if translator
            else f"Backup: {backup_unpacked}"
        )
        print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {msg}{Style.RESET_ALL}")

    temp_dir = Path(tempfile.mkdtemp(prefix="cursor_asar_extract_"))
    try:
        extract_archive(asar_path, temp_dir)
        target = temp_dir / rel
        if not target.is_file():
            raise FileNotFoundError(f"{rel} missing after extracting {asar_path}")
        target.write_text(content, encoding="utf-8", errors="ignore")
        _repack_asar_from_dir(asar_path, temp_dir)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def write_app_js(
    base_path: Union[str, Path], rel: Path, content: str, translator=None
) -> None:
    base = Path(base_path)
    rel = _normalize_rel(rel)
    disk = base / rel
    if disk.is_file():
        _write_loose_file(base, rel, content, translator)
        return
    _write_inside_asar(base, rel, content, translator)


def patch_app_js_file(
    base_path: Union[str, Path],
    rel: Path,
    transform: Callable[[str], str],
    translator=None,
) -> bool:
    from colorama import Fore, Style

    rel = _normalize_rel(rel)
    asar_path = get_asar_path(base_path)
    location = str(Path(base_path) / rel)
    if not (Path(base_path) / rel).is_file() and asar_path.is_file():
        location = f"{asar_path}!/{rel.as_posix()}"

    print(
        f"{Fore.CYAN}{EMOJI['INFO']} "
        f"{translator.get('reset.patching_file', path=location) if translator else f'Patching {location}'}..."
        f"{Style.RESET_ALL}"
    )
    original = read_app_js(base_path, rel)
    updated = transform(original)
    if updated == original:
        print(
            f"{Fore.YELLOW}{EMOJI['WARNING']} "
            f"{translator.get('reset.patterns_not_found') if translator else 'No matching patterns; file unchanged.'}"
            f"{Style.RESET_ALL}"
        )
        return True
    write_app_js(base_path, rel, updated, translator)
    print(
        f"{Fore.GREEN}{EMOJI['SUCCESS']} "
        f"{translator.get('reset.file_modified') if translator else 'File modified.'}"
        f"{Style.RESET_ALL}"
    )
    return True
