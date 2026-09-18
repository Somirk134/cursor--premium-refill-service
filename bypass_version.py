import os
import json
import shutil
import platform
import configparser
import time
from colorama import Fore, Style, init
import sys
import traceback
from utils import get_user_documents_path
from cursor_paths import get_cursor_app_dir
from cursor_asar import read_app_json, write_app_json

init()

EMOJI = {
    'INFO': 'ℹ️',
    'SUCCESS': '✅',
    'ERROR': '❌',
    'WARNING': '⚠️',
    'FILE': '📄',
    'BACKUP': '💾',
    'RESET': '🔄',
    'VERSION': '🏷️'
}


def get_product_json_path(translator=None):
    """Get Cursor product.json (disk or inside app.asar)."""
    base = get_cursor_app_dir(translator)
    rel = __import__("cursor_asar", fromlist=["find_resource_in_cursor_app"]).find_resource_in_cursor_app(
        base, "product.json"
    )
    disk = base / "product.json"
    if disk.is_file():
        return str(disk)
    return f"{base / 'app.asar'}!/{rel.as_posix()}"


def compare_versions(version1, version2):
    v1_parts = [int(x) for x in version1.split('.')]
    v2_parts = [int(x) for x in version2.split('.')]
    for i in range(max(len(v1_parts), len(v2_parts))):
        v1 = v1_parts[i] if i < len(v1_parts) else 0
        v2 = v2_parts[i] if i < len(v2_parts) else 0
        if v1 < v2:
            return -1
        elif v1 > v2:
            return 1
    return 0


def bypass_version(translator=None):
    try:
        print(f"\n{Fore.CYAN}{EMOJI['INFO']} {translator.get('bypass.starting') if translator else 'Starting Cursor version bypass...'}{Style.RESET_ALL}")

        base = get_cursor_app_dir(translator)
        print(
            f"{Fore.CYAN}{EMOJI['FILE']} Cursor app: {base}{Style.RESET_ALL}"
        )

        product_data = read_app_json(base, "product.json")
        current_version = product_data.get("version", "0.0.0")
        print(
            f"{Fore.CYAN}{EMOJI['VERSION']} "
            f"{translator.get('bypass.current_version', version=current_version) if translator else f'Current version: {current_version}'}"
            f"{Style.RESET_ALL}"
        )

        if compare_versions(current_version, "0.46.0") < 0:
            timestamp = time.strftime("%Y%m%d%H%M%S")
            product_data["version"] = "0.48.7"
            write_app_json(base, "product.json", product_data, translator)
            print(
                f"{Fore.GREEN}{EMOJI['SUCCESS']} "
                f"{translator.get('bypass.version_updated', old=current_version, new='0.48.7') if translator else f'Updated {current_version} -> 0.48.7'}"
                f"{Style.RESET_ALL}"
            )
            return True

        print(
            f"{Fore.YELLOW}{EMOJI['INFO']} "
            f"{translator.get('bypass.no_update_needed', version=current_version) if translator else 'No update needed'}"
            f"{Style.RESET_ALL}"
        )
        return True

    except Exception as e:
        print(f"{Fore.RED}{EMOJI['ERROR']} {translator.get('bypass.bypass_failed', error=str(e)) if translator else f'Version bypass failed: {str(e)}'}{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}{EMOJI['INFO']} {translator.get('bypass.stack_trace') if translator else 'Stack trace'}: {traceback.format_exc()}{Style.RESET_ALL}")
        return False


def main(translator=None):
    return bypass_version(translator)


if __name__ == "__main__":
    main()
