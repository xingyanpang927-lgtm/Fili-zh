import os
import json
import sys
import time
import glob
import subprocess
import tempfile
import re
import ollama
from contextlib import contextmanager

# Pillow — required for EXIF-orientation correction. Optional: without it the
# pipeline still runs, but rotated phone photos render sideways (InDesign 2024
# ignores the EXIF Orientation flag, so we must bake it into the pixels).
try:
    from PIL import Image, ImageOps
    _PIL_OK = True
except Exception:
    _PIL_OK = False

# ================= V5 IMPROVEMENTS =================
# 1. AI Result Caching        — skips re-tagging unchanged images; re-runs are near-instant
# 2. Date + family-bucket key — pages bond by date AND medium (sketches with sketches,
#                                renders with renders); family normalized via FAMILY_BUCKET
#                                to contain AI tag drift
# 3. Count-only templates     — capacity matching only; AI intent no longer controls template choice
# 4. Brain Builder optional   — pipeline runs with or without taxonomy.json
# 5. Delta mode               — `--delta` flag processes only newly-added images
# ====================================================

print("🟢 已激活: [V5.0 优化排版引擎] — 缓存 + 纯日期聚类 + 容量模板选择")

SCRIPT_DIR    = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT  = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
MATERIALS_DIR = os.path.join(PROJECT_ROOT, "03_Materials")
TAXONOMY_PATH = os.path.join(PROJECT_ROOT, "04_Blueprint/taxonomy.json")
CONFIG_PATH   = os.path.join(PROJECT_ROOT, "config.json")
CACHE_PATH     = os.path.join(PROJECT_ROOT, "04_Blueprint/ai_cache.json")
LAST_RUN_PATH  = os.path.join(PROJECT_ROOT, "04_Blueprint/last_run.json")
ORIENTED_DIR   = os.path.join(PROJECT_ROOT, "04_Blueprint/_oriented")  # upright copies of EXIF-rotated images
NOTES_DIR      = os.path.join(PROJECT_ROOT, "06_Notes")                # drag-dropped .md notes
MAX_NOTE_SENTENCES = 8   # cap sentences placed per page (keeps columns sane)

# Notes engine — extractive note→text composition (optional).
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
try:
    import notes_engine
    _NOTES_OK = True
except Exception:
    _NOTES_OK = False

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
    except:
        pass

    filename = os.path.basename(file_path)
    match = re.search(r'_(\d{8})_\d{6}_', filename)
    if match:
        ts = match.group(1)
        return f"{ts[:4]}.{ts[4:6]}.{ts[6:8]}"

    return time.strftime("%Y.%m.%d", time.localtime(os.path.getctime(file_path)))

# ================= Ollama Image Converter =================
_OLLAMA_NATIVE = {'.jpg', '.jpeg', '.png', '.webp'}

@contextmanager
def ollama_safe_image(img_path):
    """Yield an Ollama-compatible image path.

    llama3.2-vision natively decodes JPEG, PNG, WebP only.
    .heic / .dng / .psd / .gif → converted to a temp JPEG via sips (macOS built-in,
    zero extra dependencies). Temp file deleted on context exit regardless of exceptions.
    """
    ext = os.path.splitext(img_path)[1].lower()
    if ext in _OLLAMA_NATIVE:
        yield img_path
        return
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
            tmp_path = tmp.name
        result = subprocess.run(
            ['sips', '-s', 'format', 'jpeg', img_path, '--out', tmp_path],
            capture_output=True, timeout=30
        )
        if result.returncode == 0 and os.path.getsize(tmp_path) > 0:
            yield tmp_path
        else:
            yield img_path   # sips failed — yield original; Ollama will log its own error
    except Exception:
        yield img_path       # any unexpected error — fall back to original path
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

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

MODEL_NAME = 'llama3.2-vision'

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
    """Big-four category label for the `PageTitle` frame.

    Always one of: Primary Research / Workshops / Secondary Research / Process.
    The category is taken from the top folder (parts[0]) regardless of depth,
    so the main title never carries a material / thematic name.
    """
    return get_category_from_display(display_name)

def resolve_material_title(display_name):
    """Material / thematic name for the `PageTitle#3` frame.

    Rules (in priority order):
    - 3-level  category/Slot_X/ThematicFolder → thematic folder name
    - 2-level  category/Sub  (no slot)        → sub-folder name
    - Solo_    prefix                          → bare filename stem
    - Bare slot or single top-level folder     → "" (no material name)

    Numeric prefixes are stripped; spaces preserved.
    """
    parts = display_name.split('/')

    # 3-level: category / Slot_X / ThematicFolder — use thematic folder
    if len(parts) >= 3 and parts[1].startswith('Slot_'):
        raw = parts[2]
        return raw.split('_', 1)[-1] if '_' in raw else raw

    # 2-level WITHOUT a slot: category / sub-folder — use the sub-folder name
    if len(parts) >= 2 and not parts[-1].startswith('Slot_'):
        raw = parts[-1]
        return raw.split('_', 1)[-1] if '_' in raw else raw

    # Solo_ prefix (legacy) → filename stem
    last = parts[-1]
    if last.startswith('Solo_'):
        return last[5:].rsplit('.', 1)[0]

    # Bare slot (category/Slot_X) or single top-level folder → no material name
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

# ================= [V5 IMPROVEMENT 1] AI Cache =================
def load_cache():
    try:
        with open(CACHE_PATH, 'r') as f:
            return json.load(f)
    except:
        return {}

def save_cache(cache):
    with open(CACHE_PATH, 'w', encoding='utf-8') as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)

def make_cache_key(full_path):
    """Stable key: relative path + file mtime. Invalidates if file is modified or moved."""
    rel  = os.path.relpath(full_path, MATERIALS_DIR)
    mtime = os.path.getmtime(full_path)
    return f"{rel}::{mtime:.6f}"

# ================= AI Vision Engine (cache-aware) =================
PROMPT_FACTORY = {
    "01_PrimaryResearch":   "[Choices Word 1]: Close, Mid, Wide\n[Choices Word 2]: Human, Artifact, Space, Data\n[Choices Word 3]: Observation, Interview, Evidence",
    "02_Workshops":         "[Choices Word 1]: Close, Mid, Wide\n[Choices Word 2]: People, Board, Material, Mixed\n[Choices Word 3]: Ideation, Clustering, Voting, Outcome",
    "03_SecondaryResearch": "[Choices Word 1]: Close, Mid, Wide\n[Choices Word 2]: UI, Chart, Document, MoodBoard\n[Choices Word 3]: Benchmark, Insight, Reference",
    "04_Process":           "[Choices Word 1]: Low, Mid, High\n[Choices Word 2]: Sketch, Wireframe, Model, Render\n[Choices Word 3]: Exploration, Refinement, Result",
}
PROMPT_FACTORY["Default"] = PROMPT_FACTORY["04_Process"]

FORMAT_ENFORCER = """

[CRITICAL TASK]:
Pick EXACTLY ONE word from each of the 3 choice lists above. For Word 4, identify ONE single word for the PRIMARY MEDIUM or TECHNIQUE visible in the image (e.g. Photography, Pencil, Marker, DigitalRender, Collage, Riso, Watercolour, Screenshot, Physical).

RULES:
1. DO NOT copy the prompt structure. DO NOT say "Choices" or "Word 1".
2. Output EXACTLY 4 words separated by '|'.
3. NO explanations. NO markdown tables.

CORRECT EXAMPLE:
Mid | Artifact | Observation | Photography
"""

def get_ai_tag(img_path, folder_name, cache):
    """Returns (macro_tag, family). Reads from cache if available; calls AI and caches otherwise."""
    ck = make_cache_key(img_path)
    if ck in cache:
        hit = cache[ck]
        return hit['macro_tag'], hit['family']

    # Cache miss — call the vision model
    base_prompt = PROMPT_FACTORY.get(folder_name, PROMPT_FACTORY["Default"])

    # [V5 IMPROVEMENT 4] Brain Builder optional — use taxonomy if it exists, skip gracefully if not
    if os.path.exists(TAXONOMY_PATH):
        try:
            with open(TAXONOMY_PATH, 'r') as f:
                tax = json.load(f)
            subjects = ", ".join(tax.get("Subject", []))
            intents  = ", ".join(tax.get("Intent",  []))
            if subjects:
                base_prompt = base_prompt.replace("[Choices Word 2]: ", f"[Choices Word 2]: {subjects}, ")
            if intents:
                base_prompt = base_prompt.replace("[Choices Word 3]: ", f"[Choices Word 3]: {intents}, ")
        except:
            pass

    final_prompt = base_prompt + FORMAT_ENFORCER

    try:
        with ollama_safe_image(img_path) as img_ref:
            response = ollama.chat(
                model=MODEL_NAME,
                messages=[{'role': 'user', 'content': final_prompt, 'images': [img_ref]}],
                options={'temperature': 0.0, 'num_predict': 20}
            )
        res_text = response['message']['content'].strip()

        for line in res_text.split('\n'):
            if any(kw in line for kw in ("Choices", "Word", "Subject", "L1")):
                continue
            parts = line.split('|')
            if len(parts) >= 4:
                w1 = re.sub(r'[^A-Za-z]', '', parts[0]).capitalize()
                w2 = re.sub(r'[^A-Za-z]', '', parts[1]).capitalize()
                w3 = re.sub(r'[^A-Za-z]', '', parts[2]).capitalize()
                w4 = re.sub(r'[^A-Za-z]', '', parts[3]).capitalize()
                if w1 and w2 and w3 and w4:
                    macro_tag = f"{w1} | {w2} | {w3}"
                    family    = w4
                    cache[ck] = {'macro_tag': macro_tag, 'family': family}
                    save_cache(cache)
                    return macro_tag, family
    except Exception as e:
        print(f"⚠️ AI 识别异常: {e}")

    # Fallback — still cache so we don't retry on next run
    macro_tag, family = "Mid | Mixed | Exploration", "Unknown"
    cache[ck] = {'macro_tag': macro_tag, 'family': family}
    save_cache(cache)
    return macro_tag, family

# ================= [V5 IMPROVEMENT 3] Capacity + Role Template Selection =========
# Optional {page: role} from config → template.roles. A role is a free-form
# purpose label such as: hero / feature / grid / process / workshops …
# Capacity stays PRIMARY (frame count matches image count — no empty frames);
# the role only disambiguates among pages that TIE on capacity. Safe, rules-based
# revival of intent→template routing with NO AI tags driving layout.
def _load_role_map():
    try:
        raw = (TEMPLATE_CFG or {}).get("roles", {}) or {}
        return {int(k): str(v).strip().lower() for k, v in raw.items() if str(v).strip()}
    except Exception:
        return {}

ROLE_MAP = _load_role_map()
_TIER_CURSOR = {}   # round-robin state so equal-capacity / same-role layouts all get used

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
    """Pick a template page. Capacity proximity is PRIMARY (closest frame-count
    wins → no empty frames). Among pages that tie on capacity: prefer the page
    whose role fits the cluster (hero → category → medium → size); round-robin
    within the matching pool so all such layouts get used. Deterministic, no AI."""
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
        key = tuple(pool)
        idx = _TIER_CURSOR.get(key, 0) % len(pool)
        _TIER_CURSOR[key] = idx + 1
        chosen = pool[idx]

    return chosen, CAPACITY_MAP[chosen]

# ================= Family Bucket (medium normalization) =================
# Normalizes AI-tagged "family" (medium/technique) into a small stable set
# of buckets. Used in pool_key to keep same-medium images on the same page
# without exposing the critical path to AI tag drift (e.g. "Render" vs
# "DigitalRender" vs "3DRender" all map to the same bucket).
FAMILY_BUCKET = {
    # Hand-drawn / sketched
    'sketch':       'Sketch',
    'pencil':       'Sketch',
    'pen':          'Sketch',
    'marker':       'Sketch',
    'handdrawn':    'Sketch',
    'drawing':      'Sketch',
    'ink':          'Sketch',

    # 3D / digital renders
    'render':         'Render',
    'digitalrender':  'Render',
    '3d':             'Render',
    '3drender':       'Render',
    'digital':        'Render',
    'cgi':            'Render',
    'blender':        'Render',

    # Photography (camera / phone)
    'photo':        'Photo',
    'photograph':   'Photo',
    'photography':  'Photo',
    'iphone':       'Photo',
    'camera':       'Photo',

    # Software UI / screen captures
    'screenshot':   'Screen',
    'screen':       'Screen',
    'capture':      'Screen',
    'ui':           'Screen',
    'interface':    'Screen',

    # Mixed-media composites
    'collage':      'Collage',
    'mixedmedia':   'Collage',
    'mixed':        'Collage',
    'moodboard':    'Collage',

    # Physical artefacts / models / prototypes
    'physical':     'Physical',
    'model':        'Physical',
    'prototype':    'Physical',
    'maquette':     'Physical',
    'craft':        'Physical',

    # Print / analogue techniques
    'riso':         'Print',
    'risograph':    'Print',
    'screenprint':  'Print',
    'print':        'Print',
    'letterpress':  'Print',

    # Painting / wet media
    'watercolour':  'Paint',
    'watercolor':   'Paint',
    'paint':        'Paint',
    'painting':     'Paint',
    'gouache':      'Paint',
}

def bucket_family(family):
    """Map a raw AI family tag onto a stable bucket label.
    Unknown families fall through unchanged (graceful degradation)."""
    return FAMILY_BUCKET.get(family.lower(), family)

# ================= EXIF Orientation Correction =================
# InDesign 2024 does NOT honour the EXIF Orientation flag on place, so phone
# photos shot in portrait (stored landscape + a "rotate" flag) render sideways.
# Fix: bake the rotation into the pixels with Pillow and hand InDesign an
# already-upright copy. Originals are never modified — capture dates (read via
# mdls for clustering) and the AI cache (keyed on path::mtime) stay intact.
_PIL_NATIVE   = {'.jpg', '.jpeg', '.png', '.webp', '.tif', '.tiff', '.gif', '.bmp'}
_orient_warned = False
_EXIF_ORIENTATION_TAG = 0x0112

def _exif_orientation(full_path):
    """Return the EXIF Orientation value, or None if absent/unreadable."""
    try:
        with Image.open(full_path) as im:
            return im.getexif().get(_EXIF_ORIENTATION_TAG)
    except Exception:
        return None

def upright_path(full_path):
    """Path to hand InDesign for this image.

    If the image carries a non-trivial EXIF Orientation flag, return an upright
    JPEG copy under 04_Blueprint/_oriented (created on demand, cached by mtime).
    Otherwise return the original path unchanged.
    """
    global _orient_warned
    if not _PIL_OK:
        if not _orient_warned:
            print("ℹ️  Pillow 未安装 — 跳过 EXIF 方向校正 (DYLD_LIBRARY_PATH=... pip3.11 install Pillow)")
            _orient_warned = True
        return full_path

    ext = os.path.splitext(full_path)[1].lower()
    if ext not in _PIL_NATIVE:
        return full_path   # heic/dng/psd — Pillow can't decode without plugins

    orientation = _exif_orientation(full_path)
    if orientation in (None, 0, 1):
        return full_path   # already upright — no copy needed

    os.makedirs(ORIENTED_DIR, exist_ok=True)
    flat    = os.path.relpath(full_path, MATERIALS_DIR).replace(os.sep, "__")
    stem, _ = os.path.splitext(flat)
    mtime   = int(os.path.getmtime(full_path))
    out     = os.path.join(ORIENTED_DIR, f"{stem}__{mtime}.jpg")

    if os.path.exists(out):
        return out
    # Purge stale copies of this image (the source was modified since)
    for old in glob.glob(os.path.join(ORIENTED_DIR, f"{stem}__*.jpg")):
        try: os.unlink(old)
        except OSError: pass

    try:
        with Image.open(full_path) as im:
            fixed = ImageOps.exif_transpose(im)          # rotate pixels upright, drop the flag
            if fixed.mode not in ("RGB", "L"):
                fixed = fixed.convert("RGB")
            fixed.save(out, quality=95, subsampling=0)   # high quality for print
        return out
    except Exception as e:
        print(f"  ⚠️ 方向校正失败，使用原图: {os.path.basename(full_path)} — {e}")
        return full_path

# ================= Layout Chunker =================
def chunk_images_smart(categorized_data, category=None):
    chunks = []
    for pool_key, image_objs in categorized_data.items():
        if not image_objs:
            continue

        image_objs.sort(key=lambda x: x['family'])
        remaining = image_objs[:]

        while remaining:
            count       = len(remaining)
            main_family = remaining[0]['family']
            target_template, cap = pick_template(count, category, main_family)
            chunk_size    = min(cap, count)
            current_chunk = remaining[:chunk_size]

            main_macro  = current_chunk[0]['macro_tag']

            chunks.append({
                "template": target_template,
                "images":   current_chunk,
                "cat_label": f"{main_macro} [{main_family}]"
            })
            remaining = remaining[chunk_size:]

    return chunks

# ================= Scanner =================
VALID_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.webp', '.heic', '.dng', '.psd', '.gif')

def get_scan_units(materials_dir):
    """Returns list of (display_name, prompt_folder, [full_img_paths]) tuples.

    Depth rules:
    - Level 1: if it contains Slot_X dirs → descend into each slot
    - Level 2 (slot): if it has sub-folders → each sub-folder is its own unit;
                      loose images are POOLED into one collective unit (not Solo Hero Shots)
    - Level 2 (no slot): each plain sub-folder = its own unit; loose images pooled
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

                    # Loose files inside slot → pool; clustering lock decides grouping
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
    # ── Delta mode setup ─────────────────────────────────────────────────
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

    # Derive the human-readable book title from config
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

    if os.path.exists(TAXONOMY_PATH):
        print("💡 taxonomy.json 已检测到，将注入至提示词。")
    else:
        print("ℹ️  未找到 taxonomy.json — 跳过，使用基础提示词继续。(Brain Builder 为可选步骤)")

    # [V5 IMPROVEMENT 1] Load AI cache
    cache = load_cache()
    cache_hits = 0

    scan_units = get_scan_units(MATERIALS_DIR)

    # Target slot filter
    if TARGET_SLOT:
        def _has_slot(dn):
            parts = dn.split('/')
            slots = [p for p in parts if p.startswith('Slot_')]
            return True if not slots else TARGET_SLOT in slots
        scan_units = [u for u in scan_units if _has_slot(u[0])]
        print(f"🔍 槽位过滤后: 共 {len(scan_units)} 个扫描单元")

    # Project-first ordering: Slot_A(all categories) → Slot_B → …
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

    # ── Chronological notes injection (optional) ─────────────────────────
    _date_pool = {}
    if _NOTES_OK and os.path.isdir(NOTES_DIR):
        _notes = notes_engine.build_note_index(NOTES_DIR)
        _date_pool = notes_engine.notes_by_date(_notes)
        if _date_pool:
            _ns = sum(len(v) for v in _date_pool.values())
            print(f"📝 Notes: {_ns} sentence(s) across {len(_date_pool)} date(s) "
                  f"from 06_Notes/ — chronological injection ON")

    page_counter  = 1
    new_img_count = 0        # delta: images actually processed this run

    for display_name, prompt_folder, img_paths in scan_units:
        # ── Delta filter — only images newer than the last full run ─────
        if delta and last_run_ts:
            img_paths = [p for p in img_paths if os.path.getmtime(p) > last_run_ts]
        if not img_paths:
            if delta:
                print(f"  ⏭️  {display_name} — no new images, skipped")
            continue
        new_img_count += len(img_paths)

        # ── Derive slot project name for ProjectName frame ───────────
        unit_slot         = get_slot_from_display(display_name)
        unit_slot_project = SLOT_NAMES.get(unit_slot, project_display) if unit_slot else project_display

        print(f"\n📂 正在扫描: {display_name}  ({len(img_paths)} 张图片)")
        categorized_data = {}

        for full_path in img_paths:
            img_name = os.path.basename(full_path)
            rel_path = os.path.relpath(full_path, MATERIALS_DIR)

            date_str   = get_photo_date(full_path)
            ck         = make_cache_key(full_path)
            from_cache = ck in cache

            macro_tag, family = get_ai_tag(full_path, prompt_folder, cache)

            if from_cache:
                cache_hits += 1
                print(f"  └─ ⚡ {img_name}  [缓存命中]  {macro_tag} [{family}]")
            else:
                print(f"  └─ 🎯 {img_name}  {macro_tag} [{family}]")

            # [V5.4] Date + family-bucket pool_key — same medium stays on same page.
            # Bucket map keeps AI tag drift contained (Render/DigitalRender/3DRender → "Render").
            pool_key = f"{date_str}::{bucket_family(family)}"

            if pool_key not in categorized_data:
                categorized_data[pool_key] = []

            # Render path: an upright copy if the image is EXIF-rotated, else the
            # original. Stored '../'-relative to PROJECT_ROOT (JSX strips the '../').
            render_abs = upright_path(full_path)
            elem_path  = "../" + os.path.relpath(render_abs, PROJECT_ROOT)

            categorized_data[pool_key].append({
                "name":      elem_path,
                "date":      date_str,    # cluster date — for chronological note injection
                "macro_tag": macro_tag,
                "family":    family,
            })

        pages = chunk_images_smart(categorized_data, resolve_page_title(display_name))

        for p in pages:
            page_data = {
                "page_order":            page_counter,
                "page_type":             "content",
                "source_template_index": p["template"],
                "page_title":            resolve_page_title(display_name),
                "page_material":         resolve_material_title(display_name),
                "project_name":          unit_slot_project,
                "elements":              {}
            }
            citations = []
            for i, img in enumerate(p["images"]):
                img_slot = f"Img_{str(i+1).zfill(2)}"
                page_data["elements"][img_slot] = img["name"]
                citations.append(f"Fig.{i+1} {p['cat_label']} — {display_name}")

            page_data["elements"]["Citation"] = "\n".join(citations)

            # Chronological notes → Text_01/02/03: pull this date's next sentences,
            # consumed in reading order so a day's writing flows across that day's
            # pages. Date-driven (EXIF) — no links/filenames, survives renaming.
            if _date_pool:
                page_date = p["images"][0].get("date", "") if p["images"] else ""
                pool = _date_pool.get(page_date)
                if pool:
                    take = pool[:MAX_NOTE_SENTENCES]
                    del pool[:len(take)]
                    for ci, col in enumerate(notes_engine.distribute_sentences(take, 3), start=1):
                        page_data["elements"][f"Text_{ci:02d}"] = col

            blueprint["pages_to_generate"].append(page_data)
            page_counter += 1

    # ── Delta early-out — nothing new to render ──────────────────────
    content_pages = len(blueprint["pages_to_generate"])
    if delta and content_pages == 0:
        print("\n⚠️  Delta run: no new images since last full run. Nothing to append.")
        return None

    # ── Write blueprint + pointer ─────────────────────────────────────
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
        print(f"\n✨ Delta 蓝图生成完毕！{content_pages} 个新页面待追加。")
        print(f"   新增图片: {new_img_count}  |  缓存命中: {cache_hits}")
    else:
        print(f"\n✨ 蓝图生成完毕！共 {len(blueprint['pages_to_generate'])} 页。")
        print(f"⚡ 缓存命中: {cache_hits}/{total_imgs} 张图片 (跳过 AI 推理)")
        save_last_run(out_path, content_pages, total_imgs)
        print("📌 Last-run 水印已保存 → 04_Blueprint/last_run.json")
    print(f"📁 蓝图: 04_Blueprint/{json_filename}")
    print(f"📌 指针已更新: latest.txt")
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
