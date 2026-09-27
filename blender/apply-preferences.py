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

def apply_settings():
    base_dir = get_script_dir()
    config_dir = os.path.join(base_dir, "blender-config")
    json_path = os.path.join(config_dir, "config.json")

    if not os.path.exists(json_path):
        raise FileNotFoundError(f"설정 파일을 찾을 수 없습니다: {json_path}")

    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # 1. Extensions 설치
    enabled_addons = data.get("addons", [])
    for addon in enabled_addons:
        installed = [mod.__name__ for mod in addon_utils.modules()]
        if addon not in installed:
            print(f"[{addon}] 모듈이 없습니다. 설치를 시도합니다...")
            try:
                bpy.ops.extensions.package_install(pkg_id=addon)
            except Exception as e:
                print(f"'{addon}' 설치 실패: {e}")
        
        if addon in [mod.__name__ for mod in addon_utils.modules()]:
            addon_utils.enable(addon, default_set=True)

    # 2. Preferences 복원
    prefs = bpy.context.preferences
    pref_data = data.get("preferences", {})
    for cat, cat_data in pref_data.items():
        if hasattr(prefs, cat):
            cat_obj = getattr(prefs, cat)
            for prop, val in cat_data.items():
                try:
                    setattr(cat_obj, prop, val)
                except:
                    pass

    # 3. Presets 복원
    presets_data = data.get("presets", {})
    presets_path = bpy.utils.user_resource('SCRIPTS', path="presets")
    for rel_path, content in presets_data.items():
        full_path = os.path.join(presets_path, rel_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(content)

    # 4. Keymap 복원
    keymap_data = data.get("keymap")
    if keymap_data:
        temp_km_path = os.path.join(tempfile.gettempdir(), "temp_keymap_import.py")
        with open(temp_km_path, 'w', encoding='utf-8') as f:
            f.write(keymap_data)
        
        try:
            # 커스텀 키맵을 완벽히 덮어쓰도록 가져오기
            bpy.ops.preferences.keyconfig_import(filepath=temp_km_path, keep_original=False)
            
            # 새로 불러온 키맵이 즉시 반영되도록 트리거
            prefs.keymap.active_keyconfig = prefs.keymap.active_keyconfig
            print("Keymap이 성공적으로 복원되었습니다.")
        except Exception as e:
            print(f"Keymap import failed: {e}")
        finally:
            if os.path.exists(temp_km_path):
                os.remove(temp_km_path)

    bpy.ops.wm.save_userpref()
    print("모든 설정값이 성공적으로 적용 및 저장되었습니다! (완벽한 적용을 위해 Blender를 한 번 재시작 해주세요)")

apply_settings()