import bpy
import os
import json
import tempfile
import addon_utils

def get_script_dir():
    for area in bpy.context.screen.areas:
        if area.type == 'TEXT_EDITOR':
            text = area.spaces.active.text
            if text and text.filepath:
                return os.path.dirname(os.path.abspath(text.filepath))
    for text in bpy.data.texts:
        if text.filepath:
            return os.path.dirname(os.path.abspath(text.filepath))
    raise RuntimeError("파일 경로를 찾을 수 없습니다. 스크립트를 디스크에 파일로 저장(Open)한 뒤 실행해주세요.")

def dump_settings():
    base_dir = get_script_dir()
    config_dir = os.path.join(base_dir, "blender-config")
    os.makedirs(config_dir, exist_ok=True)
    
    data = {}

    # 1. Extensions / Add-ons 저장
    enabled_addons = []
    for mod in addon_utils.modules():
        is_default, is_enabled = addon_utils.check(mod.__name__)
        if is_enabled:
            enabled_addons.append(mod.__name__)
    data["addons"] = enabled_addons

    # 2. Preferences (keymap 체크박스 설정 포함) 저장
    prefs = bpy.context.preferences
    pref_data = {}
    # 'keymap' 카테고리를 추가하여 "Tab for Pie Menu" 같은 체크박스 설정도 캡처
    categories = ['view', 'edit', 'inputs', 'system', 'filepaths', 'keymap']
    for cat in categories:
        cat_data = {}
        if hasattr(prefs, cat):
            cat_obj = getattr(prefs, cat)
            for prop in cat_obj.bl_rna.properties.keys():
                if prop == 'rna_type': continue
                if not cat_obj.is_property_readonly(prop):
                    try:
                        val = getattr(cat_obj, prop)
                        if isinstance(val, (int, float, str, bool)):
                            cat_data[prop] = val
                    except:
                        pass
        pref_data[cat] = cat_data
    data["preferences"] = pref_data

    # 3. Export Presets 저장
    presets_data = {}
    presets_path = bpy.utils.user_resource('SCRIPTS', path="presets")
    if os.path.exists(presets_path):
        for root, dirs, files in os.walk(presets_path):
            for file in files:
                if file.endswith('.py'):
                    full_path = os.path.join(root, file)
                    rel_path = os.path.relpath(full_path, presets_path)
                    with open(full_path, 'r', encoding='utf-8') as f:
                        presets_data[rel_path] = f.read()
    data["presets"] = presets_data

    # 4. Keymap 전체 저장 (all=True 옵션으로 할당 해제 내역까지 완벽 캡처)
    temp_km_path = os.path.join(tempfile.gettempdir(), "temp_keymap.py")
    try:
        bpy.ops.preferences.keyconfig_export(filepath=temp_km_path, all=True)
        with open(temp_km_path, 'r', encoding='utf-8') as f:
            data["keymap"] = f.read()
    except Exception as e:
        print(f"Keymap export failed: {e}")
    finally:
        if os.path.exists(temp_km_path):
            os.remove(temp_km_path)

    json_path = os.path.join(config_dir, "config.json")
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4)
        
    print(f"설정값이 성공적으로 덤프되었습니다! 위치: {json_path}")

dump_settings()