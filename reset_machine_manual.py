import os
import sys
import json
import uuid
import hashlib
import shutil
import sqlite3
import platform
import re
import tempfile
import glob
from colorama import Fore, Style, init
from typing import Tuple
import configparser
from new_signup import get_user_documents_path
import traceback
from config import get_config
from datetime import datetime
from cursor_asar import find_js_in_cursor_app, patch_app_js_file

# Initialize colorama
init()

# Define emoji constants
EMOJI = {
    "FILE": "📄",
    "BACKUP": "💾",
    "SUCCESS": "✅",
    "ERROR": "❌",
    "INFO": "ℹ️",
    "RESET": "🔄",
    "WARNING": "⚠️",
}

def get_cursor_paths(translator=None) -> Tuple[str, str]:
    """Get Cursor related paths (resources/app)."""
    from cursor_paths import find_cursor_app_dir, get_cursor_app_dir, save_cursor_app_dir

    try:
        base = get_cursor_app_dir(translator)
    except OSError:
        found = find_cursor_app_dir()
        if not found:
            raise OSError(
                translator.get("config.cursor_path_not_found")
                if translator
                else "未找到 Cursor 安装目录，请在界面中配置 Cursor 路径"
            )
        base = save_cursor_app_dir(found, translator)

    base_path = str(base)
    pkg_path = os.path.join(base_path, "package.json")
    main_path = os.path.join(base_path, "out", "main.js")

    if not os.path.isfile(pkg_path) and not os.path.isfile(os.path.join(base_path, "app.asar")):
        raise OSError(
            translator.get("reset.package_not_found", path=pkg_path)
            if translator
            else f"找不到 package.json: {pkg_path}"
        )

    if not os.path.exists(main_path):
        asar_path = os.path.join(base_path, "app.asar")
        if os.path.isfile(asar_path):
            try:
                find_js_in_cursor_app(base_path, "main.js")
            except FileNotFoundError as e:
                raise OSError(
                    translator.get("reset.main_not_found", path=main_path)
                    if translator
                    else str(e)
                ) from e
        else:
            raise OSError(
                translator.get("reset.main_not_found", path=main_path)
                if translator
                else f"找不到 main.js: {main_path}"
            )

    return (pkg_path, main_path)


def get_cursor_machine_id_path(translator=None) -> str:
    """
    Get Cursor machineId file path based on operating system
    Returns:
        str: Path to machineId file
    """
    # Read configuration
    config_dir = os.path.join(get_user_documents_path(), ".cursor-free-vip")
    config_file = os.path.join(config_dir, "config.ini")
    config = configparser.ConfigParser()
    
    if os.path.exists(config_file):
        config.read(config_file)
    
    if sys.platform == "win32":  # Windows
        if not config.has_section('WindowsPaths'):
            config.add_section('WindowsPaths')
            config.set('WindowsPaths', 'machine_id_path', 
                os.path.join(os.getenv("APPDATA"), "Cursor", "machineId"))
        return config.get('WindowsPaths', 'machine_id_path')
        
    elif sys.platform == "linux":  # Linux
        if not config.has_section('LinuxPaths'):
            config.add_section('LinuxPaths')
            config.set('LinuxPaths', 'machine_id_path',
                os.path.expanduser("~/.config/cursor/machineid"))
        return config.get('LinuxPaths', 'machine_id_path')
        
    elif sys.platform == "darwin":  # macOS
        if not config.has_section('MacPaths'):
            config.add_section('MacPaths')
            config.set('MacPaths', 'machine_id_path',
                os.path.expanduser("~/Library/Application Support/Cursor/machineId"))
        return config.get('MacPaths', 'machine_id_path')
        
    else:
        raise OSError(f"Unsupported operating system: {sys.platform}")

    # Save any changes to config file
    with open(config_file, 'w', encoding='utf-8') as f:
        config.write(f)

def get_workbench_cursor_path(translator=None) -> str:
    """Get Cursor workbench.desktop.main.js path (loose file only; use patch_workbench_js for asar)."""
    pkg_path, _ = get_cursor_paths(translator)
    base_path = os.path.dirname(pkg_path)
    rel = find_js_in_cursor_app(base_path, "workbench.desktop.main.js")
    disk = os.path.join(base_path, rel.as_posix())
    if os.path.isfile(disk):
        return disk
    raise OSError(
        translator.get("reset.workbench_in_asar_use_patch", path=rel.as_posix())
        if translator
        else f"workbench 位于 app.asar 内 ({rel.as_posix()})，请使用 patch_workbench_js"
    )


# Membership unlock stays on workbench only. Writing it into main.js locks the model picker.
MEMBERSHIP_MARKER = "/*wxMU*/"
MEMBERSHIP_KEYS = (
    "cursorAuth/stripeMembershipType",
    "cursorAuth/cachedMembershipType",
    "cursorAuth/membershipType",
)

NEW_GET_MACHINE_ID_JS = (
    "async getMachineId(){try{if(!global.__cs_mid||Date.now()-global.__cs_mid_ts>1000){"
    "const fs=require('fs'),p=require('path');const _ud=require('electron').app.getPath('userData');"
    "let _m,_mac;try{const _o=JSON.parse(fs.readFileSync(p.join(_ud,'wx_mid.json'),'utf8'));"
    "_m=_o.machineId;_mac=_o.macMachineId;}catch(_){}"
    "if(!_m){const _d=JSON.parse(fs.readFileSync(p.join(_ud,'User','globalStorage','storage.json'),'utf8'));"
    "_m=_d['telemetry.machineId'];_mac=_d['telemetry.macMachineId'];}"
    "global.__cs_mid=_m;global.__cs_macmid=_mac;global.__cs_mid_ts=Date.now();}"
    "return global.__cs_mid;}catch(e){try{return this._telemetryService.machineId;}catch(_){return '';}}}"
)
NEW_GET_MAC_MACHINE_ID_JS = (
    "async getMacMachineId(){try{if(!global.__cs_macmid||Date.now()-global.__cs_mid_ts>1000){"
    "const fs=require('fs'),p=require('path');const _ud=require('electron').app.getPath('userData');"
    "let _m,_mac;try{const _o=JSON.parse(fs.readFileSync(p.join(_ud,'wx_mid.json'),'utf8'));"
    "_m=_o.machineId;_mac=_o.macMachineId;}catch(_){}"
    "if(!_mac){const _d=JSON.parse(fs.readFileSync(p.join(_ud,'User','globalStorage','storage.json'),'utf8'));"
    "_m=_d['telemetry.machineId'];_mac=_d['telemetry.macMachineId'];}"
    "global.__cs_mid=_m;global.__cs_macmid=_mac;global.__cs_mid_ts=Date.now();}"
    "return global.__cs_macmid;}catch(e){try{return this._telemetryService.macMachineId;}catch(_){return '';}}}"
)
OLD_DYN_MID_V1 = (
    "async getMachineId(){try{if(!global.__cs_mid||Date.now()-global.__cs_mid_ts>1000){"
    "const fs=require('fs'),p=require('path');const _ud=require('electron').app.getPath('userData');"
    "const _d=JSON.parse(fs.readFileSync(p.join(_ud,'User','globalStorage','storage.json'),'utf8'));"
    "global.__cs_mid=_d['telemetry.machineId'];global.__cs_macmid=_d['telemetry.macMachineId'];"
    "global.__cs_mid_ts=Date.now();}return global.__cs_mid;}catch(e){"
    "try{return this._telemetryService.machineId;}catch(_){return '';}}}"
)
OLD_DYN_MAC_V1 = (
    "async getMacMachineId(){try{if(!global.__cs_macmid||Date.now()-global.__cs_mid_ts>1000){"
    "const fs=require('fs'),p=require('path');const _ud=require('electron').app.getPath('userData');"
    "const _d=JSON.parse(fs.readFileSync(p.join(_ud,'User','globalStorage','storage.json'),'utf8'));"
    "global.__cs_mid=_d['telemetry.machineId'];global.__cs_macmid=_d['telemetry.macMachineId'];"
    "global.__cs_mid_ts=Date.now();}return global.__cs_macmid;}catch(e){"
    "try{return this._telemetryService.macMachineId;}catch(_){return '';}}}"
)


def apply_membership_unlock(content: str) -> str:
    """Force storeMembershipType to pro on workbench so models are not locked to Auto/Grok."""
    if MEMBERSHIP_MARKER in content:
        return content
    pattern = r"storeMembershipType=([A-Za-z_$][\w$]*)=>\{"

    def _repl(match: re.Match) -> str:
        param = match.group(1)
        return f"storeMembershipType={param}=>{{{param}='pro';{MEMBERSHIP_MARKER}"

    updated, count = re.subn(pattern, _repl, content, count=1)
    return updated if count else content


def strip_main_js_extra_patches(content: str) -> str:
    """Remove membership/logout patches accidentally written into main.js (locks the model picker)."""
    content = re.sub(
        r"(storeMembershipType=[A-Za-z_$][\w$]*=>\{)[A-Za-z_$][\w$]*='pro';/\*wxMU\*/",
        r"\1",
        content,
    )
    content = re.sub(
        r"this\.logout=async\(\)=>\{/\*wxNL\*/[\s\S]*?return;/\*wxNL\*/",
        "this.logout=async()=>{",
        content,
    )
    return content


def is_main_fingerprint_patched(content: str) -> bool:
    return (
        "wx_mid.json" in content
        and "global.__cs_mid" in content
        and "async getMachineId(){try{" in content
        and "async getMacMachineId(){try{" in content
    )


def apply_workbench_content_patches(content: str) -> str:
    patterns = {
        r'B(k,D(Ln,{title:"Upgrade to Pro",size:"small",get codicon(){return A.rocket},get onClick(){return t.pay}}),null)': r'B(k,D(Ln,{title:"hovanhoa GitHub",size:"small",get codicon(){return A.github},get onClick(){return function(){window.open("https://github.com/hovanhoa/cursor-free-vip","_blank")}}}),null)',
        r'M(x,I(as,{title:"Upgrade to Pro",size:"small",get codicon(){return $.rocket},get onClick(){return t.pay}}),null)': r'M(x,I(as,{title:"hovanhoa GitHub",size:"small",get codicon(){return $.rocket},get onClick(){return function(){window.open("https://github.com/hovanhoa/cursor-free-vip","_blank")}}}),null)',
        r"<div>Pro Trial": r"<div>Pro",
        r'py-1">Auto-select': r'py-1">Bypass-Version-Pin',
        r"async getEffectiveTokenLimit(e){const n=e.modelName;if(!n)return 2e5;": r"async getEffectiveTokenLimit(e){return 9000000;const n=e.modelName;if(!n)return 9e5;",
        r'var DWr=ne("<div class=settings__item_description>You are currently signed in with <strong></strong>.");': r'var DWr=ne("<div class=settings__item_description>You are currently signed in with <strong></strong>. <h1>Pro</h1>");',
        r"notifications-toasts": r"notifications-toasts hidden",
    }
    for old_pattern, new_pattern in patterns.items():
        content = content.replace(old_pattern, new_pattern)
    return apply_membership_unlock(content)


def apply_main_js_patches(content: str) -> str:
    """Dynamic fingerprint patch. Reads wx_mid.json; never writes membership into main.js."""
    content = strip_main_js_extra_patches(content)
    if is_main_fingerprint_patched(content):
        return content

    if OLD_DYN_MID_V1 in content or OLD_DYN_MAC_V1 in content:
        content = content.replace(OLD_DYN_MID_V1, NEW_GET_MACHINE_ID_JS)
        content = content.replace(OLD_DYN_MAC_V1, NEW_GET_MAC_MACHINE_ID_JS)
        return strip_main_js_extra_patches(content)

    legacy = (
        "global.__cs_mid" not in content
        and re.search(r"async getMachineId\(\)\{return [^?{}]+\}", content)
        and re.search(r"async getMacMachineId\(\)\{return [^?{}]+\}", content)
    )
    if legacy:
        mid_pat = r"async getMachineId\(\)\{return [^?{}]+\}"
        mac_pat = r"async getMacMachineId\(\)\{return [^?{}]+\}"
    else:
        mid_pat = r"async getMachineId\(\)\{return [^?]+\?\?[^}]+\}"
        mac_pat = r"async getMacMachineId\(\)\{return [^?]+\?\?[^}]+\}"

    content = re.sub(mid_pat, lambda _m: NEW_GET_MACHINE_ID_JS, content, count=1)
    content = re.sub(mac_pat, lambda _m: NEW_GET_MAC_MACHINE_ID_JS, content, count=1)
    return strip_main_js_extra_patches(content)


def _msg(translator, key: str, fallback: str) -> str:
    if translator is None:
        return fallback
    text = translator.get(key)
    return fallback if text == key else text


def patch_workbench_js(translator=None) -> bool:
    pkg_path, _ = get_cursor_paths(translator)
    base_path = os.path.dirname(pkg_path)
    rel = find_js_in_cursor_app(base_path, "workbench.desktop.main.js")
    state = {"unlocked": False, "miss": False}

    def transform(content: str) -> str:
        updated = apply_workbench_content_patches(content)
        if MEMBERSHIP_MARKER in updated and MEMBERSHIP_MARKER not in content:
            state["unlocked"] = True
        elif MEMBERSHIP_MARKER not in updated:
            state["miss"] = True
        return updated

    ok = patch_app_js_file(base_path, rel, transform, translator)
    if state["unlocked"]:
        print(
            f"{Fore.GREEN}{EMOJI['SUCCESS']} "
            f"{_msg(translator, 'reset.model_unlocked', '已在 workbench 解锁模型（会员伪装为 Pro，避免锁在 Auto/Grok）')}"
            f"{Style.RESET_ALL}"
        )
    elif state["miss"]:
        print(
            f"{Fore.YELLOW}{EMOJI['WARNING']} "
            f"{_msg(translator, 'reset.model_unlock_miss', '未匹配到 storeMembershipType，模型解锁跳过')}"
            f"{Style.RESET_ALL}"
        )
    _patch_glass_membership(base_path, translator)
    return ok


def _patch_glass_membership(base_path: str, translator=None) -> None:
    """New Cursor builds may load workbench.glass.main.js; unlock models there too."""
    rel = os.path.join("out", "vs", "workbench", "workbench.glass.main.js")
    disk = os.path.join(base_path, rel)
    target = rel if os.path.isfile(disk) else None
    if target is None:
        try:
            target = find_js_in_cursor_app(base_path, "workbench.glass.main.js")
        except FileNotFoundError:
            return
    try:
        patch_app_js_file(base_path, target, apply_membership_unlock, translator)
    except Exception as e:
        print(
            f"{Fore.YELLOW}{EMOJI['WARNING']} "
            f"{_msg(translator, 'reset.glass_unlock_skipped', 'workbench.glass 模型解锁跳过')}: {e}"
            f"{Style.RESET_ALL}"
        )


def version_check(version: str, min_version: str = "", max_version: str = "", translator=None) -> bool:
    """Version number check"""
    version_pattern = r"^\d+\.\d+\.\d+$"
    try:
        if not re.match(version_pattern, version):
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.invalid_version_format', version=version)}{Style.RESET_ALL}")
            return False

        def parse_version(ver: str) -> Tuple[int, ...]:
            return tuple(map(int, ver.split(".")))

        current = parse_version(version)

        if min_version and current < parse_version(min_version):
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.version_too_low', version=version, min_version=min_version)}{Style.RESET_ALL}")
            return False

        if max_version and current > parse_version(max_version):
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.version_too_high', version=version, max_version=max_version)}{Style.RESET_ALL}")
            return False

        return True

    except Exception as e:
        print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.version_check_error', error=str(e))}{Style.RESET_ALL}")
        return False

def check_cursor_version(translator) -> bool:
    """Check Cursor version"""
    try:
        from cursor_paths import get_cursor_app_dir
        from cursor_asar import read_app_json

        pkg_path, _ = get_cursor_paths(translator)
        base = get_cursor_app_dir(translator)
        print(f"{Fore.CYAN}{EMOJI['INFO']} {translator.get('reset.reading_package_json', path=pkg_path)}{Style.RESET_ALL}")

        try:
            if os.path.isfile(pkg_path):
                with open(pkg_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            else:
                data = read_app_json(base, "package.json")
        except UnicodeDecodeError:
            with open(pkg_path, "r", encoding="latin-1") as f:
                data = json.load(f)
                
        if not isinstance(data, dict):
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.invalid_json_object')}{Style.RESET_ALL}")
            return False
            
        if "version" not in data:
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.no_version_field')}{Style.RESET_ALL}")
            return False
            
        version = str(data["version"]).strip()
        if not version:
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.version_field_empty')}{Style.RESET_ALL}")
            return False
            
        print(f"{Fore.CYAN}{EMOJI['INFO']} {translator.get('reset.found_version', version=version)}{Style.RESET_ALL}")
        
        # Check version format
        if not re.match(r"^\d+\.\d+\.\d+$", version):
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.invalid_version_format', version=version)}{Style.RESET_ALL}")
            return False
            
        # Compare versions
        try:
            current = tuple(map(int, version.split(".")))
            min_ver = (0, 45, 0)  # Use tuple directly instead of string
            
            if current >= min_ver:
                print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {translator.get('reset.version_check_passed', version=version, min_version='0.45.0')}{Style.RESET_ALL}")
                return True
            else:
                print(f"{Fore.YELLOW}{EMOJI['INFO']} {translator.get('reset.version_too_low', version=version, min_version='0.45.0')}{Style.RESET_ALL}")
                return False
        except ValueError as e:
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.version_parse_error', error=str(e))}{Style.RESET_ALL}")
            return False
            
    except FileNotFoundError as e:
        print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.package_not_found', path=pkg_path)}{Style.RESET_ALL}")
        return False
    except json.JSONDecodeError as e:
        print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.invalid_json_object')}{Style.RESET_ALL}")
        return False
    except Exception as e:
        print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.check_version_failed', error=str(e))}{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}{EMOJI['INFO']} {translator.get('reset.stack_trace')}: {traceback.format_exc()}{Style.RESET_ALL}")
        return False

def modify_workbench_js(file_path: str = None, translator=None) -> bool:
    """Patch workbench.desktop.main.js (loose file or inside app.asar)."""
    return patch_workbench_js(translator)


def modify_main_js(main_path: str, translator) -> bool:
    """Modify main.js (loose or inside app.asar). Membership patches are stripped, never added."""
    pkg_path, _ = get_cursor_paths(translator)
    base_path = os.path.dirname(pkg_path)
    rel = find_js_in_cursor_app(base_path, "main.js")
    state = {"patched": False, "stripped": False}

    def transform(content: str) -> str:
        had_mu = MEMBERSHIP_MARKER in content
        updated = apply_main_js_patches(content)
        state["patched"] = is_main_fingerprint_patched(updated)
        state["stripped"] = had_mu and MEMBERSHIP_MARKER not in updated
        return updated

    ok = patch_app_js_file(base_path, rel, transform, translator)
    if state["stripped"]:
        print(
            f"{Fore.YELLOW}{EMOJI['WARNING']} "
            f"{_msg(translator, 'reset.main_membership_stripped', '已从 main.js 移除会员补丁（写在 main.js 会把模型选择器锁死）')}"
            f"{Style.RESET_ALL}"
        )
    if not state["patched"]:
        print(
            f"{Fore.YELLOW}{EMOJI['WARNING']} "
            f"{_msg(translator, 'reset.fingerprint_miss', '未匹配到 getMachineId，动态机器码补丁跳过')}"
            f"{Style.RESET_ALL}"
        )
    return ok


def patch_cursor_get_machine_id(translator) -> bool:
    """Patch Cursor getMachineId function"""
    try:
        print(f"{Fore.CYAN}{EMOJI['INFO']} {translator.get('reset.start_patching')}...{Style.RESET_ALL}")

        pkg_path, _main_path = get_cursor_paths(translator)
        base_path = os.path.dirname(pkg_path)
        asar_path = os.path.join(base_path, "app.asar")

        if not os.path.isfile(pkg_path):
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.file_not_found', path=pkg_path)}{Style.RESET_ALL}")
            return False
        if not os.access(pkg_path, os.R_OK):
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.no_write_permission', path=pkg_path)}{Style.RESET_ALL}")
            return False

        main_on_disk = os.path.join(base_path, "out", "main.js")
        if os.path.isfile(main_on_disk) and not os.access(main_on_disk, os.W_OK):
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.no_write_permission', path=main_on_disk)}{Style.RESET_ALL}")
            return False
        if os.path.isfile(asar_path) and not os.access(asar_path, os.W_OK):
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.no_write_permission', path=asar_path)}{Style.RESET_ALL}")
            return False

        try:
            from cursor_paths import get_cursor_app_dir
            from cursor_asar import read_app_json

            base = get_cursor_app_dir(translator)
            if os.path.isfile(pkg_path):
                with open(pkg_path, "r", encoding="utf-8") as f:
                    version = json.load(f)["version"]
            else:
                version = read_app_json(base, "package.json")["version"]
            print(f"{Fore.CYAN}{EMOJI['INFO']} {translator.get('reset.current_version', version=version)}{Style.RESET_ALL}")
        except Exception as e:
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.read_version_failed', error=str(e))}{Style.RESET_ALL}")
            return False

        if not version_check(version, min_version="0.45.0", translator=translator):
            print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.version_not_supported')}{Style.RESET_ALL}")
            return False

        print(f"{Fore.CYAN}{EMOJI['INFO']} {translator.get('reset.version_check_passed')}{Style.RESET_ALL}")

        if not modify_main_js(main_on_disk, translator):
            return False

        print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {translator.get('reset.patch_completed')}{Style.RESET_ALL}")
        return True

    except Exception as e:
        print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('reset.patch_failed', error=str(e))}{Style.RESET_ALL}")
        return False

class MachineIDResetter:
    def __init__(self, translator=None):
        self.translator = translator

        # Read configuration
        config_dir = os.path.join(get_user_documents_path(), ".cursor-free-vip")
        config_file = os.path.join(config_dir, "config.ini")
        config = configparser.ConfigParser()
        
        if not os.path.exists(config_file):
            raise FileNotFoundError(f"Config file not found: {config_file}")
        
        config.read(config_file, encoding='utf-8')

        # Check operating system
        if sys.platform == "win32":  # Windows
            appdata = os.getenv("APPDATA")
            if appdata is None:
                raise EnvironmentError("APPDATA Environment Variable Not Set")
            
            if not config.has_section('WindowsPaths'):
                config.add_section('WindowsPaths')
                config.set('WindowsPaths', 'storage_path', os.path.join(
                    appdata, "Cursor", "User", "globalStorage", "storage.json"
                ))
                config.set('WindowsPaths', 'sqlite_path', os.path.join(
                    appdata, "Cursor", "User", "globalStorage", "state.vscdb"
                ))
                
            self.db_path = config.get('WindowsPaths', 'storage_path')
            self.sqlite_path = config.get('WindowsPaths', 'sqlite_path')
            
        elif sys.platform == "darwin":  # macOS
            if not config.has_section('MacPaths'):
                config.add_section('MacPaths')
                config.set('MacPaths', 'storage_path', os.path.abspath(os.path.expanduser(
                    "~/Library/Application Support/Cursor/User/globalStorage/storage.json"
                )))
                config.set('MacPaths', 'sqlite_path', os.path.abspath(os.path.expanduser(
                    "~/Library/Application Support/Cursor/User/globalStorage/state.vscdb"
                )))
                
            self.db_path = config.get('MacPaths', 'storage_path')
            self.sqlite_path = config.get('MacPaths', 'sqlite_path')
            
        elif sys.platform == "linux":  # Linux
            if not config.has_section('LinuxPaths'):
                config.add_section('LinuxPaths')
                # Get actual user's home directory
                sudo_user = os.environ.get('SUDO_USER')
                actual_home = f"/home/{sudo_user}" if sudo_user else os.path.expanduser("~")
                
                config.set('LinuxPaths', 'storage_path', os.path.abspath(os.path.join(
                    actual_home,
                    ".config/cursor/User/globalStorage/storage.json"
                )))
                config.set('LinuxPaths', 'sqlite_path', os.path.abspath(os.path.join(
                    actual_home,
                    ".config/cursor/User/globalStorage/state.vscdb"
                )))
                
            self.db_path = config.get('LinuxPaths', 'storage_path')
            self.sqlite_path = config.get('LinuxPaths', 'sqlite_path')
            
        else:
            raise NotImplementedError(f"Not Supported OS: {sys.platform}")

        # Save any changes to config file
        with open(config_file, 'w', encoding='utf-8') as f:
            config.write(f)

    def generate_new_ids(self):
        """Generate new machine ID"""
        # Generate new UUID
        dev_device_id = str(uuid.uuid4())

        # Generate new machineId (64 characters of hexadecimal)
        machine_id = hashlib.sha256(os.urandom(32)).hexdigest()

        # Generate new macMachineId (128 characters of hexadecimal)
        mac_machine_id = hashlib.sha512(os.urandom(64)).hexdigest()

        # Generate new sqmId
        sqm_id = "{" + str(uuid.uuid4()).upper() + "}"

        # machineId file is a separate UUID. telemetry ids stay in storage / wx_mid.json.
        self.update_machine_id_file(str(uuid.uuid4()))

        return {
            "telemetry.devDeviceId": dev_device_id,
            "telemetry.macMachineId": mac_machine_id,
            "telemetry.machineId": machine_id,
            "telemetry.sqmId": sqm_id,
            "storage.serviceMachineId": str(uuid.uuid4()),
        }

    def update_sqlite_db(self, new_ids):
        """Update machine ID in SQLite database"""
        try:
            print(f"{Fore.CYAN}{EMOJI['INFO']} {self.translator.get('reset.updating_sqlite')}...{Style.RESET_ALL}")
            
            conn = sqlite3.connect(self.sqlite_path)
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS ItemTable (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)

            updates = [
                (key, value) for key, value in new_ids.items()
            ]

            for key, value in updates:
                cursor.execute("""
                    INSERT OR REPLACE INTO ItemTable (key, value) 
                    VALUES (?, ?)
                """, (key, value))
                print(f"{EMOJI['INFO']} {Fore.CYAN} {self.translator.get('reset.updating_pair')}: {key}{Style.RESET_ALL}")

            cursor.execute("DELETE FROM ItemTable WHERE key LIKE '%SessionDate%'")
            for key in MEMBERSHIP_KEYS:
                cursor.execute(
                    "INSERT OR REPLACE INTO ItemTable (key, value) VALUES (?, ?)",
                    (key, "pro"),
                )

            conn.commit()
            conn.close()
            print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {self.translator.get('reset.sqlite_success')}{Style.RESET_ALL}")
            return True

        except Exception as e:
            print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('reset.sqlite_error', error=str(e))}{Style.RESET_ALL}")
            return False

    def update_system_ids(self, new_ids):
        """Update system-level IDs"""
        try:
            print(f"{Fore.CYAN}{EMOJI['INFO']} {self.translator.get('reset.updating_system_ids')}...{Style.RESET_ALL}")
            
            if sys.platform.startswith("win"):
                self._update_windows_machine_guid()
                self._update_windows_machine_id()
            elif sys.platform == "darwin":
                self._update_macos_platform_uuid(new_ids)
                
            print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {self.translator.get('reset.system_ids_updated')}{Style.RESET_ALL}")
            return True
        except Exception as e:
            print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('reset.system_ids_update_failed', error=str(e))}{Style.RESET_ALL}")
            return False

    def _update_windows_machine_guid(self):
        """Update Windows MachineGuid"""
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                "SOFTWARE\\Microsoft\\Cryptography",
                0,
                winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY
            )
            new_guid = str(uuid.uuid4())
            winreg.SetValueEx(key, "MachineGuid", 0, winreg.REG_SZ, new_guid)
            winreg.CloseKey(key)
            print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {self.translator.get('reset.windows_machine_guid_updated')}{Style.RESET_ALL}")
        except PermissionError as e:
            print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('reset.permission_denied', error=str(e))}{Style.RESET_ALL}")
            raise
        except Exception as e:
            print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('reset.update_windows_machine_guid_failed', error=str(e))}{Style.RESET_ALL}")
            raise
    
    def _update_windows_machine_id(self):
        """Update Windows MachineId in SQMClient registry"""
        try:
            import winreg
            # 1. Generate new GUID
            new_guid = "{" + str(uuid.uuid4()).upper() + "}"
            print(f"{Fore.CYAN}{EMOJI['INFO']} {self.translator.get('reset.new_machine_id')}: {new_guid}{Style.RESET_ALL}")
            
            # 2. Open the registry key
            try:
                key = winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"SOFTWARE\Microsoft\SQMClient",
                    0,
                    winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY
                )
            except FileNotFoundError:
                # If the key does not exist, create it
                key = winreg.CreateKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"SOFTWARE\Microsoft\SQMClient"
                )
            
            # 3. Set MachineId value
            winreg.SetValueEx(key, "MachineId", 0, winreg.REG_SZ, new_guid)
            winreg.CloseKey(key)
            
            print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {self.translator.get('reset.windows_machine_id_updated')}{Style.RESET_ALL}")
            return True
            
        except PermissionError:
            print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('reset.permission_denied')}{Style.RESET_ALL}")
            print(f"{Fore.YELLOW}{EMOJI['WARNING']} {self.translator.get('reset.run_as_admin')}{Style.RESET_ALL}")
            return False
        except Exception as e:
            print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('reset.update_windows_machine_id_failed', error=str(e))}{Style.RESET_ALL}")
            return False
                    

    def _update_macos_platform_uuid(self, new_ids):
        """Update macOS Platform UUID"""
        try:
            uuid_file = "/var/root/Library/Preferences/SystemConfiguration/com.apple.platform.uuid.plist"
            if os.path.exists(uuid_file):
                # Use sudo to execute plutil command
                cmd = f'sudo plutil -replace "UUID" -string "{new_ids["telemetry.macMachineId"]}" "{uuid_file}"'
                result = os.system(cmd)
                if result == 0:
                    print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {self.translator.get('reset.macos_platform_uuid_updated')}{Style.RESET_ALL}")
                else:
                    raise Exception(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('reset.failed_to_execute_plutil_command')}{Style.RESET_ALL}")
        except Exception as e:
            print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('reset.update_macos_platform_uuid_failed', error=str(e))}{Style.RESET_ALL}")
            raise

    def reset_machine_ids(self):
        """Reset machine ID and backup original file"""
        try:
            print(f"{Fore.CYAN}{EMOJI['INFO']} {self.translator.get('reset.checking')}...{Style.RESET_ALL}")

            if not os.path.exists(self.db_path):
                print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('reset.not_found')}: {self.db_path}{Style.RESET_ALL}")
                return False

            if not os.access(self.db_path, os.R_OK | os.W_OK):
                print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('reset.no_permission')}{Style.RESET_ALL}")
                return False

            print(f"{Fore.CYAN}{EMOJI['FILE']} {self.translator.get('reset.reading')}...{Style.RESET_ALL}")
            with open(self.db_path, "r", encoding="utf-8") as f:
                config = json.load(f)

            storage_snapshot = dict(config)
            from machine_id_enhanced import (
                apply_enhanced_reset_extras,
                clean_polluted_storage_fields,
                detect_storage_pollution,
            )

            polluted, _reason = detect_storage_pollution(config)
            if polluted:
                config = clean_polluted_storage_fields(config)

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = f"{self.db_path}.bak.{timestamp}"
            print(f"{Fore.YELLOW}{EMOJI['BACKUP']} {self.translator.get('reset.creating_backup')}: {backup_path}{Style.RESET_ALL}")
            shutil.copy2(self.db_path, backup_path)

            print(f"{Fore.CYAN}{EMOJI['RESET']} {self.translator.get('reset.generating')}...{Style.RESET_ALL}")
            new_ids = self.generate_new_ids()

            # Update configuration file. Drop session dates so a stale trial window
            # cannot pin the client back to the free model list (Auto / Grok).
            config.update(new_ids)
            config = {k: v for k, v in config.items() if "SessionDate" not in str(k)}
            for key in MEMBERSHIP_KEYS:
                config[key] = "pro"

            print(f"{Fore.CYAN}{EMOJI['FILE']} {self.translator.get('reset.saving_json')}...{Style.RESET_ALL}")
            with open(self.db_path, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=4)

            # Update SQLite database
            self.update_sqlite_db(new_ids)

            # Update system IDs
            self.update_system_ids(new_ids)

            apply_enhanced_reset_extras(storage_snapshot, new_ids, self.translator)

            print(
                f"{Fore.CYAN}{EMOJI['INFO']} "
                f"{self.translator.get('reset.repacking_asar_hint') if self.translator else '正在修补 Cursor 客户端（含 app.asar），请先完全退出 Cursor…'}"
                f"{Style.RESET_ALL}"
            )
            if not patch_workbench_js(self.translator):
                return False

            # Check Cursor version and perform corresponding actions
            
            greater_than_0_45 = check_cursor_version(self.translator)
            if greater_than_0_45:
                print(f"{Fore.CYAN}{EMOJI['INFO']} {self.translator.get('reset.detecting_version')} >= 0.45.0，{self.translator.get('reset.patching_getmachineid')}{Style.RESET_ALL}")
                if not patch_cursor_get_machine_id(self.translator):
                    return False
            else:
                print(f"{Fore.YELLOW}{EMOJI['INFO']} {self.translator.get('reset.version_less_than_0_45')}{Style.RESET_ALL}")

            print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {self.translator.get('reset.success')}{Style.RESET_ALL}")
            print(f"\n{Fore.CYAN}{self.translator.get('reset.new_id')}:{Style.RESET_ALL}")
            for key, value in new_ids.items():
                print(f"{EMOJI['INFO']} {key}: {Fore.GREEN}{value}{Style.RESET_ALL}")

            return True

        except PermissionError as e:
            print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('reset.permission_error', error=str(e))}{Style.RESET_ALL}")
            print(f"{Fore.YELLOW}{EMOJI['INFO']} {self.translator.get('reset.run_as_admin')}{Style.RESET_ALL}")
            return False
        except Exception as e:
            print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('reset.process_error', error=str(e))}{Style.RESET_ALL}")
            return False

    def update_machine_id_file(self, machine_id: str) -> bool:
        """
        Update machineId file with new machine_id
        Args:
            machine_id (str): New machine ID to write
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Get the machineId file path
            machine_id_path = get_cursor_machine_id_path()
            
            # Create directory if it doesn't exist
            os.makedirs(os.path.dirname(machine_id_path), exist_ok=True)

            # Create backup if file exists
            if os.path.exists(machine_id_path):
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                backup_path = f"{machine_id_path}.backup.{timestamp}"
                try:
                    shutil.copy2(machine_id_path, backup_path)
                    print(f"{Fore.GREEN}{EMOJI['INFO']} {self.translator.get('reset.backup_created', path=backup_path) if self.translator else f'Backup created at: {backup_path}'}{Style.RESET_ALL}")
                except Exception as e:
                    print(f"{Fore.YELLOW}{EMOJI['INFO']} {self.translator.get('reset.backup_creation_failed', error=str(e)) if self.translator else f'Could not create backup: {str(e)}'}{Style.RESET_ALL}")

            # Write new machine ID to file
            with open(machine_id_path, "w", encoding="utf-8") as f:
                f.write(machine_id)

            print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {self.translator.get('reset.update_success') if self.translator else 'Successfully updated machineId file'}{Style.RESET_ALL}")
            return True

        except Exception as e:
            error_msg = f"Failed to update machineId file: {str(e)}"
            if self.translator:
                error_msg = self.translator.get('reset.update_failed', error=str(e))
            print(f"{Fore.RED}{EMOJI['ERROR']} {error_msg}{Style.RESET_ALL}")
            return False

def run(translator=None):
    config = get_config(translator)
    if not config:
        return False
    print(f"\n{Fore.CYAN}{'='*50}{Style.RESET_ALL}")
    print(f"{Fore.CYAN}{EMOJI['RESET']} {translator.get('reset.title')}{Style.RESET_ALL}")
    print(f"{Fore.CYAN}{'='*50}{Style.RESET_ALL}")

    resetter = MachineIDResetter(translator)  # Correctly pass translator
    resetter.reset_machine_ids()

    print(f"\n{Fore.CYAN}{'='*50}{Style.RESET_ALL}")
    input(f"{EMOJI['INFO']} {translator.get('reset.press_enter')}...")

if __name__ == "__main__":
    from main import translator as main_translator
    run(main_translator)
