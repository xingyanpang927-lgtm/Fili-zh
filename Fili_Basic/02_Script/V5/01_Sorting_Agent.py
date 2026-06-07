import os
import json
import shutil
import time
import re

# ================= NO_AI BUILD =================
# Pure script / algorithm version — NO vision model, NO Ollama.
# Categories are assigned by deterministic metadata heuristics (EXIF + file
# signals) instead of llama3.2-vision. Inherently approximate: anything the
# rules can't place lands in 05_Unsorted, and the Manual Route popup is the
# designed override.
# ===============================================

# Pillow — used to read EXIF (camera make/model/software) + dimensions.
try:
    from PIL import Image, ExifTags
    _PIL_OK = True
    _T          = {v: k for k, v in ExifTags.TAGS.items()}
    _TAG_MAKE   = _T.get('Make')
    _TAG_MODEL  = _T.get('Model')
    _TAG_SOFT   = _T.get('Software')
except Exception:
    _PIL_OK = False

print("🟢 已激活: [阶段一] 前置分拣机 (Sorting Agent · NO_AI 元数据启发式)")

SCRIPT_DIR    = os.path.dirname(os.path.abspath(__file__))
RAW_DROP_DIR  = os.path.abspath(os.path.join(SCRIPT_DIR, "../../00_Raw_Drop"))
MATERIALS_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "../../03_Materials"))
CONFIG_PATH   = os.path.abspath(os.path.join(SCRIPT_DIR, "../../config.json"))

# ================= 槽位系统：从 config.json 读取当前激活槽位 =================
try:
    with open(CONFIG_PATH, 'r') as f:
        config = json.load(f)
    CURRENT_SLOT = config.get("active_slot", "Slot_A")
    PROJECT_NAME = config.get("slots", {}).get(CURRENT_SLOT, CURRENT_SLOT)
except Exception as e:
    print(f"⚠️ 无法读取 config.json，使用默认槽位 Slot_A: {e}")
    CURRENT_SLOT = "Slot_A"
    PROJECT_NAME = "Project"

print(f"🎯 当前激活槽位: {CURRENT_SLOT}  →  项目: {PROJECT_NAME}")
print("💡 如需切换项目，请在控制面板修改 active_slot。\n")

# 🌟 目标大分类的文件夹映射（与 AI 版一致）
SLOTTED_FOLDERS = {
    "PrimaryResearch":   "01_PrimaryResearch",
    "Workshops":         "02_Workshops",
    "SecondaryResearch": "03_SecondaryResearch",
    "Process":           "04_Process",
}
FLAT_FOLDERS = {
    "Unsorted": "05_Unsorted",
}
TARGET_FOLDERS = {**SLOTTED_FOLDERS, **FLAT_FOLDERS}

# 自动创建所需的物理文件夹（含槽位子文件夹）
if not os.path.exists(RAW_DROP_DIR):
    os.makedirs(RAW_DROP_DIR)
    print("🚨 找不到 00_Raw_Drop 文件夹！已自动创建。")
    print("👉 请先把图片扔进 00_Raw_Drop，然后重新运行本脚本！")
    exit()

for folder_name in SLOTTED_FOLDERS.values():
    os.makedirs(os.path.join(MATERIALS_DIR, folder_name, CURRENT_SLOT), exist_ok=True)
for folder_name in FLAT_FOLDERS.values():
    os.makedirs(os.path.join(MATERIALS_DIR, folder_name), exist_ok=True)

# ================= 元数据启发式分拣 (NO AI) =================
# Software fields that signal the student's OWN digital design work → Process
DESIGN_SOFTWARE = (
    'photoshop', 'illustrator', 'indesign', 'figma', 'affinity', 'sketch',
    'blender', 'rhino', 'procreate', 'gimp', 'lightroom', 'cinema 4d', 'c4d',
    'after effects', 'premiere', 'krita', 'inkscape',
)

def _read_meta(path):
    """Return (make, model, software, width, height). Empty/0 on failure or
    for formats Pillow can't open natively (.heic / .dng / .psd)."""
    if not _PIL_OK:
        return (None, None, None, 0, 0)
    ext = os.path.splitext(path)[1].lower()
    if ext in ('.heic', '.dng', '.psd'):
        return (None, None, None, 0, 0)
    try:
        with Image.open(path) as im:
            w, h = im.size
            ex = im.getexif()
            return (ex.get(_TAG_MAKE), ex.get(_TAG_MODEL), ex.get(_TAG_SOFT), w, h)
    except Exception:
        return (None, None, None, 0, 0)

def classify(path):
    """Deterministic category from metadata signals.

    Decision tree (first match wins):
      1. Real-world photograph  → Workshops   (HEIC, or has a camera EXIF make/model)
      2. Screenshot             → Process     (filename says screenshot / screen shot)
      3. Design-app file/export → Process     (.psd/.dng, or design-software EXIF)
      4. Other raster (jpg/png/webp/gif, no camera/design signal) → SecondaryResearch
      5. Anything else          → Unsorted

    NOTE: PrimaryResearch (mind maps / concept diagrams) has no reliable metadata
    signature, so it is never auto-assigned — route those via Manual Route.
    """
    name = os.path.basename(path).lower()
    ext  = os.path.splitext(name)[1]
    make, model, software, w, h = _read_meta(path)
    sw   = (str(software) if software else '').lower()
    has_camera = bool(make or model)

    # 1. Real-world photography → Workshops
    if ext == '.heic':
        return "Workshops"
    if has_camera:
        return "Workshops"

    # 2. Screenshots → Process (own design software, per project convention)
    if 'screenshot' in name or 'screen shot' in name or 'screen_shot' in name:
        return "Process"

    # 3. Design-app working files / exports → Process
    if ext in ('.psd', '.dng'):
        return "Process"
    if any(s in sw for s in DESIGN_SOFTWARE):
        return "Process"

    # 4. Remaining saved / downloaded rasters → SecondaryResearch
    if ext in ('.jpg', '.jpeg', '.png', '.webp', '.gif'):
        return "SecondaryResearch"

    # 5. Fallback
    return "Unsorted"

# ================= 物理分发流水线 =================
def run_sorting_pipeline():
    valid_exts = ('.jpg', '.jpeg', '.png', '.webp', '.heic', '.dng', '.psd', '.gif',
                  '.JPG', '.JPEG', '.PNG', '.WEBP', '.HEIC', '.DNG', '.PSD', '.GIF')
    raw_images = [img for img in os.listdir(RAW_DROP_DIR)
                  if img.endswith(valid_exts) and not img.startswith('.')]

    if not raw_images:
        print(f"📭 {RAW_DROP_DIR} 文件夹是空的，没有需要分拣的图片！")
        return

    print(f"\n🚀 开始元数据分拣流水线！共发现 {len(raw_images)} 张待处理图片...\n")

    success_count = 0
    tally = {}
    for img_name in raw_images:
        source_path = os.path.join(RAW_DROP_DIR, img_name)

        # 1. 元数据判定（无 AI）
        category_key  = classify(source_path)
        target_folder = TARGET_FOLDERS.get(category_key, "05_Unsorted")
        tally[category_key] = tally.get(category_key, 0) + 1

        # 2. 智能重命名（带上原时间戳，防止重名覆盖）
        try:
            timestamp = time.strftime("%Y%m%d_%H%M%S",
                                      time.localtime(os.path.getctime(source_path)))
        except Exception:
            timestamp = "Unknown"

        clean_name = img_name.replace(" ", "_")
        new_name   = f"{category_key}_{timestamp}_{clean_name}"

        # 槽位路由：四大分类 → 激活槽位子文件夹；Unsorted → 扁平
        if category_key in SLOTTED_FOLDERS:
            target_path = os.path.join(MATERIALS_DIR, target_folder, CURRENT_SLOT, new_name)
        else:
            target_path = os.path.join(MATERIALS_DIR, target_folder, new_name)

        # 3. 物理移动并重命名
        shutil.move(source_path, target_path)

        status_icon = "⚠️" if target_folder == "05_Unsorted" else "✅"
        print(f"{status_icon} 已分拣: {img_name}\n    └─ 移至 -> {target_folder}/{new_name}")
        success_count += 1

    print(f"\n✨ 分拣任务结束！成功处理 {success_count} 张图片。")
    print("📊 分类统计: " + "  ".join(f"{k}={v}" for k, v in sorted(tally.items())))
    print("ℹ️  元数据启发式为近似分类 — 用 Manual Route 修正错误（尤其 PrimaryResearch 思维导图）。")
    print("👉 下一步: 运行 Auto_Agent_V5.py 开始排版。")

if __name__ == "__main__":
    if not _PIL_OK:
        print("⚠️ 未检测到 Pillow — 元数据分拣将退化为仅按扩展名。建议安装: pip3.11 install Pillow")
    run_sorting_pipeline()
