import os
import json
import shutil
import subprocess
import sys
import tempfile
import time
import re
import base64
from contextlib import contextmanager

# ── Cloud vision backend: Anthropic Claude ──────────────────────────────
try:
    import anthropic
except ImportError:
    print("🚨 Missing dependency: pip3.11 install anthropic")
    sys.exit(1)

CLAUDE_MODEL = "claude-haiku-4-5-20251001"   # Haiku 4.5 — cheap, fast, capable enough for sorting

_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
if not _API_KEY:
    print("🚨 ANTHROPIC_API_KEY environment variable not set.")
    print("   Set it with:  export ANTHROPIC_API_KEY='sk-ant-...'")
    print("   Get a key at: https://console.anthropic.com")
    sys.exit(1)

_client = anthropic.Anthropic(api_key=_API_KEY)

# ================= 1. 核心控制台 & 路径配置 =================
print(f"🟢 已激活: [阶段一] Sorting Agent — Claude variant ({CLAUDE_MODEL})")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DROP_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "../../00_Raw_Drop"))
MATERIALS_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "../../03_Materials"))
CONFIG_PATH = os.path.abspath(os.path.join(SCRIPT_DIR, "../../config.json"))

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
print("💡 如需切换项目，请修改 config.json 中的 active_slot 字段。\n")

# 🌟 定义目标大分类的文件夹映射
# SecondaryResearch 和 Unsorted 不使用槽位（保持扁平结构）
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
    print(f"🚨 找不到 00_Raw_Drop 文件夹！已自动为您创建。")
    print(f"👉 请先把图片扔进 00_Raw_Drop，然后重新运行本脚本！")
    exit()

for folder_name in SLOTTED_FOLDERS.values():
    os.makedirs(os.path.join(MATERIALS_DIR, folder_name, CURRENT_SLOT), exist_ok=True)
for folder_name in FLAT_FOLDERS.values():
    os.makedirs(os.path.join(MATERIALS_DIR, folder_name), exist_ok=True)

# ================= 2. 宏观分拣提示词 (极简暴力约束) =================
SORTING_PROMPT = """
[Role]: You are a precise image sorting algorithm for a graphic design student's project archive.
[Task]: Categorize this image into EXACTLY ONE of the following four categories based solely on its visual appearance.

[Category Definitions]:

1. PrimaryResearch
   Visual signature: spider diagrams, mind maps, concept maps.
   Recognise by: circular or rectangular nodes connected by lines or arrows; branching tree structure; text labels at each node; non-linear layout of ideas on a page or whiteboard.
   This category is ONLY for mind maps and concept diagrams. Nothing else.

2. Workshops
   Visual signature: candid real-world photography.
   Recognise by: photos taken in physical spaces — people, hands, rooms, streets, objects on tables; natural or indoor lighting; the snapshot quality of a phone camera; physical activities, group work, or field visits being documented.
   If it looks like it was shot on an iPhone in the real world, it is Workshops.

3. SecondaryResearch
   Visual signature: downloaded or saved images from the internet.
   Recognise by: polished professional photography; product images on clean white backgrounds; existing brand or competitor UI screenshots; posters or artworks by other people; stock imagery; web pages saved as screenshots; any image that looks published or professionally produced rather than personally photographed.

4. Process
   Visual signature: the student's own design work in progress.
   Recognise by: design software interfaces on screen (Figma, InDesign, Illustrator, Blender, Rhino, Photoshop); hand-drawn sketches or wireframes on paper; physical models or prototypes being built; high-quality 3D renders of original designs; digital artworks mid-creation.

[Decision rules]:
- A screenshot of YOUR OWN design software = Process.
- A screenshot of SOMEONE ELSE'S product or website = SecondaryResearch.
- A photo taken in the real world = Workshops.
- A node-and-line diagram = PrimaryResearch.

[CRITICAL CONSTRAINTS]:
1. Output ONLY the exact category name. No explanation, no punctuation, no brackets.
2. Your output MUST be one of these four exact strings: PrimaryResearch, Workshops, SecondaryResearch, Process.
"""

# ── Canonical casing map — fixes .capitalize() mangling multi-word names ──
CATEGORY_MAP = {
    "primaryresearch":   "PrimaryResearch",
    "workshops":         "Workshops",
    "secondaryresearch": "SecondaryResearch",
    "process":           "Process",
}

# ================= Image Prep for Claude API =================
# Anthropic API has TWO constraints on images:
#   1. Format must be JPEG / PNG / WebP / GIF (no .heic / .dng / .psd)
#   2. Base64-encoded size ≤ 5 MB (≈ 3.75 MB raw before encoding)
#
# Solution: ALWAYS pass images through sips with -Z 1568 (resize longest
# side to 1568 px, Anthropic's recommended max for vision) AND -s format
# jpeg. Resized JPEGs at 1568 px are reliably under 1 MB even for dense
# screenshots, so the 5 MB cap is never an issue.
#
# Overhead: ~50 ms per image (negligible vs ~1.5 s per API call).
@contextmanager
def ollama_safe_image(img_path):
    """Yield a path to a resized, JPEG-encoded copy of the image.

    Resize: longest side capped at 1568 px (aspect ratio preserved).
    Format: JPEG quality default (~75) — plenty for classification.
    Cleanup: temp file deleted on context exit regardless of exceptions.

    On any sips failure → yield original path as fallback; Claude API
    will surface its own error and the calling code's except block will
    catch it. Function name retained for cross-script naming consistency.
    """
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
            tmp_path = tmp.name
        result = subprocess.run(
            ['sips', '-Z', '1568', '-s', 'format', 'jpeg',
             img_path, '--out', tmp_path],
            capture_output=True, timeout=30
        )
        if result.returncode == 0 and os.path.getsize(tmp_path) > 0:
            yield tmp_path
        else:
            yield img_path
    except Exception:
        yield img_path
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

_MEDIA_TYPE = {
    '.jpg':  'image/jpeg', '.jpeg': 'image/jpeg',
    '.png':  'image/png',  '.webp': 'image/webp',
    '.gif':  'image/gif',
}

# ================= 3. 分拣大脑 — Claude Haiku 4.5 =================
def get_macro_category(img_path):
    """Classify an image into one of four macro categories via Claude vision API.

    Falls back to "Unsorted" on any error (API failure, rate limit, unparseable
    response). Uses ollama_safe_image to handle .heic/.dng/.psd transparently.
    """
    try:
        with ollama_safe_image(img_path) as img_ref:
            with open(img_ref, 'rb') as f:
                img_b64 = base64.standard_b64encode(f.read()).decode('ascii')

            ext        = os.path.splitext(img_ref)[1].lower()
            media_type = _MEDIA_TYPE.get(ext, 'image/jpeg')

            response = _client.messages.create(
                model=CLAUDE_MODEL,
                max_tokens=20,
                temperature=0,
                messages=[{
                    'role': 'user',
                    'content': [
                        {'type': 'image',
                         'source': {'type': 'base64',
                                    'media_type': media_type,
                                    'data': img_b64}},
                        {'type': 'text', 'text': SORTING_PROMPT},
                    ],
                }],
            )

        res_text = response.content[0].text.strip()

        # 安检机：只抓取这四个核心词，映射至标准大小写
        match = re.search(r'(PrimaryResearch|Workshops|SecondaryResearch|Process)',
                          res_text, re.IGNORECASE)
        if match:
            return CATEGORY_MAP[match.group(1).lower()]

    except Exception as e:
        print(f"⚠️ Claude 视觉分拣出错: {e}")

    return "Unsorted"  # 任何异常直接打入冷宫

# ================= 4. 物理分发流水线 =================
def run_sorting_pipeline():
    valid_exts = ('.jpg', '.jpeg', '.png', '.webp', '.heic', '.dng', '.psd', '.gif',
                  '.JPG', '.JPEG', '.PNG', '.WEBP', '.HEIC', '.DNG', '.PSD', '.GIF')
    raw_images = [img for img in os.listdir(RAW_DROP_DIR) if img.endswith(valid_exts) and not img.startswith('.')]
    
    if not raw_images:
        print(f"📭 {RAW_DROP_DIR} 文件夹是空的，没有需要分拣的图片！")
        return

    print(f"\n🚀 开始全自动分拣流水线！共发现 {len(raw_images)} 张待处理图片...\n")
    
    success_count = 0
    for img_name in raw_images:
        source_path = os.path.join(RAW_DROP_DIR, img_name)
        
        # 1. 呼叫 AI 进行判定
        category_key = get_macro_category(source_path)
        
        target_folder = TARGET_FOLDERS.get(category_key, "05_Unsorted")

        # 2. 智能重命名 (带上原时间戳，防止重名覆盖)
        try:
            timestamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(os.path.getctime(source_path)))
        except:
            timestamp = "Unknown"

        # 生成新名字，例如：Process_20260515_143022_original.png
        clean_name = img_name.replace(" ", "_")
        new_name = f"{category_key}_{timestamp}_{clean_name}"

        # 槽位路由：PrimaryResearch / Workshops / Process → 进入激活槽位子文件夹
        # SecondaryResearch / Unsorted → 保持扁平，不分槽位
        if category_key in SLOTTED_FOLDERS:
            target_path = os.path.join(MATERIALS_DIR, target_folder, CURRENT_SLOT, new_name)
        else:
            target_path = os.path.join(MATERIALS_DIR, target_folder, new_name)
        
        # 3. 物理移动并重命名 (剪切操作，让 Drop 文件夹清空)
        shutil.move(source_path, target_path)
        
        status_icon = "⚠️" if target_folder == "05_Unsorted" else "✅"
        print(f"{status_icon} 已分拣: {img_name} \n    └─ 移至 -> {target_folder}/{new_name}")
        success_count += 1
        
    print(f"\n✨ 分拣任务圆满结束！成功处理 {success_count} 张图片。")
    print(f"👉 下一步: 请直接运行 python3 02_Script/Auto_Agent.py 开始神级排版！")

if __name__ == "__main__":
    run_sorting_pipeline()