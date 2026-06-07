# Fili — InDesign Auto-Layout Engine

**Drop hundreds of process photos in. Get a print-ready Process Book out — automatically.**

Fili sorts your images by category, clusters them by date and medium, and renders a fully-laid-out multi-page InDesign document. No manual frame-filling. No copy-pasting.

---

## Three Variants

| | **Fili_Basic** | **Fili_Ollama** | **Fili_Claude** |
|--|---------------|----------------|----------------|
| **Sorting** | Metadata heuristics (file type, EXIF camera data, screenshot detection) | llama3.2-vision via Ollama — AI reads each image | Claude API (Haiku 4.5) — most accurate classification |
| **Tagging** | — | llama3.2-vision (local) | llama3.2-vision (local) |
| **Notes injection** | — | ✅ Markdown → pages by date | — |
| **Extra setup** | None beyond Python + Pillow | Ollama + ~8 GB model download | Anthropic API key + internet |
| **Recommended for** | Quick start, no AI, offline | Best overall balance | Highest sorting accuracy, no model download |

> **Start with Fili_Basic** if you're new. Upgrade to Fili_Ollama when you want smarter sorting and notes-to-pages. Use Fili_Claude when sorting accuracy matters most and you have an API key.

---

## Requirements (all variants)

- **macOS** — Fili uses AppleScript, `sips`, and `mdls`. macOS only.
- **Adobe InDesign 2024+** — must be open before running Generate Book.
- **Python 3.11 via Homebrew** — the system Python has a broken Tk on macOS 26.

```bash
brew install python@3.11 python-tk@3.11
DYLD_LIBRARY_PATH=/opt/homebrew/opt/expat/lib:$DYLD_LIBRARY_PATH \
  python3.11 -m pip install Pillow tkinterdnd2
```

> ⚠️ If `pip3.11` fails with `Symbol not found: _XML_SetAllocTrackerActivationThreshold`, prefix every pip command with `DYLD_LIBRARY_PATH=/opt/homebrew/opt/expat/lib:$DYLD_LIBRARY_PATH`

### Fili_Ollama — additional setup

```bash
# Install Ollama from https://ollama.com, then:
ollama pull llama3.2-vision    # ~8 GB download
python3.11 -m pip install ollama
```

Recommended: **16 GB RAM or more.** The model is 7.8 GB; 8 GB machines will be very slow.

### Fili_Claude — additional setup

```bash
python3.11 -m pip install anthropic
```

Add your Anthropic API key to `~/.zshrc`:
```bash
export ANTHROPIC_API_KEY='sk-ant-...'
```

---

## Quick Start

**1. Open Adobe InDesign** and load your template file.

**2. Double-click `▶ Launch Fili.app`** inside the variant folder to open the control panel.
*(Alternatively: `python3.11 02_Script/V5/control_panel.py` from Terminal.)*

**3. Set up your project** in the control panel:
- Enter your project name in **Slot A** (or B / C for multiple projects)
- Under **TEMPLATE**: Browse to your `.indd` → click **🔎 Scan Template** to auto-fill the capacity map
- Set **Render Target** to the slot you want to build

**4. Add photos** using **📥 Drop Inbox** (drag from Finder) or drop directly into `00_Raw_Drop/`.

**5. Run the two-stage pipeline:**
- **1 · prepare:** Sort — routes each photo into Primary Research / Workshops / Secondary Research / Process
- **2 · build:** Generate Book — tags, clusters by date + medium, renders in InDesign

---

## The Pipeline

### Stage 1 · Prepare
| Button | What it does |
|--------|-------------|
| **📥 Drop Inbox** | Drag photos from Finder into `00_Raw_Drop/` with thumbnail preview |
| **🔀 Sort** | Routes photos to the four research categories automatically |
| **🗂️ Manual Route** | Override for misclassified photos — assign category, slot, and optional subfolder |

### Stage 2 · Build
| Button | What it does |
|--------|-------------|
| **🧠 Brain** *(Ollama only)* | Samples up to 30 images to build a project-specific tagging vocabulary |
| **✨ Generate Book** | Tags images, clusters by date + medium, builds the blueprint, renders in InDesign |
| **🔄 Add Pages** | Appends only new pages for images added since the last full run |

---

## Template Setup (Bring Your Own Template)

Fili is not locked to any specific template. Set up your own in the **TEMPLATE** section:

1. **Browse** — pick your `.indd` file (or leave blank to render into the currently-open document)
2. **🔎 Scan Template** — Fili counts the `Img_##` frames on each page and fills the capacity map
3. **Edit roles** — annotate each page with a purpose tag: `8 = 1 : hero`, `5 = 9 : grid`, `4 = 3 : process`

**Required frame names in your template:**

| Frame | Purpose |
|-------|---------|
| `Img_01` … `Img_NN` | Image slots — frame count per page = that page's capacity |
| `PageTitle` | Category title (Primary Research / Workshops / Secondary Research / Process) |
| `PageTitle#3` | Thematic subfolder name |
| `PageTitle#4` | Reserved for your own manual text — Fili never writes here |
| `ProjectName` | Your slot project name |
| `Citation` | Auto-generated caption at 5pt italic |
| `Text_01` / `Text_02` / `Text_03` | Body text columns — filled by notes injection *(Fili_Ollama only)* |

---

## Markdown Notes → Pages *(Fili_Ollama only)*

Write your reflections in any markdown app. Fili pulls the right sentences onto the matching pages — no copy-pasting.

1. Add a date to each note — frontmatter `date: 2026-05-24` or filename `2026-05-24 session.md`
2. Drag `.md` files onto the **NOTES · MARKDOWN** dropzone in the control panel
3. Run **Generate Book** — notes dated to a shoot day flow onto that day's pages across `Text_01/02/03`

**The rule:** Fili matches notes to pages by EXIF capture date. Pages on dates without a note stay empty — Fili never invents text you didn't write.

---

## Three Project Slots

Run up to three projects at once:
- **Slot A / B / C** — rename to match your project names
- **Sort into** — which slot the Sorting Agent sends new images to
- **Render Target** — which slot to build a book for (`All slots` = one combined book)

---

## Folder Structure

```
Fili_Basic  /  Fili_Ollama  /  Fili_Claude
│
├── 00_Raw_Drop/           ← drop unsorted photos here
├── 01_Template/           ← put your .indd here (see the placeholder text file)
├── 02_Script/V5/          ← pipeline scripts (do not edit manually)
├── 03_Materials/          ← sorted photos (written by the pipeline)
│   ├── 01_PrimaryResearch/Slot_A…C/
│   ├── 02_Workshops/Slot_A…C/
│   ├── 03_SecondaryResearch/Slot_A…C/  ← supports thematic subfolders
│   ├── 04_Process/Slot_A…C/
│   └── 05_Unsorted/
├── 04_Blueprint/          ← AI cache + blueprint JSON (auto-generated)
├── 06_Notes/              ← drag .md notes here (Fili_Ollama only)
├── config.json            ← settings — edit via control panel only
└── ▶ Launch Fili.app      ← double-click to launch, no Terminal needed
```

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| Control panel won't open | Use `python3.11`, not `python3` |
| Tk crash on launch | `brew install python-tk@3.11` |
| `pip3.11` fails with libexpat error | Prefix with `DYLD_LIBRARY_PATH=/opt/homebrew/opt/expat/lib:$DYLD_LIBRARY_PATH` |
| `ollama` module not found | `python3.11 -m pip install ollama` |
| InDesign error -1712 | Open InDesign before running Generate Book |
| InDesign error 30486 | Dismiss all open InDesign dialogs first |
| Images appear sideways | Re-run Generate — Fili auto-corrects EXIF orientation |
| All photos land on one page | EXIF dates missing — reimport photos via Image Capture |
| Notes not appearing on pages | Check note dates match photo EXIF dates; use `date:` frontmatter |
| First run is slow | Normal — each image is tagged once and cached; re-runs are near-instant |
| Cache stale after moving files | Delete `04_Blueprint/ai_cache.json` to force a full re-tag |
| Template shows black boxes | Template image frames have a black fill — the renderer clears them; re-render |

---

## For Developers / AI Assistants

See `CLAUDE.md` inside each variant folder for the full technical specification, architecture, coding patterns, and critical constraints. Never edit `config.json` by hand — always use the control panel.
