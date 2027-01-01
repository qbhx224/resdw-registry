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
import struct
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAUNCHER_DIR = ROOT / "launcher"
SMAPI_DIR = ROOT / "smapi"
PLUGINS_DIR = ROOT / "plugins"
COMPAT_DIR = ROOT / "compat"
BETA_DIR = ROOT / "beta"
OUTPUT = ROOT / "registry.json"
BETA_OUTPUT = BETA_DIR / "registry.json"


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
    m = re.search(r"-(\d+(?:\.\d+){1,3}(?:-[A-Za-z0-9._-]+)?)\.zip$", filename, re.IGNORECASE)
    return m.group(1) if m else "1.0.0"


def read_pe_file_version(dll_bytes: bytes) -> tuple[int, int, int, int] | None:
    """Read Windows PE VS_FIXEDFILEINFO FileVersion (major, minor, build, revision) without external deps."""
    sig = b"\xbd\x04\xef\xfe"  # 0xFEEF04BD little-endian
    offset = 0
    while True:
        idx = dll_bytes.find(sig, offset)
        if idx < 0 or idx + 16 > len(dll_bytes):
            return None
        _, struc_ver, ms, ls = struct.unpack_from("<IIII", dll_bytes, idx)
        # Standard VS_FIXEDFILEINFO dwStrucVersion is 0x00010000
        if struc_ver == 0x00010000:
            return (ms >> 16, ms & 0xFFFF, ls >> 16, ls & 0xFFFF)
        offset = idx + 4


def verify_smapi_zip(zip_path: Path, declared_version: str) -> None:
    """Verify SMAPI core zip omits SkiaSharp.dll and embeds matching FileVersion in StardewModdingAPI.dll."""
    smapi_dll_bytes = None
    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            base = os.path.basename(name.replace("\\", "/").lstrip("/")).lower()
            if base == "skiasharp.dll":
                raise SystemExit(f"ERROR: {zip_path.name} must not contain SkiaSharp.dll (found '{name}')")
            if base == "stardewmoddingapi.dll":
                smapi_dll_bytes = zf.read(name)

    if smapi_dll_bytes is None:
        raise SystemExit(f"ERROR: {zip_path.name} does not contain StardewModdingAPI.dll")

    pe_ver = read_pe_file_version(smapi_dll_bytes)
    if pe_ver is None:
        raise SystemExit(f"ERROR: Could not read PE FileVersion from StardewModdingAPI.dll inside {zip_path.name}")

    expected = semver_key(declared_version)
    actual_prefix = pe_ver[: len(expected)]
    if actual_prefix != expected:
        pe_str = ".".join(str(x) for x in pe_ver)
        raise SystemExit(
            f"ERROR: StardewModdingAPI.dll FileVersion ({pe_str}) in {zip_path.name} "
            f"does not match declared SMAPI version ({declared_version})"
        )


def verify_shared_lib_zip(zip_path: Path, declared_version: str) -> None:
    """Verify SDWModFixes.Shared.dll inside zip embeds a FileVersion matching declared_version."""
    dll_bytes = None
    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            base = os.path.basename(name.replace("\\", "/").lstrip("/")).lower()
            if base == "sdwmodfixes.shared.dll":
                dll_bytes = zf.read(name)
                break

    if dll_bytes is None:
        raise SystemExit(f"ERROR: {zip_path.name} does not contain SDWModFixes.Shared.dll")

    pe_ver = read_pe_file_version(dll_bytes)
    if pe_ver is None:
        raise SystemExit(f"ERROR: Could not read PE FileVersion from SDWModFixes.Shared.dll inside {zip_path.name}")

    expected = semver_key(declared_version)
    actual_prefix = pe_ver[: len(expected)]
    if actual_prefix != expected:
        pe_str = ".".join(str(x) for x in pe_ver)
        raise SystemExit(
            f"ERROR: SDWModFixes.Shared.dll FileVersion ({pe_str}) in {zip_path.name} "
            f"does not match sharedLib.version ({declared_version})"
        )


def build_launcher_entry(launcher_dir: Path = LAUNCHER_DIR, path_prefix: str = "launcher") -> dict | None:
    if not launcher_dir.exists():
        return None
    meta_path = launcher_dir / "meta.json"
    meta: dict = {}
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))

    target_file = str(meta.get("file") or "").strip()
    apk_path: Path | None = None
    if target_file:
        candidate = launcher_dir / target_file
        if not candidate.exists():
            raise SystemExit(f"ERROR: {path_prefix}/meta.json references missing APK '{target_file}'")
        apk_path = candidate
    else:
        apks = sorted(launcher_dir.glob("*.apk"))
        if not apks:
            return None
        apk_path = apks[-1]

    version = str(meta.get("version") or "").strip()
    if not version:
        m = re.search(r"resdw-launcher-(.+)\.apk$", apk_path.name, re.IGNORECASE)
        version = m.group(1) if m else "0.0.0"

    entry = {
        "version": version,
        "versionCode": int(meta.get("versionCode") or 0),
        "publishedAt": str(meta.get("publishedAt") or ""),
        "changelog": str(meta.get("changelog") or ""),
        "path": f"{path_prefix}/{apk_path.name}",
        "sizeBytes": apk_path.stat().st_size,
        "sha256": sha256_file(apk_path),
    }
    if isinstance(meta.get("i18n"), dict) and meta["i18n"]:
        entry["i18n"] = meta["i18n"]
    return entry


def build_smapi_entry(smapi_dir: Path = SMAPI_DIR, path_prefix: str = "smapi") -> dict | None:
    if not smapi_dir.exists():
        return None
    zips = sorted(smapi_dir.glob("*.zip"))
    if not zips:
        return None

    meta: dict = {}
    meta_path = smapi_dir / "meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))

    # Pick highest version zip
    best = max(zips, key=lambda p: semver_key(extract_version_from_name(p.name)))
    version = str(meta.get("version") or extract_version_from_name(best.name))
    verify_smapi_zip(best, version)
    entry = {
        "version": version,
        "minGameVersion": str(meta.get("minGameVersion") or "1.6.15.3"),
        "changelog": str(meta.get("changelog") or ""),
        "path": f"{path_prefix}/{best.name}",
        "sizeBytes": best.stat().st_size,
        "sha256": sha256_file(best),
    }
    if meta.get("buildCode") is not None:
        entry["buildCode"] = int(meta["buildCode"])
    if isinstance(meta.get("i18n"), dict) and meta["i18n"]:
        entry["i18n"] = meta["i18n"]
    return entry


def inspect_plugin_zip(zip_path: Path) -> tuple[str | None, dict]:
    """Return (plugin_id, info_dict) from inside a plugin zip and enforce <pluginId>/ wrapper dir."""
    plugin_id = None
    info: dict = {}
    file_entries: list[str] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            norm = name.replace("\\", "/").lstrip("/")
            if not norm or norm.endswith("/"):
                continue
            file_entries.append(norm)
            base = os.path.basename(norm)
            if base.lower() == "info.json":
                try:
                    info = json.loads(zf.read(name).decode("utf-8-sig"))
                except Exception:
                    info = {}
            elif base.lower().endswith(".dll") and base.lower() != "sdwmodfixes.shared.dll":
                plugin_id = base[:-4]

    if plugin_id:
        expected_prefix = f"{plugin_id.lower()}/"
        bad = [p for p in file_entries if not p.lower().startswith(expected_prefix)]
        if bad:
            raise SystemExit(
                f"ERROR: {zip_path.name} must wrap all plugin files inside '{plugin_id}/' "
                f"(invalid entries: {', '.join(bad[:5])})"
            )
    return plugin_id, info


def build_plugins(plugins_dir: Path = PLUGINS_DIR, path_prefix: str = "plugins") -> tuple[dict | None, list[dict]]:
    shared_lib = None
    plugins_by_id: dict[str, dict] = {}
    if not plugins_dir.exists():
        return shared_lib, []

    for zip_path in sorted(plugins_dir.glob("*.zip")):
        if zip_path.name.lower().startswith("sdwmodfixes.shared"):
            ver = extract_version_from_name(zip_path.name)
            verify_shared_lib_zip(zip_path, ver)
            candidate = {
                "version": ver,
                "path": f"{path_prefix}/{zip_path.name}",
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
            "path": f"{path_prefix}/{zip_path.name}",
            "sizeBytes": zip_path.stat().st_size,
            "sha256": sha256_file(zip_path),
        }
        if isinstance(info.get("i18n"), dict) and info["i18n"]:
            entry["i18n"] = info["i18n"]

        prev = plugins_by_id.get(plugin_id)
        if prev is None or semver_key(version) >= semver_key(prev["version"]):
            plugins_by_id[plugin_id] = entry

    ordered = sorted(plugins_by_id.values(), key=lambda x: x["name"].lower())
    return shared_lib, ordered


def build_compat_entry(compat_dir: Path = COMPAT_DIR, path_prefix: str = "compat") -> dict | None:
    path = compat_dir / "mod-compat.json"
    if not path.exists():
        return None

    try:
        contents = path.read_bytes()
        data = json.loads(contents)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise SystemExit(f"ERROR: Invalid {path_prefix}/mod-compat.json: {error}") from error

    if (
        not isinstance(data, dict)
        or type(data.get("schemaVersion")) is not int
        or data["schemaVersion"] != 1
        or not isinstance(data.get("version"), str)
        or not data["version"].strip()
        or not isinstance(data.get("rules"), list)
    ):
        raise SystemExit(f"ERROR: {path_prefix}/mod-compat.json requires schemaVersion 1, a version, and a rules array")

    return {
        "version": data["version"],
        "updatedAt": data.get("updatedAt", ""),
        "ruleCount": len(data["rules"]),
        "path": f"{path_prefix}/mod-compat.json",
        "sizeBytes": len(contents),
        "sha256": hashlib.sha256(contents).hexdigest(),
    }


def build_coop_relays() -> list[dict]:
    path = ROOT / "coop-relays.json"
    if not path.exists():
        return []
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise SystemExit("ERROR: coop-relays.json must contain an array")
    ids, uris = set(), set()
    for row in rows:
        if (not isinstance(row, dict)
                or not all(isinstance(row.get(k), str) and row[k] for k in ("id", "name", "uri", "region"))
                or not row["uri"].startswith(("tcp://", "wss://"))
                or type(row.get("priority")) is not int
                or not all(isinstance(row.get(k), bool) for k in ("enabled", "relayCapable"))
                or row["id"] in ids or row["uri"] in uris):
            raise SystemExit("ERROR: invalid or duplicate co-op relay")
        ids.add(row["id"])
        uris.add(row["uri"])
    return rows


def build_cloud_config() -> dict | None:
    path = ROOT / "cloud-config.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise SystemExit(f"ERROR: Invalid cloud-config.json: {error}") from error
    if not isinstance(data, dict):
        raise SystemExit("ERROR: cloud-config.json must be a JSON object")
    fb = data.get("feedback")
    if fb is not None:
        if not isinstance(fb, dict):
            raise SystemExit("ERROR: cloud-config.json feedback must be an object")
        relay_url = fb.get("relayUrl", "")
        if relay_url and (not isinstance(relay_url, str) or not relay_url.startswith("https://")):
            raise SystemExit("ERROR: cloud-config.json feedback.relayUrl must start with https://")
        enabled = fb.get("enabled", True)
        if not isinstance(enabled, bool):
            raise SystemExit("ERROR: cloud-config.json feedback.enabled must be a boolean")
    return data


def main() -> None:
    r2_base = os.environ.get("R2_PUBLIC_BASE_URL", "https://resdw.qbhx123.top").rstrip("/")
    cnb_repo = os.environ.get("CNB_REPO_PATH", "resdw/resdw-github-sync").strip("/")
    gh_repo = os.environ.get("GITHUB_REPOSITORY", "qbhx224/resdw-registry").strip("/")

    launcher = build_launcher_entry()
    smapi = build_smapi_entry()
    shared_lib, plugins = build_plugins()
    compat = build_compat_entry()
    cloud_config = build_cloud_config()

    registry = {
        "schemaVersion": 1,
        "license": "GPL-3.0-only",
        "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mirrors": [
            {
                "id": "r2",
                "name": "官方加速 (R2)",
                "i18n": {"zh_Hant": {"name": "官方加速 (R2)"}, "en": {"name": "Official CDN (R2)"}},
                "baseUrl": r2_base,
            },
            {
                "id": "cnb",
                "name": "国内直连 (CNB)",
                "i18n": {"zh_Hant": {"name": "國內直連 (CNB)"}, "en": {"name": "China Direct (CNB)"}},
                "baseUrl": f"https://cnb.cool/{cnb_repo}/-/git/raw/main",
            },
            {
                "id": "github",
                "name": "GitHub 官方",
                "i18n": {"zh_Hant": {"name": "GitHub 官方"}, "en": {"name": "GitHub Official"}},
                "baseUrl": f"https://raw.githubusercontent.com/{gh_repo}/main",
            },
        ],
        "launcher": launcher,
        "smapi": smapi,
        "sharedLib": shared_lib,
        "plugins": plugins,
        "coopRelays": build_coop_relays(),
    }
    if compat is not None:
        registry["compat"] = compat
    if cloud_config is not None:
        registry["cloudConfig"] = cloud_config

    OUTPUT.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Generated {OUTPUT.name}: launcher={launcher['version'] if launcher else 'none'}, "
        f"smapi={smapi['version'] if smapi else 'none'}, "
        f"sharedLib={shared_lib['version'] if shared_lib else 'none'}, plugins={len(plugins)}, "
        f"compat={compat['version'] if compat else 'none'}"
    )

    if BETA_DIR.exists():
        beta_launcher = build_launcher_entry(BETA_DIR / "launcher", "beta/launcher") or launcher
        beta_smapi = build_smapi_entry(BETA_DIR / "smapi", "beta/smapi") or smapi
        beta_shared, beta_plugin_overrides = build_plugins(BETA_DIR / "plugins", "beta/plugins")
        merged_plugins = {p["id"].lower(): p for p in plugins}
        for bp in beta_plugin_overrides:
            merged_plugins[bp["id"].lower()] = bp
        ordered_beta_plugins = sorted(merged_plugins.values(), key=lambda x: x["name"].lower())
        beta_registry = {
            "schemaVersion": 1,
            "channel": "beta",
            "license": "GPL-3.0-only",
            "updatedAt": registry["updatedAt"],
            "mirrors": registry["mirrors"],
            "launcher": beta_launcher,
            "smapi": beta_smapi,
            "sharedLib": beta_shared or shared_lib,
            "plugins": ordered_beta_plugins,
            "coopRelays": registry["coopRelays"],
        }
        beta_compat = build_compat_entry(BETA_DIR / "compat", "beta/compat") or compat
        if beta_compat is not None:
            beta_registry["compat"] = beta_compat
        if cloud_config is not None:
            beta_registry["cloudConfig"] = cloud_config
        BETA_OUTPUT.write_text(json.dumps(beta_registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            f"Generated beta/{BETA_OUTPUT.name}: launcher={beta_launcher['version'] if beta_launcher else 'none'}, "
            f"smapi={beta_smapi['version'] if beta_smapi else 'none'}, "
            f"plugins={len(ordered_beta_plugins)} (beta overrides={len(beta_plugin_overrides)})"
        )


if __name__ == "__main__":
    main()
