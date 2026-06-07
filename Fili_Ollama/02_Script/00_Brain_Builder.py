import os
import random
import json
import subprocess
import tempfile
import re
import ollama
from contextlib import contextmanager

# ================= 1. 核心路径与配置 =================
print("🧠 [Brain Builder V3.0] 激活中...")

SCRIPT_DIR    = os.path.dirname(os.path.abspath(__file__))
MATERIALS_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "../03_Materials"))
OUTPUT_PATH   = os.path.abspath(os.path.join(SCRIPT_DIR, "../04_Blueprint/taxonomy.json"))
CONFIG_PATH   = os.path.abspath(os.path.join(SCRIPT_DIR, "../config.json"))

# ── Load project context from config.json (set via Control Panel → Brain Builder Context) ──
try:
    with open(CONFIG_PATH, 'r') as f:
        _cfg = json.load(f)
    USER_CONTEXT = _cfg.get("brain_context", "").strip()
except Exception as e:
    USER_CONTEXT = ""
    print(f"⚠️  Could not read config.json: {e}")

print("\n" + "="*50)
if USER_CONTEXT:
    print(f"✍️  Project context:  {USER_CONTEXT}")
else:
    print("ℹ️  No project context set — generating generic vocabulary.")
    print("   Tip: Add a description in the Control Panel → Brain Builder Context field.")
print("="*50 + "\n")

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
            yield img_path
    except Exception:
        yield img_path
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

# ================= 2. 深度采样逻辑 =================
all_images = []
for root, dirs, files in os.walk(MATERIALS_DIR):
    for file in files:
        if file.lower().endswith(('.png', '.jpg', '.jpeg', '.webp', '.heic', '.dng', '.psd', '.gif')):
            all_images.append(os.path.join(root, file))

sample_count = min(len(all_images), 30)
sample_images = random.sample(all_images, sample_count)

# ================= 3. 视觉扫描阶段 =================
descriptions = []
print(f"👁️  Qwen 正在深度扫描 {sample_count} 张样本图，提取设计特征...")

# 💡 请注意：这里的模型名请确保和你刚刚 pull 下来的名字一字不差！
# 如果你拉的是 7B，请改成 'qwen2.5-vl:7b'
# 💥 改回 Llama 视觉模型！
MODEL_NAME = 'llama3.2-vision'

for idx, img_path in enumerate(sample_images):
    try:
        folder_hint = os.path.basename(os.path.dirname(img_path))
        
        # 💥 引擎换代
        with ollama_safe_image(img_path) as img_ref:
            res = ollama.chat(
                model=MODEL_NAME,
                messages=[{
                    'role': 'user',
                    'content': f"This image is from the folder '{folder_hint}'. Briefly describe the visual design elements in 10 words.",
                    'images': [img_ref]
                }],
                options={'temperature': 0.2}
            )
        desc = res['message']['content'].strip()
        descriptions.append(f"[{folder_hint}] {desc}")
        print(f"  └─ 样本 {idx+1}/{sample_count}: {desc}")
    except Exception as e:
        print(f"  └─ ⚠️ 跳过图片: {e}")

# ================= 4. 逻辑萃取阶段 (扩充版词库) =================
print("\n⚙️  正在生成工业级【专属词汇表】...")

brain_prompt = f"""
[Identity]: You are a Senior Art Director specializing in Graphic Design.
[Project Context]: The user is a graphic design student. Their current project theme is: "{USER_CONTEXT}".
[Input Data]: Here are visual descriptions from 30 image samples across the project folders:
{chr(10).join(descriptions)}

[Task]: Based on the visual evidence from the folder descriptions, invent an EXTENSIVE and PROFESSIONAL design taxonomy.
1. 'Subject' tags: Generate exactly 10 specific DESIGN PROCESS ACTIVITIES or VISUAL MEDIA TYPES that describe HOW an image was made — not WHAT object it shows. Good examples: Sketching, Photography, PhysicalPrototype, DigitalRender, Collage, MoodBoard, MaterialSample, Annotation, Storyboard, Wireframe. DO NOT generate the names of physical objects, products, or materials.
2. 'Intent' tags: Generate exactly 10 specific methodology phases.

[Constraints]:
- Use academic, industry-standard graphic design terminology.
- Output ONLY a JSON object. No conversation.

{{
  "Subject": ["Tag1", "Tag2", "Tag3", "Tag4", "Tag5", "Tag6", "Tag7", "Tag8", "Tag9", "Tag10"],
  "Intent": ["Tag1", "Tag2", "Tag3", "Tag4", "Tag5", "Tag6", "Tag7", "Tag8", "Tag9", "Tag10"]
}}
"""

try:
    # 💥 引擎换代
    res = ollama.chat(model=MODEL_NAME, messages=[{'role': 'user', 'content': brain_prompt}])
    json_text = res['message']['content'].strip()
    
    match = re.search(r'\{.*\}', json_text, re.DOTALL)
    if match:
        taxonomy = json.loads(match.group())
        with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
            json.dump(taxonomy, f, indent=4, ensure_ascii=False)
            
        print(f"\n✨ Qwen 超级大脑构建成功！")
        print(json.dumps(taxonomy, indent=4))
    else:
        print("🚨 AI 没能生成有效的 JSON 格式。")
except Exception as e:
    print(f"🚨 大脑推理出错: {e}")