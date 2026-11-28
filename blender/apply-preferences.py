
import bpy
import json
import os
import re
from pathlib import Path

# ============================================================
# Blender Config Applier
# ============================================================

CONFIG_DIR_NAME = "blender-config"

SENSITIVE_WORDS = (
    "password", "passwd", "secret", "token",
    "access_key", "api_key", "credential",
)


def get_config_dir():
    text = getattr(bpy.context.space_data, "text", None)

    if text and text.filepath:
        base = Path(bpy.path.abspath(text.filepath)).resolve().parent
    elif bpy.data.filepath:
        base = Path(bpy.data.filepath).resolve().parent
    else:
        base = Path(bpy.utils.user_resource("CONFIG"))

    return base / CONFIG_DIR_NAME


def read_json(filename):
    path = get_config_dir() / filename

    if not path.is_file():
        raise FileNotFoundError(f"Config not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def is_sensitive(name):
    name = name.lower()
    return any(word in name for word in SENSITIVE_WORDS)


# ============================================================
# Generic RNA Restore
# ============================================================

def apply_rna(obj, data, depth=0):
    if obj is None or depth > 5:
        return

    try:
        props = obj.bl_rna.properties
    except Exception:
        return

    for name, value in data.items():
        if name == "rna_type" or is_sensitive(name):
            continue

        prop = props.get(name)
        if prop is None:
            continue

        try:
            if prop.is_readonly:
                continue

            current = getattr(obj, name)

            if prop.type == "POINTER":
                if isinstance(value, dict) and current is not None:
                    apply_rna(current, value, depth + 1)

            elif prop.type == "COLLECTION":
                continue

            else:
                setattr(obj, name, value)

        except Exception as exc:
            print(f"[Config] Skip {name}: {exc}")


# ============================================================
# Preferences
# ============================================================

def apply_preferences():
    data = read_json("preferences.json")
    prefs = bpy.context.preferences

    for name in ("system", "view", "inputs", "filepaths", "edit"):
        if name in data:
            apply_rna(getattr(prefs, name, None), data[name])

    # Add-on Preferences
    for module, values in data.get("addons", {}).items():
        try:
            addon = prefs.addons.get(module)

            if addon is None:
                print("[Config] Add-on not enabled:", module)
                continue

            apply_rna(addon.preferences, values)

        except Exception as exc:
            print("[Config] Add-on preference warning:", module, exc)

    print("[Config] Preferences applied")


# ============================================================
# Extension Repositories
# ============================================================

def apply_repositories(data):
    prefs = bpy.context.preferences
    repos = prefs.extensions.repos

    existing = {
        repo.name: repo
        for repo in repos
    }

    for repo_data in data.get("repositories", []):
        name = repo_data.get("name")
        url = repo_data.get("remote_url", "")

        if not name or name in existing:
            continue

        if not url:
            continue

        try:
            bpy.ops.preferences.extension_repo_add(
                name=name,
                remote_url=url,
                type="REMOTE",
            )
            print("[Config] Repository added:", name)

        except Exception as exc:
            print(
                "[Config] Repository add failed:",
                name, exc
            )


# ============================================================
# Extensions
# ============================================================


def install_extension(repo_name, package):
    prefs = bpy.context.preferences

    # Blender 5.1 Extension 저장소 접근
    repos = prefs.extensions.repos

    repo = next(
        (
            r for r in repos
            if r.module == repo_name or r.name == repo_name
        ),
        None,
    )

    if repo is None:
        print("[Config] Repository not found:", repo_name)
        return False

    try:
        result = bpy.ops.extensions.package_install(
            repo_directory=repo.directory,
            pkg_id=package,
            enable_on_install=True,
        )

        if "FINISHED" in result:
            print("[Config] Extension install requested:", package)
            return True

        print("[Config] Extension install result:", result)

    except Exception as exc:
        print("[Config] Extension install failed:", package, exc)

    return False


def apply_extensions():
    data = read_json("extensions.json")

    apply_repositories(data)

    for entry in data.get("installed_addons", []):
        module = entry.get("module")
        if not module:
            continue

        if bpy.context.preferences.addons.get(module):
            continue

        if entry.get("is_extension"):
            repo = entry.get("repo")
            package = entry.get("package")

            if repo and package:
                install_extension(repo, package)

        else:
            print(
                "[Config] Legacy add-on requires manual installation:",
                module,
            )

    try:
        bpy.ops.preferences.addon_refresh()
    except Exception:
        pass

    for entry in data.get("installed_addons", []):
        module = entry.get("module")
        if not module:
            continue

        try:
            if bpy.context.preferences.addons.get(module):
                continue

            bpy.ops.preferences.addon_enable(module=module)
            print("[Config] Add-on enabled:", module)

        except Exception as exc:
            print(
                "[Config] Add-on enable failed:",
                module, exc
            )


# ============================================================
# Keymaps
# ============================================================

def set_operator_properties(item, properties):
    for name, value in properties.items():
        if is_sensitive(name):
            continue

        try:
            prop = item.properties.bl_rna.properties.get(name)
            if prop is None or prop.is_readonly:
                continue

            setattr(item.properties, name, value)

        except Exception as exc:
            print("[Config] Keymap property skipped:", name, exc)


def find_matching_item(keymap, item_data):
    """같은 오퍼레이터와 이벤트를 가진 항목을 찾음."""
    for item in keymap.keymap_items:
        if (
            item.idname == item_data.get("idname")
            and item.type == item_data.get("type")
            and item.value == item_data.get("value")
            and item.shift == item_data.get("shift", False)
            and item.ctrl == item_data.get("ctrl", False)
            and item.alt == item_data.get("alt", False)
            and item.oskey == item_data.get("oskey", False)
            and item.key_modifier == item_data.get("key_modifier", "NONE")
        ):
            return item

    return None



def apply_keymaps():
    filepath = str(get_config_dir() / "keymap.py")

    if not os.path.isfile(filepath):
        print("[Config] Keymap file not found:", filepath)
        return

    try:
        result = bpy.ops.preferences.keyconfig_import(
            filepath=filepath,
            keep_original=False,
        )

        print("[Config] Keymap import result:", result)

    except Exception as exc:
        print("[Config] Keymap import failed:", exc)


# ============================================================
# Export Presets
# ============================================================

def apply_export_presets():
    data = read_json("export_presets.json")
    count = 0

    # Blender의 사용자 스크립트 경로 중 첫 번째 경로를 사용
    roots = bpy.utils.script_paths()
    if not roots:
        print("[Config] No script path found")
        return

    preset_root = Path(roots[0]) / "presets" / "operator"

    for entry in data.get("presets", []):
        relative = entry.get("relative_path", "")
        content = entry.get("content", "")

        rel = Path(relative)

        # 경로 이탈 및 절대경로 차단
        if rel.is_absolute() or ".." in rel.parts:
            print("[Config] Unsafe preset path skipped:", relative)
            continue

        if not relative.endswith(".py"):
            continue

        target = preset_root / rel

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            count += 1

        except Exception as exc:
            print("[Config] Preset restore failed:", relative, exc)

    print("[Config] Presets restored:", count)


# ============================================================
# Run
# ============================================================

def main():
    print("\n========== Blender Config Apply ==========")
    print("Blender:", bpy.app.version_string)
    print("Input:", get_config_dir())

    apply_extensions()
    apply_preferences()
    apply_keymaps()
    apply_export_presets()

    try:
        bpy.ops.wm.save_userpref()
        print("[Config] Preferences saved")
    except Exception as exc:
        print("[Config] Save preferences warning:", exc)

    print("========== Apply Complete ==========\n")


main()