
import bpy
import json
import os
import re
from pathlib import Path

# ============================================================
# Blender Config Dumper
# ============================================================

CONFIG_DIR_NAME = "blender-config"

SENSITIVE_WORDS = (
    "password", "passwd", "secret", "token",
    "access_key", "api_key", "credential",
)


def get_config_dir():
    """Text Block의 외부 파일 경로를 우선 사용."""
    text = getattr(bpy.context.space_data, "text", None)

    if text and text.filepath:
        base = Path(bpy.path.abspath(text.filepath)).resolve().parent
    elif bpy.data.filepath:
        base = Path(bpy.data.filepath).resolve().parent
    else:
        base = Path(bpy.utils.user_resource("CONFIG"))

    path = base / CONFIG_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def safe_name(name):
    return re.sub(r"[^a-zA-Z0-9_.-]", "_", name)


def is_sensitive(name):
    name = name.lower()
    return any(word in name for word in SENSITIVE_WORDS)



def to_json_value(value):
    """Blender 타입을 포함해 JSON 직렬화 가능한 값으로 변환."""

    if value is None or isinstance(value, (str, int, float, bool)):
        return value

    # Blender 수학 타입: Vector, Euler, Quaternion, Color 등
    # iterable 객체를 리스트로 변환
    if hasattr(value, "to_list"):
        try:
            return value.to_list()
        except Exception:
            pass

    # Vector, Euler, Quaternion, Color 등의 iterable 처리
    if not isinstance(value, (str, bytes, dict)):
        try:
            return [to_json_value(v) for v in value]
        except (TypeError, ValueError):
            pass

    if isinstance(value, dict):
        return {
            str(k): to_json_value(v)
            for k, v in value.items()
        }

    if isinstance(value, (set, frozenset, list, tuple)):
        return [to_json_value(v) for v in value]

    # JSON에 직접 저장할 수 없는 객체는 제외
    return None


def serialize_rna(obj, depth=0):
    """RNA 설정값을 재귀적으로 직렬화."""
    if obj is None or depth > 5:
        return {}

    result = {}

    try:
        props = obj.bl_rna.properties
    except Exception:
        return result

    for prop in props:
        name = prop.identifier

        if name == "rna_type" or is_sensitive(name):
            continue

        if getattr(prop, "is_readonly", False):
            continue

        try:
            value = getattr(obj, name)
        except Exception:
            continue

        try:
            if prop.type == "POINTER":
                if value is None:
                    continue
                nested = serialize_rna(value, depth + 1)
                if nested:
                    result[name] = nested

            elif prop.type == "COLLECTION":
                # 동적 컬렉션은 일반 설정으로 취급하지 않음
                continue

            else:
                converted = to_json_value(value)
                if converted is not None:
                    result[name] = converted

        except Exception:
            continue

    return result


def write_json(filename, data):
    path = get_config_dir() / filename
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("[Config] Saved:", path)


# ============================================================
# Preferences
# ============================================================

def dump_preferences():
    prefs = bpy.context.preferences

    data = {
        "blender_version": bpy.app.version_string,
        "system": serialize_rna(prefs.system),
        "view": serialize_rna(prefs.view),
        "inputs": serialize_rna(prefs.inputs),
        "filepaths": serialize_rna(prefs.filepaths),
        "edit": serialize_rna(prefs.edit),
        "active_section": getattr(prefs, "active_section", ""),
        "addons": {},
    }

    for addon in prefs.addons:
        module = addon.module
        try:
            addon_prefs = addon.preferences
            data["addons"][module] = serialize_rna(addon_prefs)
        except Exception:
            continue

    write_json("preferences.json", data)


# ============================================================
# Keymaps
# ============================================================


def dump_keymaps():
    config_dir = get_config_dir()
    filepath = str(config_dir / "keymap.py")

    result = bpy.ops.preferences.keyconfig_export(
        filepath=filepath,
        all=False,
    )

    if "FINISHED" in result:
        print("[Config] Keymap exported:", filepath)
    else:
        print("[Config] Keymap export failed:", result)


# ============================================================
# Extensions / Add-ons
# ============================================================

def dump_extensions():
    prefs = bpy.context.preferences

    extensions = {
        "installed_addons": [],
        "repositories": [],
    }

    # 활성화 여부와 무관하게 설치된 것으로 등록된 모듈
    for addon in prefs.addons:
        module = addon.module
        entry = {
            "module": module,
            "is_extension": module.startswith("bl_ext."),
        }

        if module.startswith("bl_ext."):
            parts = module.split(".")
            if len(parts) >= 3:
                entry["repo"] = parts[1]
                entry["package"] = parts[2]

        extensions["installed_addons"].append(entry)

    # Extension 저장소 정보
    try:
        repos = prefs.extensions_repos
        for repo in repos:
            extensions["repositories"].append({
                "name": repo.name,
                "module": repo.module,
                "remote_url": repo.remote_url,
                "enabled": repo.enabled,
                "use_remote_url": repo.use_remote_url,
            })
    except Exception as exc:
        print("[Config] Repository dump warning:", exc)

    write_json("extensions.json", extensions)


# ============================================================
# Export Presets
# ============================================================

def dump_export_presets():
    """Export operator preset 파일의 텍스트 내용을 JSON에 저장."""
    presets = []

    for root in bpy.utils.script_paths():
        preset_root = Path(root) / "presets" / "operator"

        if not preset_root.is_dir():
            continue

        for file in preset_root.rglob("*.py"):
            try:
                relative = file.relative_to(preset_root).as_posix()

                presets.append({
                    "relative_path": relative,
                    "content": file.read_text(encoding="utf-8"),
                })
            except Exception as exc:
                print("[Config] Preset read warning:", file, exc)

    write_json("export_presets.json", {
        "presets": presets,
    })


# ============================================================
# Run
# ============================================================

def main():
    print("\n========== Blender Config Dump ==========")
    print("Blender:", bpy.app.version_string)
    print("Output:", get_config_dir())

    dump_preferences()
    dump_keymaps()
    dump_extensions()
    dump_export_presets()

    print("========== Dump Complete ==========\n")


main()