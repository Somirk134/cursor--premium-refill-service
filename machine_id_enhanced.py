"""Extra machine-id reset steps (from cursor-v2.0 renewal core)."""
from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

from new_signup import get_user_documents_path

POLLUTION_KEYS = [
    "telemetry.devDeviceId",
    "telemetry.macMachineId",
    "telemetry.machineId",
    "telemetry.sqmId",
    "storage.serviceMachineId",
]
EH_MAP_MAX = 60


def _cursor_data_root() -> Path:
    if os.name == "nt":
        appdata = os.environ.get("APPDATA", "")
        return Path(appdata) / "Cursor"
    return Path.home() / ".config" / "Cursor"


def _override_dir() -> Path:
    return Path(get_user_documents_path()) / ".cursor-free-vip"


def detect_storage_pollution(data: dict) -> tuple[bool, str]:
    mid = data.get("telemetry.machineId")
    if not mid:
        return True, "telemetry.machineId 字段缺失"
    if not isinstance(mid, str):
        return True, "telemetry.machineId 类型无效"
    if not re.fullmatch(r"[0-9a-f]{64}", mid):
        if mid.startswith("61757468307c757365725f"):
            return True, "telemetry.machineId 含 auth0 用户污染前缀"
        return True, f"telemetry.machineId 不是 64 位 hex (长度 {len(mid)})"
    return False, ""


def clean_polluted_storage_fields(data: dict) -> dict:
    out = dict(data)
    for key in POLLUTION_KEYS:
        out.pop(key, None)
    return out


def write_wx_mid_json(new_ids: Dict[str, str]) -> bool:
    path = _cursor_data_root() / "wx_mid.json"
    payload = {
        "machineId": new_ids.get("telemetry.machineId", ""),
        "macMachineId": new_ids.get("telemetry.macMachineId", ""),
        "devDeviceId": new_ids.get("telemetry.devDeviceId", ""),
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return True
    except OSError:
        return False


def update_machine_id_override_map(
    old_ids: Dict[str, Optional[str]], new_ids: Dict[str, str]
) -> bool:
    map_path = _override_dir() / "machine_id_override"
    _override_dir().mkdir(parents=True, exist_ok=True)
    mappings = []
    if map_path.is_file():
        try:
            existing = json.loads(map_path.read_text(encoding="utf-8"))
            mappings = existing.get("mappings", [])
        except (json.JSONDecodeError, OSError):
            mappings = []

    pairs = [
        (old_ids.get("machineId"), new_ids.get("telemetry.machineId")),
        (old_ids.get("macMachineId"), new_ids.get("telemetry.macMachineId")),
        (old_ids.get("devDeviceId"), new_ids.get("telemetry.devDeviceId")),
        (old_ids.get("sqmId"), new_ids.get("telemetry.sqmId")),
        (old_ids.get("serviceMachineId"), new_ids.get("storage.serviceMachineId")),
    ]
    for old_val, new_val in pairs:
        if not old_val or not new_val or old_val == new_val:
            continue
        if len(old_val) < 8 or len(new_val) < 8:
            continue
        mappings = [m for m in mappings if m.get("old") != old_val]
        mappings.append({"old": old_val, "new": new_val})
    if len(mappings) > EH_MAP_MAX:
        mappings = mappings[-EH_MAP_MAX:]

    payload = {
        "machineId": new_ids.get("telemetry.machineId", ""),
        "macMachineId": new_ids.get("telemetry.macMachineId", ""),
        "devDeviceId": new_ids.get("telemetry.devDeviceId", ""),
        "mappings": mappings,
        "updated": datetime.now().isoformat(),
    }
    try:
        map_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return True
    except OSError:
        return False


def read_old_fingerprint_snapshot(storage_data: dict) -> Dict[str, Optional[str]]:
    old = {
        "machineId": storage_data.get("telemetry.machineId"),
        "macMachineId": storage_data.get("telemetry.macMachineId"),
        "devDeviceId": storage_data.get("telemetry.devDeviceId"),
        "sqmId": storage_data.get("telemetry.sqmId"),
        "serviceMachineId": storage_data.get("storage.serviceMachineId"),
    }
    wx = _cursor_data_root() / "wx_mid.json"
    if wx.is_file():
        try:
            w = json.loads(wx.read_text(encoding="utf-8"))
            old["machineId"] = old["machineId"] or w.get("machineId")
            old["macMachineId"] = old["macMachineId"] or w.get("macMachineId")
            old["devDeviceId"] = old["devDeviceId"] or w.get("devDeviceId")
        except (json.JSONDecodeError, OSError):
            pass
    return old


def apply_enhanced_reset_extras(
    storage_data_before: dict, new_ids: Dict[str, str], translator=None
) -> None:
    from colorama import Fore, Style

    emoji = {"SUCCESS": "✅", "INFO": "ℹ️", "WARNING": "⚠️"}
    polluted, reason = detect_storage_pollution(storage_data_before)
    if polluted and reason:
        print(
            f"{Fore.YELLOW}{emoji['WARNING']} "
            f"{translator.get('reset.pollution_detected', reason=reason) if translator else f'检测到指纹污染: {reason}'}"
            f"{Style.RESET_ALL}"
        )

    old = read_old_fingerprint_snapshot(storage_data_before)
    if write_wx_mid_json(new_ids):
        print(
            f"{Fore.GREEN}{emoji['SUCCESS']} "
            f"{translator.get('reset.wx_mid_written') if translator else '已写入 wx_mid.json'}"
            f"{Style.RESET_ALL}"
        )
    if update_machine_id_override_map(old, new_ids):
        print(
            f"{Fore.GREEN}{emoji['SUCCESS']} "
            f"{translator.get('reset.override_map_updated') if translator else '已更新 machine_id_override 映射'}"
            f"{Style.RESET_ALL}"
        )
