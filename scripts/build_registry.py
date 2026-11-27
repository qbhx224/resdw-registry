#!/usr/bin/env python3
"""
Builds registry.json automatically from smapi/*.zip and plugins/*.zip.
Reads each plugin's embedded info.json as the single source of truth for
name, version, description, targetModId, configEditor, and hotReload.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SMAPI_DIR = ROOT / "smapi"
PLUGINS_DIR = ROOT / "plugins"
OUTPUT = ROOT / "registry.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def semver_key(ver: str) -> tuple[int, ...]:
    core = ver.split("-", 1)[0].split("+", 1)[0]
    parts = []
    for p in core.split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    return tuple(parts)


def extract_version_from_name(filename: str) -> str:
    m = re.search(r"-(\d+(?:\.\d+){1,3})\.zip$", filename, re.IGNORECASE)
    return m.group(1) if m else "1.0.0"


def build_smapi_entry() -> dict | None:
    if not SMAPI_DIR.exists():
        return None
    zips = sorted(SMAPI_DIR.glob("*.zip"))
    if not zips:
        return None

    meta: dict = {}
    meta_path = SMAPI_DIR / "meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))

    # Pick highest version zip
    best = max(zips, key=lambda p: semver_key(extract_version_from_name(p.name)))
    version = str(meta.get("version") or extract_version_from_name(best.name))
    return {
        "version": version,
        "minGameVersion": str(meta.get("minGameVersion") or "1.6.15.3"),
        "changelog": str(meta.get("changelog") or ""),
        "path": f"smapi/{best.name}",
        "sizeBytes": best.stat().st_size,
        "sha256": sha256_file(best),
    }


def inspect_plugin_zip(zip_path: Path) -> tuple[str | None, dict]:
    """Return (plugin_id, info_dict) from inside a plugin zip."""
    plugin_id = None
    info: dict = {}
    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            norm = name.replace("\\", "/").lstrip("/")
            base = os.path.basename(norm)
            if base.lower() == "info.json":
                try:
                    info = json.loads(zf.read(name).decode("utf-8-sig"))
                except Exception:
                    info = {}
            elif base.lower().endswith(".dll") and base.lower() != "sdwmodfixes.shared.dll":
                plugin_id = base[:-4]
    return plugin_id, info


def build_plugins() -> tuple[dict | None, list[dict]]:
    shared_lib = None
    plugins_by_id: dict[str, dict] = {}
    if not PLUGINS_DIR.exists():
        return shared_lib, []

    for zip_path in sorted(PLUGINS_DIR.glob("*.zip")):
        if zip_path.name.lower().startswith("sdwmodfixes.shared"):
            ver = extract_version_from_name(zip_path.name)
            candidate = {
                "version": ver,
                "path": f"plugins/{zip_path.name}",
                "sizeBytes": zip_path.stat().st_size,
                "sha256": sha256_file(zip_path),
            }
            if shared_lib is None or semver_key(ver) > semver_key(shared_lib["version"]):
                shared_lib = candidate
            continue

        plugin_id, info = inspect_plugin_zip(zip_path)
        if not plugin_id:
            continue

        version = str(info.get("version") or extract_version_from_name(zip_path.name))
        entry = {
            "id": plugin_id,
            "name": str(info.get("name") or plugin_id),
            "version": version,
            "description": str(info.get("description") or ""),
            "targetModId": str(info.get("targetModId") or ""),
            "configEditor": str(
                info.get("configEditor")
                or ("schema" if isinstance(info.get("settings"), list) and len(info["settings"]) > 0 else "none")
            ),
            "hotReload": bool(info.get("hotReload", False)),
            "path": f"plugins/{zip_path.name}",
            "sizeBytes": zip_path.stat().st_size,
            "sha256": sha256_file(zip_path),
        }

        prev = plugins_by_id.get(plugin_id)
        if prev is None or semver_key(version) >= semver_key(prev["version"]):
            plugins_by_id[plugin_id] = entry

    ordered = sorted(plugins_by_id.values(), key=lambda x: x["name"].lower())
    return shared_lib, ordered


def main() -> None:
    r2_base = os.environ.get("R2_PUBLIC_BASE_URL", "https://resdw.qbhx123.top").rstrip("/")
    cnb_repo = os.environ.get("CNB_REPO_PATH", "resdw/resdw-github-sync").strip("/")
    gh_repo = os.environ.get("GITHUB_REPOSITORY", "qbhx224/resdw-registry").strip("/")

    smapi = build_smapi_entry()
    shared_lib, plugins = build_plugins()

    registry = {
        "schemaVersion": 1,
        "license": "GPL-3.0-only",
        "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mirrors": [
            {"id": "r2", "name": "官方加速 (R2)", "baseUrl": r2_base},
            {"id": "cnb", "name": "国内直连 (CNB)", "baseUrl": f"https://cnb.cool/{cnb_repo}/-/git/raw/main"},
            {"id": "github", "name": "GitHub 官方", "baseUrl": f"https://raw.githubusercontent.com/{gh_repo}/main"},
        ],
        "smapi": smapi,
        "sharedLib": shared_lib,
        "plugins": plugins,
    }

    OUTPUT.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {OUTPUT.name}: smapi={smapi['version'] if smapi else 'none'}, sharedLib={shared_lib['version'] if shared_lib else 'none'}, plugins={len(plugins)}")


if __name__ == "__main__":
    main()
