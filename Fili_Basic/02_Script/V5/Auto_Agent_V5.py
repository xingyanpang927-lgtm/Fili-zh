import os
import json
import sys
import time
import glob
import subprocess

# ================= NO_AI BUILD =================
# Pure script / algorithm typesetting engine — NO vision model, NO Ollama,
# NO AI tag cache, NO taxonomy/Brain Builder.
#   - "family" (medium) derived from file metadata, not vision
#   - pages cluster by date + metadata family
#   - captions = "Fig.N  Category · Date"  (deterministic, no AI text)
#   - count-only template selection, EXIF orientation baking, delta mode: kept
# ===============================================

# Pillow — required for EXIF orientation baking AND metadata family inference.
try:
    from PIL import Image, ImageOps, ExifTags
    _PIL_OK = True
    _T          = {v: k for k, v in ExifTags.TAGS.items()}
    _TAG_MAKE   = _T.get('Make')
    _TAG_MODEL  = _T.get('Model')
    _TAG_SOFT   = _T.get('Software')
except Exception:
    _PIL_OK = False

print("🟢 已激活: [NO_AI 排版引擎] — 元数据聚类 + 容量模板 + 方向校正（无 AI）")

SCRIPT_DIR    = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT  = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
MATERIALS_DIR = os.path.join(PROJECT_ROOT, "03_Materials")
CONFIG_PATH   = os.path.join(PROJECT_ROOT, "config.json")
LAST_RUN_PATH = os.path.join(PROJECT_ROOT, "04_Blueprint/last_run.json")
ORIENTED_DIR  = os.path.join(PROJECT_ROOT, "04_Blueprint/_oriented")  # upright copies of EXIF-rotated images

# Delta mode — pass --delta on the command line (control panel does this automatically)
DELTA_MODE = "--delta" in sys.argv

def load_last_run():
    """Return the Unix timestamp of the last successful full run, or None."""
    try:
        with open(LAST_RUN_PATH, 'r') as f:
            return json.load(f).get("timestamp")
    except Exception:
        return None

def save_last_run(blueprint_path, page_count, image_count):
    """Persist a watermark after a successful full run."""
    with open(LAST_RUN_PATH, 'w') as f:
        json.dump({
            "timestamp":       time.time(),
            "timestamp_human": time.strftime("%Y-%m-%d %H:%M:%S"),
            "blueprint_file":  blueprint_path,
            "page_count":      page_count,
            "image_count":     image_count,
        }, f, indent=4)

# ================= EXIF Date Helper =================
def get_photo_date(file_path):
    """Get actual photo capture date via macOS Spotlight (reads EXIF).
    Falls back to filename timestamp, then filesystem ctime."""
    try:
        result = subprocess.run(
            ['mdls', '-name', 'kMDItemContentCreationDate', file_path],
            capture_output=True, text=True, timeout=5
        )
        output = result.stdout.strip()
        if '=' in output and '(null)' not in output:
            date_part = output.split('=')[1].strip()[:10]
            return date_part.replace('-', '.')
    except Exception:
        pass

    import re
    filename = os.path.basename(file_path)
    match = re.search(r'_(\d{8})_\d{6}_', filename)
    if match:
        ts = match.group(1)
        return f"{ts[:4]}.{ts[4:6]}.{ts[6:8]}"

    return time.strftime("%Y.%m.%d", time.localtime(os.path.getctime(file_path)))

# ================= Metadata Family (medium inference, NO AI) =================
def _read_meta(path):
    """Return (make, model, software). Empty for formats Pillow can't open."""
    if not _PIL_OK:
        return (None, None, None)
    ext = os.path.splitext(path)[1].lower()
    if ext in ('.heic', '.dng', '.psd'):
        return (None, None, None)
    try:
        with Image.open(path) as im:
            ex = im.getexif()
            return (ex.get(_TAG_MAKE), ex.get(_TAG_MODEL), ex.get(_TAG_SOFT))
    except Exception:
        return (None, None, None)

_DESIGN_SOFTWARE = (
    'photoshop', 'illustrator', 'indesign', 'figma', 'affinity', 'sketch',
    'blender', 'rhino', 'procreate', 'gimp', 'lightroom', 'cinema 4d', 'c4d',
    'after effects', 'premiere', 'krita', 'inkscape',
)

def metadata_family(path):
    """Coarse medium bucket from metadata only (no vision).

    Returns one of the canonical FAMILY_BUCKET labels:
      Photo  — camera EXIF present, or HEIC/DNG (camera/raw)
      Screen — filename indicates a screenshot
      Render — everything else (digital export / design file)
    """
    name = os.path.basename(path).lower()
    ext  = os.path.splitext(name)[1]
    make, model, software = _read_meta(path)
    sw   = (str(software) if software else '').lower()

    if ext in ('.heic', '.dng'):
        return "Photo"
    if make or model:
        return "Photo"
    if 'screenshot' in name or 'screen shot' in name or 'screen_shot' in name:
        return "Screen"
    if ext == '.gif':
        return "Screen"
    if any(s in sw for s in _DESIGN_SOFTWARE):
        return "Render"
    return "Render"

# ================= Config & Slot Names =================
SLOT_NAMES   = {}
TARGET_SLOT  = None
TEMPLATE_CFG = {}

try:
    with open(CONFIG_PATH, 'r') as f:
        config = json.load(f)
    SLOT_NAMES   = config.get("slots", {})
    TARGET_SLOT  = config.get("target_slot", None)
    TEMPLATE_CFG = config.get("template", {}) or {}
    print("🎰 槽位配置已载入:")
    for k, v in SLOT_NAMES.items():
        print(f"   {k}  →  {v}")
    if TARGET_SLOT:
        print(f"🎯 目标槽位: {TARGET_SLOT}  ({SLOT_NAMES.get(TARGET_SLOT, TARGET_SLOT)})")
    else:
        print("🌐 目标槽位: 全部")
except Exception as e:
    print(f"⚠️ 无法读取 config.json: {e}")

# Readable labels for the four category folders
CATEGORY_DISPLAY = {
    "01_PrimaryResearch":   "Primary Research",
    "02_Workshops":         "Workshops",
    "03_SecondaryResearch": "Secondary Research",
    "04_Process":           "Process",
}

def get_category_from_display(display_name):
    """Returns readable category label — e.g. 'Primary Research'."""
    top = display_name.split('/')[0]
    return CATEGORY_DISPLAY.get(top, top.split('_', 1)[-1] if '_' in top else top)

def get_slot_from_display(display_name):
    """Returns 'Slot_A' / 'Slot_B' etc., or None if not present in path."""
    for part in display_name.split('/'):
        if part.startswith('Slot_'):
            return part
    return None

def resolve_page_title(display_name):
    """Big-four category label for the `PageTitle` frame."""
    return get_category_from_display(display_name)

def resolve_material_title(display_name):
    """Material / thematic name for the `PageTitle#3` frame ("" when none)."""
    parts = display_name.split('/')

    if len(parts) >= 3 and parts[1].startswith('Slot_'):
        raw = parts[2]
        return raw.split('_', 1)[-1] if '_' in raw else raw

    if len(parts) >= 2 and not parts[-1].startswith('Slot_'):
        raw = parts[-1]
        return raw.split('_', 1)[-1] if '_' in raw else raw

    last = parts[-1]
    if last.startswith('Solo_'):
        return last[5:].rsplit('.', 1)[0]

    return ""

# ================= Template Data =================
# Capacity map: template page (1-based) → how many image frames that page holds.
# DEFAULT matches the bundled template. Users point Fili at their OWN template and
# define this via the control panel (Template section → Scan Template auto-fills it
# by counting Img_## frames per page); it is persisted to config.json → template.
DEFAULT_CAPACITY_MAP = {5: 9, 11: 8, 6: 6, 9: 4, 4: 3, 7: 3, 10: 3, 8: 1}

def _load_capacity_map():
    """Capacity map from config (user's template) with the default as fallback."""
    try:
        raw = (TEMPLATE_CFG or {}).get("capacity_map", {}) or {}
        m = {int(k): int(v) for k, v in raw.items() if int(v) > 0}
        return m or DEFAULT_CAPACITY_MAP
    except Exception:
        return DEFAULT_CAPACITY_MAP

CAPACITY_MAP = _load_capacity_map()

# ── Template ROLE tags (purpose-based selection, deterministic) ──────────
# Optional {page: role} from config → template.roles. A role is a free-form
# purpose label such as: hero / feature / grid / process / workshops /
# primaryresearch / secondaryresearch / photo / sketch …
# Capacity stays PRIMARY (so frame count matches image count — no empty frames);
# the role only disambiguates among pages that TIE on capacity. This is the safe,
# rules-based revival of the old intent→template routing, with NO AI tags driving
# layout (which caused the Hero Shot Trap + fragmentation in pre-V5).
def _load_role_map():
    try:
        raw = (TEMPLATE_CFG or {}).get("roles", {}) or {}
        return {int(k): str(v).strip().lower() for k, v in raw.items() if str(v).strip()}
    except Exception:
        return {}

ROLE_MAP = _load_role_map()
_TIER_CURSOR = {}   # round-robin state so equal-capacity layouts all get used

def _desired_roles(count, category, family):
    """Priority-ordered role labels this cluster would like its page to have."""
    roles = []
    if count == 1:
        roles.append("hero")
    if category:
        roles.append("".join(ch for ch in category.lower() if ch.isalpha()))
    if family:
        roles.append(bucket_family(family).lower())
    roles.append("grid" if count >= 5 else "feature")
    return roles

def pick_template(count, category=None, family=None):
    """Pick a template page for a cluster of `count` images.

    Capacity proximity is PRIMARY (closest frame-count wins, so we don't leave
    empty frames). Among pages that TIE on capacity:
      1. if a role map is set, prefer the page whose role best fits the cluster
         (hero → category → medium → size), else
      2. round-robin through the tie group so every same-capacity layout is used.
    Fully deterministic — no AI tags involved.
    """
    best_dist = min(abs(CAPACITY_MAP[p] - count) for p in CAPACITY_MAP)
    tier = sorted(p for p in CAPACITY_MAP if abs(CAPACITY_MAP[p] - count) == best_dist)

    if len(tier) == 1:
        chosen = tier[0]
    else:
        pool = None
        if ROLE_MAP:
            for role in _desired_roles(count, category, family):
                matches = [p for p in tier if ROLE_MAP.get(p) == role]
                if matches:
                    pool = matches
                    break
        if pool is None:
            pool = tier
        # round-robin within the chosen pool so equal-capacity / same-role
        # layouts all get used instead of always picking the first.
        key = tuple(pool)
        idx = _TIER_CURSOR.get(key, 0) % len(pool)
        _TIER_CURSOR[key] = idx + 1
        chosen = pool[idx]

    return chosen, CAPACITY_MAP[chosen]

# ================= Family Bucket (medium normalization) =================
FAMILY_BUCKET = {
    'sketch': 'Sketch', 'pencil': 'Sketch', 'pen': 'Sketch', 'marker': 'Sketch',
    'handdrawn': 'Sketch', 'drawing': 'Sketch', 'ink': 'Sketch',
    'render': 'Render', 'digitalrender': 'Render', '3d': 'Render', '3drender': 'Render',
    'digital': 'Render', 'cgi': 'Render', 'blender': 'Render',
    'photo': 'Photo', 'photograph': 'Photo', 'photography': 'Photo',
    'iphone': 'Photo', 'camera': 'Photo',
    'screenshot': 'Screen', 'screen': 'Screen', 'capture': 'Screen',
    'ui': 'Screen', 'interface': 'Screen',
    'collage': 'Collage', 'mixedmedia': 'Collage', 'mixed': 'Collage', 'moodboard': 'Collage',
    'physical': 'Physical', 'model': 'Physical', 'prototype': 'Physical',
    'maquette': 'Physical', 'craft': 'Physical',
    'riso': 'Print', 'risograph': 'Print', 'screenprint': 'Print',
    'print': 'Print', 'letterpress': 'Print',
    'watercolour': 'Paint', 'watercolor': 'Paint', 'paint': 'Paint',
    'painting': 'Paint', 'gouache': 'Paint',
}

def bucket_family(family):
    """Map a raw family tag onto a stable bucket label (identity for the
    canonical labels metadata_family already returns)."""
    return FAMILY_BUCKET.get(family.lower(), family)

# ================= EXIF Orientation Correction =================
# InDesign 2024 does NOT honour the EXIF Orientation flag on place, so phone
# photos shot in portrait render sideways. Fix: bake the rotation into the
# pixels with Pillow and hand InDesign an upright copy. Originals are never
# modified — capture dates (read via mdls for clustering) stay intact.
_PIL_NATIVE = {'.jpg', '.jpeg', '.png', '.webp', '.tif', '.tiff', '.gif', '.bmp'}
_orient_warned = False
_EXIF_ORIENTATION_TAG = 0x0112

def _exif_orientation(full_path):
    try:
        with Image.open(full_path) as im:
            return im.getexif().get(_EXIF_ORIENTATION_TAG)
    except Exception:
        return None

def upright_path(full_path):
    """Path to hand InDesign. Upright JPEG copy under 04_Blueprint/_oriented
    if the source is EXIF-rotated (cached by mtime); else the original path."""
    global _orient_warned
    if not _PIL_OK:
        if not _orient_warned:
            print("ℹ️  Pillow 未安装 — 跳过 EXIF 方向校正 (pip3.11 install Pillow)")
            _orient_warned = True
        return full_path

    ext = os.path.splitext(full_path)[1].lower()
    if ext not in _PIL_NATIVE:
        return full_path

    orientation = _exif_orientation(full_path)
    if orientation in (None, 0, 1):
        return full_path

    os.makedirs(ORIENTED_DIR, exist_ok=True)
    flat    = os.path.relpath(full_path, MATERIALS_DIR).replace(os.sep, "__")
    stem, _ = os.path.splitext(flat)
    mtime   = int(os.path.getmtime(full_path))
    out     = os.path.join(ORIENTED_DIR, f"{stem}__{mtime}.jpg")

    if os.path.exists(out):
        return out
    for old in glob.glob(os.path.join(ORIENTED_DIR, f"{stem}__*.jpg")):
        try: os.unlink(old)
        except OSError: pass

    try:
        with Image.open(full_path) as im:
            fixed = ImageOps.exif_transpose(im)
            if fixed.mode not in ("RGB", "L"):
                fixed = fixed.convert("RGB")
            fixed.save(out, quality=95, subsampling=0)
        return out
    except Exception as e:
        print(f"  ⚠️ 方向校正失败，使用原图: {os.path.basename(full_path)} — {e}")
        return full_path

# ================= Layout Chunker =================
def chunk_images_smart(categorized_data, category=None):
    """Split each (date::family) pool into capacity-matched template pages.
    `category` (the page's purpose tag) is passed to role-aware template
    selection. Each chunk carries the full image dicts so captions can be built."""
    chunks = []
    for pool_key, image_objs in categorized_data.items():
        if not image_objs:
            continue

        image_objs.sort(key=lambda x: x['family'])
        remaining = image_objs[:]

        while remaining:
            count        = len(remaining)
            main_family  = remaining[0]['family']
            target_template, cap = pick_template(count, category, main_family)
            chunk_size    = min(cap, count)
            current_chunk = remaining[:chunk_size]

            chunks.append({
                "template": target_template,
                "images":   current_chunk,   # list of dicts: name, date, family
            })
            remaining = remaining[chunk_size:]

    return chunks

# ================= Scanner =================
VALID_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.webp', '.heic', '.dng', '.psd', '.gif')

def get_scan_units(materials_dir):
    """Returns list of (display_name, prompt_folder, [full_img_paths]) tuples.

    Depth rules:
    - Level 1: if it contains Slot_X dirs → descend into each slot
    - Level 2 (slot): sub-folders = own units; loose images POOLED into one unit
    - Level 2 (no slot): each plain sub-folder = own unit; loose images pooled
    - Level 1 (no sub-folders): whole folder = one unit
    """
    units = []
    top_folders = sorted([f for f in os.listdir(materials_dir)
                          if not f.startswith('.') and
                          os.path.isdir(os.path.join(materials_dir, f))])

    for folder_name in top_folders:
        folder_path = os.path.join(materials_dir, folder_name)
        level2_dirs = sorted([f for f in os.listdir(folder_path)
                              if not f.startswith('.') and
                              os.path.isdir(os.path.join(folder_path, f))])

        if not level2_dirs:
            imgs = sorted([os.path.join(folder_path, img)
                           for img in os.listdir(folder_path)
                           if img.lower().endswith(VALID_EXTENSIONS) and not img.startswith('.')])
            if imgs:
                units.append((folder_name, folder_name, imgs))
            continue

        slot_dirs = [d for d in level2_dirs if d.startswith('Slot_')]

        if slot_dirs:
            for slot in slot_dirs:
                slot_path   = os.path.join(folder_path, slot)
                level3_dirs = sorted([f for f in os.listdir(slot_path)
                                      if not f.startswith('.') and
                                      os.path.isdir(os.path.join(slot_path, f))])

                if level3_dirs:
                    for sub in level3_dirs:
                        sub_path = os.path.join(slot_path, sub)
                        imgs = sorted([os.path.join(sub_path, img)
                                       for img in os.listdir(sub_path)
                                       if img.lower().endswith(VALID_EXTENSIONS) and not img.startswith('.')])
                        if imgs:
                            units.append((f"{folder_name}/{slot}/{sub}", folder_name, imgs))

                    loose = sorted([os.path.join(slot_path, img)
                                    for img in os.listdir(slot_path)
                                    if img.lower().endswith(VALID_EXTENSIONS) and not img.startswith('.')])
                    if loose:
                        units.append((f"{folder_name}/{slot}", folder_name, loose))
                else:
                    imgs = sorted([os.path.join(slot_path, img)
                                   for img in os.listdir(slot_path)
                                   if img.lower().endswith(VALID_EXTENSIONS) and not img.startswith('.')])
                    if imgs:
                        units.append((f"{folder_name}/{slot}", folder_name, imgs))
        else:
            for sub in level2_dirs:
                sub_path = os.path.join(folder_path, sub)
                imgs = sorted([os.path.join(sub_path, img)
                               for img in os.listdir(sub_path)
                               if img.lower().endswith(VALID_EXTENSIONS) and not img.startswith('.')])
                if imgs:
                    units.append((f"{folder_name}/{sub}", folder_name, imgs))

            loose = sorted([os.path.join(folder_path, img)
                            for img in os.listdir(folder_path)
                            if img.lower().endswith(VALID_EXTENSIONS) and not img.startswith('.')])
            if loose:
                units.append((folder_name, folder_name, loose))

    return units

# ================= Blueprint Generator =================
def generate_blueprint():
    delta = DELTA_MODE
    last_run_ts = None
    if delta:
        last_run_ts = load_last_run()
        if last_run_ts is None:
            print("⚠️  No previous full run found — switching to full mode.")
            delta = False
        else:
            since = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(last_run_ts))
            print(f"🔄 [Delta Mode] Only images added since {since}.")
    else:
        print("🟢 [Full Mode] Processing all images.")

    if TARGET_SLOT:
        project_display = SLOT_NAMES.get(TARGET_SLOT, TARGET_SLOT)
    else:
        project_display = " · ".join(v for v in SLOT_NAMES.values() if v) or "Process Book"

    blueprint = {
        "project_name":      project_display,
        "mode":              "delta" if delta else "full",
        "template_path":     (TEMPLATE_CFG or {}).get("path", "") or "",
        "pages_to_generate": [],
    }
    if delta and last_run_ts:
        blueprint["delta_since"] = time.strftime("%Y-%m-%d %H:%M:%S",
                                                 time.localtime(last_run_ts))

    scan_units = get_scan_units(MATERIALS_DIR)

    if TARGET_SLOT:
        def _has_slot(dn):
            parts = dn.split('/')
            slots = [p for p in parts if p.startswith('Slot_')]
            return True if not slots else TARGET_SLOT in slots
        scan_units = [u for u in scan_units if _has_slot(u[0])]
        print(f"🔍 槽位过滤后: 共 {len(scan_units)} 个扫描单元")

    CATEGORY_ORDER = {
        "01_PrimaryResearch":   0,
        "02_Workshops":         1,
        "03_SecondaryResearch": 2,
        "04_Process":           3,
    }
    def _sort_key(unit):
        parts = unit[0].split('/')
        slot  = next((p for p in parts if p.startswith('Slot_')), 'Slot_Z')
        return (slot, CATEGORY_ORDER.get(parts[0], 99))
    scan_units.sort(key=_sort_key)

    page_counter  = 1
    new_img_count = 0

    for display_name, prompt_folder, img_paths in scan_units:
        if delta and last_run_ts:
            img_paths = [p for p in img_paths if os.path.getmtime(p) > last_run_ts]
        if not img_paths:
            if delta:
                print(f"  ⏭️  {display_name} — no new images, skipped")
            continue
        new_img_count += len(img_paths)

        unit_slot         = get_slot_from_display(display_name)
        unit_slot_project = SLOT_NAMES.get(unit_slot, project_display) if unit_slot else project_display
        category_label    = resolve_page_title(display_name)

        print(f"\n📂 正在扫描: {display_name}  ({len(img_paths)} 张图片)")
        categorized_data = {}

        for full_path in img_paths:
            img_name = os.path.basename(full_path)

            date_str = get_photo_date(full_path)
            family   = metadata_family(full_path)   # NO AI — derived from metadata

            print(f"  └─ 🧮 {img_name}  [{family}]  {date_str}")

            # Date + metadata-family pool_key — same medium & day stay together.
            pool_key = f"{date_str}::{bucket_family(family)}"

            # Render path: upright copy if EXIF-rotated, else original.
            render_abs = upright_path(full_path)
            elem_path  = "../" + os.path.relpath(render_abs, PROJECT_ROOT)

            categorized_data.setdefault(pool_key, []).append({
                "name":   elem_path,
                "date":   date_str,
                "family": family,
            })

        pages = chunk_images_smart(categorized_data, category_label)

        for p in pages:
            page_data = {
                "page_order":            page_counter,
                "page_type":             "content",
                "source_template_index": p["template"],
                "page_title":            category_label,
                "page_material":         resolve_material_title(display_name),
                "project_name":          unit_slot_project,
                "elements":              {}
            }
            citations = []
            for i, img in enumerate(p["images"]):
                img_slot = f"Img_{str(i+1).zfill(2)}"
                page_data["elements"][img_slot] = img["name"]
                # Caption: Folder (category) + date + Fig#  — deterministic, no AI
                citations.append(f"Fig.{i+1} {category_label} · {img['date']}")

            page_data["elements"]["Citation"] = "\n".join(citations)
            blueprint["pages_to_generate"].append(page_data)
            page_counter += 1

    content_pages = len(blueprint["pages_to_generate"])
    if delta and content_pages == 0:
        print("\n⚠️  Delta run: no new images since last full run. Nothing to append.")
        return None

    timestamp     = time.strftime("%Y%m%d_%H%M%S")
    json_filename = f"layout_data_v5_{timestamp}.json"
    out_path      = os.path.join(PROJECT_ROOT, f"04_Blueprint/{json_filename}")

    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(blueprint, f, indent=4, ensure_ascii=False)

    pointer_path = os.path.join(PROJECT_ROOT, "04_Blueprint/latest.txt")
    with open(pointer_path, 'w') as f:
        f.write(out_path)

    total_imgs = sum(len(u[2]) for u in scan_units)
    if delta:
        print(f"\n✨ Delta 蓝图生成完毕！{content_pages} 个新页面待追加。  新增图片: {new_img_count}")
    else:
        print(f"\n✨ 蓝图生成完毕！共 {len(blueprint['pages_to_generate'])} 页 / {total_imgs} 张图片。")
        save_last_run(out_path, content_pages, total_imgs)
        print("📌 Last-run 水印已保存 → 04_Blueprint/last_run.json")
    print(f"📁 蓝图: 04_Blueprint/{json_filename}")
    print("📌 指针已更新: latest.txt")
    return out_path

# ================= InDesign Bridge =================
def wake_up_indesign(blueprint_path):
    print("\n🚀 正在唤醒 InDesign，执行全自动渲染...")
    jsx_path    = os.path.join(SCRIPT_DIR, "Auto_Renderer.jsx")
    applescript = f'''
    tell application id "com.adobe.InDesign"
        activate
        do script POSIX file "{jsx_path}" language javascript
    end tell
    '''
    try:
        subprocess.run(['osascript', '-e', applescript], check=True)
        print("✅ 渲染指令已发送！")
    except Exception as e:
        print(f"⚠️ 唤醒 InDesign 失败: {e}")

if __name__ == "__main__":
    blueprint_path = generate_blueprint()
    if blueprint_path:
        wake_up_indesign(blueprint_path)
