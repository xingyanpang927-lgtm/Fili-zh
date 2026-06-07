# InDesign Auto-Layout Engine — CLAUDE.md (Claude Variant)
**Version:** 5.5-Claude | **Last updated:** 2026-06-02

> 🌩️  **This is the Claude API variant** — Sorting Agent uses Claude Haiku 4.5 via the
> Anthropic API for much higher classification accuracy. Auto Agent and Brain Builder
> still use local Ollama (free, cached after first run). See Section 2 for setup.

> This file is the single source of truth for any AI assistant working on this project.
> Read it entirely before writing or modifying any code.

---

## 1. What This Does

An end-to-end AI Visual Analysis & Automated Typesetting Pipeline.
Drop hundreds of messy process photos in; a dense, 50+ page, print-ready **Process Book** in Adobe InDesign comes out automatically.

**The black box promise:**
```
python3.11 02_Script/V5/control_panel.py   ← launch here (single GUI window)
         ↓
02_Script/V5/01_Sorting_Agent.py           ← routes images into correct categories
02_Script/V5/Auto_Agent_V5.py              ← AI tags, date-clusters, builds blueprint, triggers InDesign
         ↓
Adobe InDesign auto-builds the Process Book
```

**Absolute project root:** wherever this folder lives. All paths are relative to it.

---

## 2. Setup — Do This First

### Requirements
| Requirement | Install |
|-------------|---------|
| Python 3.11 (Homebrew) | `brew install python@3.11` |
| Tkinter for Python 3.11 | `brew install python-tk@3.11` |
| Ollama (for tagging + Brain Builder) | https://ollama.com — then `ollama pull llama3.2-vision` |
| `ollama` Python package | `pip3.11 install ollama` |
| `anthropic` Python package | `pip3.11 install anthropic` |
| **`Pillow` (image thumbnails)** | `pip3.11 install Pillow` |
| **`tkinterdnd2` (drag-and-drop from Finder)** | `pip3.11 install tkinterdnd2` |
| Anthropic API key | Get one at https://console.anthropic.com |
| Adobe InDesign | Must be open before running the pipeline |

> ⚠️ **macOS 26 + brew Python pip workaround** — `python3.11 -m pip install …` fails with `Symbol not found: _XML_SetAllocTrackerActivationThreshold` because brew Python was compiled against a newer libexpat than macOS 26 ships. Workaround:
> ```bash
> DYLD_LIBRARY_PATH=/opt/homebrew/opt/expat/lib:$DYLD_LIBRARY_PATH python3.11 -m pip install <pkg>
> ```
> The same `DYLD_LIBRARY_PATH` must be set when launching `control_panel.py` if any installed package imports a C extension. Long-term fix: `brew reinstall python@3.11`.

### API key setup
The Sorting Agent reads `ANTHROPIC_API_KEY` from the environment. Add this line to `~/.zshrc` (or `~/.bashrc`):

```bash
export ANTHROPIC_API_KEY='sk-ant-...'
```

Then restart your terminal (or run `source ~/.zshrc`). Without this key, the Sorting Agent exits immediately with a clear error.

> ⚠️ **Always use `python3.11`** — the system `python3` has a broken Tk 8.5 on macOS 26 and crashes immediately. This is an Apple bug, not fixable without brew.

### Estimated API cost
| Item | Per image | 100 images |
|------|-----------|-----------|
| Sorting Agent (Claude Haiku 4.5) | ~$0.002 | **~$0.20** |

Auto Agent tagging stays free (local Ollama). One-time sorting cost per batch.

### Launch
```bash
python3.11 02_Script/V5/control_panel.py
```

---

## 3. Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend orchestration | Python 3.11 (Homebrew) |
| Control panel | `tkinter` / `ttk` — stdlib, no install needed beyond python-tk |
| InDesign automation | JavaScript / JSX (Adobe ExtendScript) |
| Python ↔ InDesign bridge | AppleScript via `subprocess` / `osascript` |
| **Sorting vision (cloud)** | **Anthropic Claude Haiku 4.5 — `claude-haiku-4-5-20251001`** |
| **Tagging vision (local)** | **Ollama + llama3.2-vision (11B)** |
| EXIF date reading | macOS Spotlight (`mdls -name kMDItemContentCreationDate`) |
| AI result cache | `04_Blueprint/ai_cache.json` — keyed by `rel_path::mtime` |
| Data interchange | JSON (`taxonomy.json`, `layout_data_v5_{timestamp}.json`, `latest.txt`) |

---

## 4. Folder Structure

```
Fili-Indesign_Layout_Agent/
├── 00_Raw_Drop/                    # Drop unsorted images here before sorting
├── 01_Template/                    # InDesign templates (Template1.indd – Template10.indd)
├── 02_Script/
│   ├── 00_Brain_Builder.py         # Optional: samples 30 imgs → generates taxonomy.json
│   └── V5/                         ← ACTIVE PIPELINE
│       ├── control_panel.py        # GUI: all settings + pipeline buttons
│       ├── 01_Sorting_Agent.py     # Slot-aware image router
│       ├── Auto_Agent_V5.py        # Core engine: cache + date clustering + templates
│       └── Auto_Renderer.jsx       # InDesign renderer
├── 03_Materials/                   # Sorted images live here (pipeline writes here)
│   ├── 01_PrimaryResearch/
│   │   ├── Slot_A/
│   │   ├── Slot_B/
│   │   └── Slot_C/
│   ├── 02_Workshops/
│   │   ├── Slot_A/ … Slot_C/
│   ├── 03_SecondaryResearch/
│   │   ├── Slot_A/                 # Can contain thematic subfolders (3-level deep)
│   │   │   ├── 01_ThemeOne/
│   │   │   └── 02_ThemeTwo/
│   │   ├── Slot_B/ … Slot_C/
│   ├── 04_Process/
│   │   ├── Slot_A/ … Slot_C/
│   └── 05_Unsorted/                # Flat fallback — AI puts images it can't classify here
└── 04_Blueprint/
    ├── taxonomy.json               # Optional Brain Builder output (generate if needed)
    ├── ai_cache.json               # AI tag cache — auto-created on first run
    ├── layout_data_v5_{timestamp}.json  # Blueprint output (auto-created)
    └── latest.txt                  # Pointer to most recent blueprint (auto-created)
```

---

## 5. Slot System (`config.json`)

Three project slots. Edit via the control panel — never edit `config.json` by hand.

```json
{
    "slots": {
        "Slot_A": "Project A",
        "Slot_B": "Project B",
        "Slot_C": "Project C"
    },
    "active_slot": "Slot_A",
    "target_slot": "Slot_A",
    "brain_context": "Describe your project here for Brain Builder"
}
```

> `brain_context` is written by the control panel's **Brain Builder Context** text field. Brain Builder reads it on every run — no need to edit the Python file.

| Key | Effect |
|-----|--------|
| `slots` | Maps slot → project name shown as InDesign page title |
| `active_slot` | Where Sorting Agent deposits new images |
| `target_slot` | Which slot Auto Agent renders. `null` = all slots in one book |

**Multi-project workflow:**
1. Rename `Slot_A` → your project name in the control panel
2. Sort images → run Sorting Agent
3. Run Auto Agent → InDesign builds the book

---

## 5.5 Template Configuration (Bring Your Own Template)

Fili is no longer hard-wired to one specific template. Users designate their own
InDesign template and tell Fili how to use it from the control panel's **TEMPLATE**
section (persisted to `config.json -> template`).

```json
"template": {
    "path": "",                 // absolute path to your .indd; blank = use the doc already open in InDesign
    "capacity_map": {           // template page (1-based) -> how many images that page holds
        "4": 3, "5": 9, "6": 6, "7": 3, "8": 1, "9": 4, "10": 3, "11": 8
    }
}
```

**How it works:**
- **File** — pick your `.indd` (Browse...), or leave blank to render into whatever document is already open.
- **Scan Template** — runs `Template_Scanner.jsx` in InDesign, counting the `Img_##` frames on each page and auto-filling the capacity map. Editable by hand afterwards (`page = count`, one per line).
- `Auto_Agent_V5.py` loads `capacity_map` from config (falls back to `DEFAULT_CAPACITY_MAP`); `pick_template()` picks the page whose capacity is closest to the cluster size — no hardcoded page numbers.
- The blueprint carries `template_path`; `Auto_Renderer.jsx` opens/uses that document (or the active doc when blank).

**Required frame names in your template (the contract):**
| Frame name | Purpose |
|------------|---------|
| `Img_01` ... `Img_NN` | Image slots (rectangles). Count per page = that page's capacity. |
| `PageTitle` | Big-four category title |
| `PageTitle#3` | Material / thematic subfolder name |
| `PageTitle#4` | Reserved for manual user text (never written) |
| `ProjectName` | Slot project name |
| `Citation` | Caption block |

---

**Template roles (purpose tags) — optional, deterministic:**
`config -> template.roles = {page: role}` tags each template page with a purpose:
`hero` / `feature` / `grid` / `process` / `workshops` / `primaryresearch` /
`secondaryresearch` (or any label). Selection stays **capacity-first** (frame count
must fit the cluster -> no empty frames); the role only decides *which* page wins
among those that TIE on capacity. Priority: `hero` (1-image clusters) -> page's
category -> medium -> size (`grid` if >=5 imgs else `feature`). Pages tying on
capacity/role round-robin so every layout gets used. Edit roles in the control
panel's capacity editor as `page = count : role`. This is the safe, rules-based
return of the old intent->template feature - NO AI tags drive layout (that caused
the pre-V5 Hero Shot Trap + fragmentation).

## 6. The Pipeline (V5)

### Phase 1 — Sorting Agent (`02_Script/V5/01_Sorting_Agent.py`)  — **Claude Haiku 4.5**
- Reads `active_slot` from `config.json`
- Classifies each image in `00_Raw_Drop/` using **Claude Haiku 4.5 via the Anthropic API** (significantly more accurate than llama3.2-vision)
- Reads API key from `ANTHROPIC_API_KEY` env var — exits with clear error if missing
- **All images pre-processed with `sips -Z 1568 -s format jpeg`** before base64-encoding for upload. This serves two purposes:
  - Converts non-native formats (`.heic` / `.dng` / `.psd`) the API can't decode
  - Caps the longest side at 1568 px so base64-encoded payload stays well under Anthropic's 5 MB per-image limit
- Helper is still named `ollama_safe_image` for cross-script consistency
- Routes to `03_Materials/{category}/Slot_X/`
- `05_Unsorted/` is flat — fallback for unclassifiable images
- Renames: `{CategoryKey}_{Timestamp}_{OriginalName}`
- ~$0.002 per image via Anthropic API

### Control Panel — Drop Inbox  (V5.5)
A drag-and-drop staging area for adding new images to `00_Raw_Drop/` from Finder.
- **Open:** click **📥 Drop Inbox** in the Pipeline section
- Drag image files from Finder onto the white dropzone — files are **copied** into `00_Raw_Drop/` (originals stay in place)
- Or click the dropzone for the native file picker (works without `tkinterdnd2`)
- Thumbnail list below shows current Raw Drop contents with 64 px previews + file sizes
- Filename collisions auto-resolved with `_1`, `_2` suffixes
- **Remove Selected** button purges files from Raw Drop without sorting
- Falls back to browse-only if `tkinterdnd2` is not installed

### Control Panel — Manual Route
A bypass for cases where AI sorting is wrong or you want to pre-assign a batch before running the agent.
- **Open:** click **🗂️ Manual Route** in the Pipeline section
- File list (V5.5: now with **thumbnails** via `ttk.Treeview` + Pillow) shows everything in `00_Raw_Drop/` — Shift-click or ⌘-click to multi-select
- Choose **category**, **slot**, and an optional **Subfolder** name
  - Subfolder creates a thematic folder inside the slot (`03_SecondaryResearch/Slot_A/80s Posters/`)
  - Scanner treats each named subfolder as its own scan unit with its own page title
  - Leave blank to deposit straight into the slot folder
- Files renamed `{CategoryKey}_{Timestamp}_{OriginalName}` and moved immediately via `shutil.move`
- Button disabled during pipeline runs — no race conditions with Sorting Agent
- **Note:** Sorting Agent classifies by vision only — EXIF is deliberately not used for routing (too much category overlap). Manual Route is the designed override for AI misclassifications.

### Phase 2 — Brain Builder (`02_Script/00_Brain_Builder.py`) — OPTIONAL
- Samples up to 30 images → generates `taxonomy.json`
- Vocabulary injected into Word 2/3 of AI prompt at tagging time
- Skip entirely if not needed — V5 runs without it
- ⚠️ Prompt must request **process activities / visual media types** — never object names
- **Project context** is read from `config.json → brain_context` (set via control panel). Leave blank for generic tags.

### Phase 3 — Auto Agent (`02_Script/V5/Auto_Agent_V5.py`)
- Loads AI cache — skips inference for unchanged images (re-runs are near-instant)
- Tags each uncached image with llama3.2-vision (4 words)
- Reads EXIF capture date via `mdls` → fallback: filename timestamp → fallback: ctime
- **Date + family-bucket clustering:** `pool_key = f"{date_str}::{bucket_family(family)}"` — pages bond by both date AND medium
- **`FAMILY_BUCKET` normalization map** — collapses AI tag variants (`Render`/`DigitalRender`/`3DRender` → `Render`) into ~8 stable buckets, contains AI drift
- **Count-only template selection:** picks template by capacity proximity to cluster size
- Writes blueprint JSON + updates `latest.txt`
- Triggers InDesign via AppleScript — **InDesign must already be open**

### Phase 4 — Renderer (`02_Script/V5/Auto_Renderer.jsx`)
- JSX reads `latest.txt` → resolves blueprint path automatically
- Duplicates template pages, places images, auto-fits, corrects rotation
- Populates `PageTitle` frame (category name / thematic subfolder name) on every page
- Populates `ProjectName` frame (slot project name) on every page
- Injects captions at 5pt Italic: `Fig.1 Mid | Artifact | Observation [Photography]`
- All image operations in `try/catch` — broken images skip, never crash
- **Contents page is created manually in InDesign** — the renderer no longer auto-generates a TOC. Old blueprints with `page_type === "toc"` are silently skipped.

---

## 7. Scanner Depth Rules

| Structure | Behaviour |
|-----------|-----------|
| `top/` — no subfolders | Whole folder = 1 scan unit |
| `top/Slot_X/` — no sub-folders | Whole slot = 1 scan unit |
| `top/Slot_X/ThematicFolder/` | Each thematic folder = 1 scan unit |
| Loose images inside a slot (alongside sub-folders) | All pooled into 1 collective unit → clustering by date decides grouping |

**Thematic subfolders** can be used in any category. Create them manually if you want separate page groups per theme. Each subfolder becomes its own scan unit — its name (numeric prefix stripped) becomes the page title for all pages generated from it.

**Page title derivation:**
| Path | Page title |
|------|-----------|
| `02_Workshops/Slot_A/` | `Workshops` |
| `03_SecondaryResearch/Slot_A/01_80s Posters/` | `80s Posters` |
| `04_Process/Slot_A/Plastic Bag Research/` | `Plastic Bag Research` |

Image filenames never affect page titles. Spaces in folder names are preserved.

---

## 8. AI Cache

- Cache key: `"{rel_path}::{mtime:.6f}"` — invalidates when file is modified or moved
- Written incrementally — crash-safe
- First run: all images tagged (slow, ~3–5 min per 100 images). Subsequent runs: near-instant
- **Cache is valid across layout/code changes** — only stores AI tags, not layout decisions

```bash
rm 04_Blueprint/ai_cache.json   # force full re-tag on next run
```

---

## 9. Established Coding Patterns — DO NOT REMOVE

### Seamless Injection
Taxonomy words injected **directly into** `[Choices Word 2/3]` arrays — never appended as suffix. Appending causes logic deadlock.

### Date + Family-Bucket Clustering (V5.4)
```python
pool_key = f"{date_str}::{bucket_family(family)}"
```
Images cluster by both EXIF date AND medium bucket (Sketch / Render / Photo / Screen / Collage / Physical / Print / Paint). The `FAMILY_BUCKET` dict in `Auto_Agent_V5.py` normalizes raw AI family tags (`DigitalRender`, `3DRender`, `Render` → all `Render`) so pages bond by medium without exposing layout to AI tag drift. Unknown families fall through unchanged.

### Physical Cleanser
```python
re.sub(r'[^A-Za-z]', '', tag_string)
```

### Count-only Template Selection (V5)
```python
best = min(CAPACITY_MAP.keys(), key=lambda p: abs(CAPACITY_MAP[p] - count))
```

### JSX Safety Airbags
All image manipulation wrapped in `try/catch`. Errors logged, never crash.

### Pointer File Pattern
Python writes absolute blueprint path to `04_Blueprint/latest.txt`. JSX reads it on startup. Never pass path via AppleScript `with arguments`.

---

## 10. ⚠️ CRITICAL DO NOTS

### 🚫 DO NOT use Qwen2.5-VL 32B or any dynamic resolution model (for the LOCAL backend)
Dynamic resolution → KV Cache spike → OOM → Ollama crash. The local backend (Auto Agent + Brain Builder) is hard-locked to `llama3.2-vision`. Sorting Agent uses cloud Claude — this rule doesn't apply there.

### 🚫 DO NOT commit your `ANTHROPIC_API_KEY` to a repo
The key gives access to your billing. Keep it in `~/.zshrc` or `~/.bashrc` only — never in `config.json`, never in source files, never in the repo. Add `.env` to `.gitignore` if you ever switch to dotenv loading.

### 🚫 DO NOT let AI tags control layout grouping
AI tag inconsistency causes fragmented pages (55 pages instead of 15 in a past test). V5 uses date-only `pool_key`. Keep it that way.

### 🚫 DO NOT append instructions to prompts
Appending taxonomy/rules creates conflicting constraints → LLM deadlock. Use Seamless Injection only.

### 🚫 DO NOT let Brain Builder generate physical object names
Object names corrupt captions and confuse the model. Prompt must request process activities and media types.

### 🚫 DO NOT run the pipeline with InDesign dialogs open
Error 30486: "Cannot handle the request because a modal dialog or alert is active." Dismiss all InDesign alerts first.

### 🚫 DO NOT edit config.json manually
Use the control panel. Manual edits risk malformed JSON breaking all scripts simultaneously.

### 🚫 DO NOT use `python3` for the control panel
System Python 3.9.6's Tk 8.5 framework binary is absent on macOS 26 — crashes immediately. Use `python3.11` (Homebrew) only.

---

## 11. Naming Conventions

| Item | Format |
|------|--------|
| Folders | Numbered prefix: `00_`, `01_`, `02_`, etc. |
| Renamed images | `{CategoryKey}_{Timestamp}_{OriginalName}` |
| Blueprint files | `layout_data_v5_{timestamp}.json` |
| Tag format | `Scale \| Subject \| Intent \| Family` e.g. `Mid \| Artifact \| Observation \| Photography` |
| Page title | Slot key → project name from config; Thematic subfolder → stripped folder name |

---

## 12. Supported File Formats

| Format | Sorting Agent | Auto Agent (tagging) | InDesign placement |
|--------|--------------|---------------------|-------------------|
| `.jpg` `.jpeg` `.png` `.webp` | ✅ | ✅ | ✅ Full quality |
| `.heic` | ✅ | ✅ | ✅ Full quality |
| `.gif` | ✅ | ✅ | ✅ First frame only |
| `.psd` | ✅ | ✅ | ✅ Flattened preview |
| `.dng` | ✅ | ✅ | ⚠️ Low-res proxy — convert to JPEG for print |

---

## 13. Known Bug History (resolved — for future debuggers)

| Bug | Root Cause | Fix |
|-----|-----------|-----|
| Formatting Amnesia | LLM markdown bleed | Physical Cleanser |
| JSX Silent Crash | `*.json` glob grabbed taxonomy.json | Pointer file (`latest.txt`) |
| Hero Shot Trap | `Result` tag → 1-image template | Count-only template selection (V5) |
| Taxonomy Paradox | Appended vocab → conflicting constraints | Seamless Injection |
| AI Tag Inconsistency | Full-string clustering → split clusters | Date-only pool_key (V5) |
| Qwen OOM Crash | Dynamic resolution → KV spike | Hard-locked to llama3.2-vision |
| InDesign timeout -1712 | InDesign not open when pipeline fired | Ensure open before running |
| `with arguments` unreachable | AppleScript args not available at JSX level | Pointer file pattern |
| InDesign modal blocking 30486 | Previous alert left open | Dismiss alerts before re-running |
| `getctime` = transfer date | All photos transferred same day → one giant cluster | `mdls` EXIF reading + 2 fallbacks |
| 25 loose Process images → 25 Hero Shots | Each loose file = solo scan unit | Pool all loose files per slot |
| Tkinter crashes on macOS 26 | Apple removed Tk 8.5 binary from system framework | Use `python3.11` (Homebrew) + `brew install python-tk@3.11` |
| All pages titled with project name | `resolve_page_title` returned slot name instead of category | Fixed to return category label; slot name → `project_name` field |
| `ProjectName` frame never filled | JSX had no code for it | JSX now explicitly populates `ProjectName` on every content page |
| Sorting mixed SecondaryResearch/Process | Prompt used conceptual definitions — model can't infer intent | Rewrote prompt with visual signatures per category |
| `SecondaryResearch` → `Secondaryresearch` | `.capitalize()` mangles camelCase | Replaced with `CATEGORY_MAP` lookup table |
| Brain Builder context hardcoded | `USER_CONTEXT` string in source file | Moved to `config.json → brain_context`, editable via control panel |
| `.heic` `.dng` `.psd` `.gif` silently skipped | Not in `VALID_EXTENSIONS` | Added to all four extension lists |
| No GUI override for AI misclassifications | Sorting Agent is AI-only, no manual escape hatch | Added **Manual Route** popup to control panel — multi-select file list, category / slot / subfolder routing, immediate `shutil.move` |
| `.heic` `.dng` `.psd` `.gif` crash Ollama with `500: unknown format` | llama3.2-vision only decodes JPEG, PNG, WebP natively | Added `ollama_safe_image()` context manager — sips converts to temp JPEG before inference; temp file cleaned up in `finally` block |
| TOC auto-generation removed | User prefers full layout control over the contents page | Removed `renderTOCPage` from JSX, dropped `toc_sections` tracking from Auto Agent. Contents page is now created manually in InDesign. Legacy `page_type === "toc"` entries silently skipped for backward compatibility. |
| Mixed media on single page | Date-only `pool_key` lumped sketches, renders, screenshots together when shot/saved same day | Added `FAMILY_BUCKET` normalization map (8 buckets) and changed `pool_key = f"{date_str}::{bucket_family(family)}"`. Pages now bond by both date AND medium. AI tag drift contained by the bucket layer. |
| Pipeline buttons unreadable — white text on white surface | macOS 26 `tk.Button` ignores `bg=` (native button styling overrides); only `fg=` renders, default `fg="white"` is invisible | `_button` helper now uses `fg=DARK` + `highlightbackground=color, highlightthickness=2` so each button keeps a coloured border for identification |
| Slot name Entry text invisible | macOS 26 `tk.Entry` inherits broken default `fg="white"` | Explicit `fg=DARK, insertbackground=DARK` on all Entry widgets |
| `python3.11 -m pip` crashes with libexpat symbol error | brew Python compiled against newer libexpat than macOS 26 ships — ABI mismatch | Workaround: `DYLD_LIBRARY_PATH=/opt/homebrew/opt/expat/lib:$DYLD_LIBRARY_PATH` for pip operations and control panel launch. Permanent fix: `brew reinstall python@3.11` |
| Claude API rejects images >5 MB base64 with `400 invalid_request_error` | Anthropic per-image cap on base64-encoded payload (~3.75 MB raw). High-res PNG screenshots blow past it (e.g. 5.45 MB raw → 7.27 MB base64) | `ollama_safe_image` now ALWAYS runs `sips -Z 1568 -s format jpeg` regardless of input format. 1568 px is Anthropic's recommended max for vision; resized JPEGs are reliably <1 MB. ~50 ms per image overhead vs ~1.5 s API call — negligible. |
| No drag-and-drop from Finder into Raw Drop | Tkinter has no native cross-application DnD | Added **Drop Inbox** popup with `tkinterdnd2` (optional). Large dropzone binds `<<Drop>>`, parses tkinterdnd2's `{path with spaces}` format, copies files into `00_Raw_Drop/` with collision-avoid renames. Falls back to `filedialog.askopenfilenames` if `tkinterdnd2` not installed. |
| Manual Route showed filenames only — hard to identify images | `tk.Listbox` cannot display images | Refactored to `ttk.Treeview` with 64 px PhotoImage thumbnails via Pillow. For `.heic` / `.dng` / `.psd` / `.gif`, sips converts to JPEG first. In-memory cache keyed by `(path, mtime, size)`, LRU evicts at 400 entries. Falls back to filenames-only without Pillow. |
