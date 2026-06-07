# InDesign Auto-Layout Engine — CLAUDE.md  ⟨NO_AI BUILD⟩
**Version:** 5.5-NO_AI | **Last updated:** 2026-06-05

> This file is the single source of truth for any AI assistant working on this project.
> Read it entirely before writing or modifying any code.

---

## 0. ⚠️ This Is the NO_AI Fork

This folder is a **pure script / algorithm** fork of the original AI engine. There is
**no vision model, no Ollama, no AI tag cache, no Brain Builder / taxonomy.** Every
decision the AI used to make is replaced by deterministic metadata heuristics:

| Decision | AI build (original) | NO_AI build (this fork) |
|----------|---------------------|--------------------------|
| **Sorting** (which of the 4 categories) | llama3.2-vision looks at the image | **Metadata heuristics** in `classify()`: HEIC / camera-EXIF → Workshops · screenshot name → Process · `.psd`/`.dng`/design-software EXIF → Process · other rasters → SecondaryResearch · else → Unsorted. PrimaryResearch (mind maps) has no metadata signature → never auto-assigned, use Manual Route. Approximate by design — Manual Route is the override. |
| **Medium / "family"** (for clustering) | AI 4th word | **`metadata_family()`**: camera/HEIC/DNG → Photo · screenshot/GIF → Screen · everything else → Render |
| **Clustering** | `date :: AI-family-bucket` | `date :: metadata-family-bucket` — same logic, family comes from metadata |
| **Captions** | `Fig.N Scale \| Subject \| Intent [Family]` | `Fig.N  {Category} · {Date}` — deterministic from folder + EXIF date |

Everything else is **identical** to the AI build: scanner depth rules, count-only
template selection, EXIF orientation baking (`04_Blueprint/_oriented/`), the three
title frames (`PageTitle` / `PageTitle#3` / `PageTitle#4`), `FILL_PROPORTIONALLY`
image fitting, delta mode, the renderer JSX, and the control panel (minus the Brain
Builder button + context box, which are removed).

**Dependencies dropped:** `ollama` package, `ollama pull llama3.2-vision`.
**Dependencies kept:** Python 3.11, Tkinter, Pillow (now **required** — drives both
metadata reading and orientation baking), optional `tkinterdnd2`, Adobe InDesign.

---

## 1. What This Does

An end-to-end **algorithmic** Visual-Metadata & Automated Typesetting Pipeline.
Drop hundreds of messy process photos in; a dense, 50+ page, print-ready **Process Book** in Adobe InDesign comes out automatically — no AI inference involved.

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
| Ollama | https://ollama.com — then `ollama pull llama3.2-vision` |
| `ollama` Python package | `pip3.11 install ollama` |
| **`Pillow` (image thumbnails)** | `pip3.11 install Pillow` |
| **`tkinterdnd2` (drag-and-drop from Finder)** | `pip3.11 install tkinterdnd2` |
| Adobe InDesign | Must be open before running the pipeline |

> ⚠️ **Always use `python3.11`** — the system `python3` has a broken Tk 8.5 on macOS 26 and crashes immediately. This is an Apple bug, not fixable without brew.

> ⚠️ **macOS 26 + brew Python pip workaround** — `python3.11 -m pip install …` fails with `Symbol not found: _XML_SetAllocTrackerActivationThreshold` because brew Python was compiled against a newer libexpat than macOS 26 ships. Workaround for all pip operations:
> ```bash
> DYLD_LIBRARY_PATH=/opt/homebrew/opt/expat/lib:$DYLD_LIBRARY_PATH python3.11 -m pip install <pkg>
> ```
> Long-term fix: `brew reinstall python@3.11` rebuilds against current libexpat.

> ℹ️  `Pillow` and `tkinterdnd2` are **optional**. Without them, thumbnails fall back to filenames-only and the Drop Inbox popup falls back to a "Browse…" file picker. The pipeline still works either way.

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
| Local AI inference | Ollama |
| **Vision model** | **llama3.2-vision (11B) — the ONLY approved model** |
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
    ├── _oriented/                  # Upright copies of EXIF-rotated images (auto-created; safe to delete)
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

## 5.6 Body text / notes — NOT in the NO_AI build

The NO_AI build deliberately has **no markdown-notes feature**. A deterministic
matcher can route a note to the right page but can't compose paragraph-to-image
(it left the user hand-fixing copy). That belongs in the **AI build** as *extractive*
composition (AI selects & orders the user's OWN sentences per image, keeping their
voice) — roadmapped, not built. NO_AI page body frames keep the template's own text.

---

## 6. The Pipeline (V5)

### Phase 1 — Sorting Agent (`02_Script/V5/01_Sorting_Agent.py`)
- Reads `active_slot` from `config.json`
- Classifies each image in `00_Raw_Drop/` using llama3.2-vision
- Routes to `03_Materials/{category}/Slot_X/`
- `05_Unsorted/` is flat — fallback for unclassifiable images
- Renames: `{CategoryKey}_{Timestamp}_{OriginalName}`

### Control Panel — Drop Inbox  (V5.5)
A drag-and-drop staging area for adding new images to `00_Raw_Drop/` from Finder.
- **Open:** click **📥 Drop Inbox** in the Pipeline section — popup appears beside the main window
- Drag image files from Finder onto the white dropzone — files are **copied** (originals stay in place) into `00_Raw_Drop/`
- Or click the dropzone to use the native file picker (works without `tkinterdnd2`)
- Thumbnail list below shows current `00_Raw_Drop/` contents with 64px previews + file sizes
- Filename collisions auto-resolved with `_1`, `_2` suffixes
- **Remove Selected** button purges files from Raw Drop without sorting
- Falls back to browse-only if `tkinterdnd2` is not installed

### Control Panel — Manual Route
A bypass for cases where AI sorting is wrong or you want to pre-assign a batch before running the agent.
- **Open:** click **🗂️ Manual Route** in the Pipeline section — a popup appears beside the main window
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
- **EXIF orientation baking** — any image carrying a rotate flag (tag ≠ 1) gets an upright JPEG copy written to `04_Blueprint/_oriented/` via Pillow `ImageOps.exif_transpose`; the blueprint points InDesign at the copy. Originals are never modified, so capture dates and the AI cache stay valid. Copies are cached by mtime (regenerated only when the source changes). Requires Pillow — without it, correction is skipped with a warning
- Tags each uncached image with llama3.2-vision (4 words)
- Reads EXIF capture date via `mdls` → fallback: filename timestamp → fallback: ctime
- **Date + family-bucket clustering:** `pool_key = f"{date_str}::{bucket_family(family)}"` — pages bond by both date AND medium
- **`FAMILY_BUCKET` normalization map** — collapses AI tag variants (`Render`/`DigitalRender`/`3DRender` → `Render`) into ~8 stable buckets, contains AI drift
- **Count-only template selection:** picks template by capacity proximity to cluster size
- Writes blueprint JSON + updates `latest.txt`
- Triggers InDesign via AppleScript — **InDesign must already be open**

### Phase 4 — Renderer (`02_Script/V5/Auto_Renderer.jsx`)
- JSX reads `latest.txt` → resolves blueprint path automatically
- Duplicates template pages, places images with a **smart fit**: FILL the frame (cover, touch all four corners) when the crop is mild, but fall back to fit-whole-image (`PROPORTIONALLY`) when the image/frame aspect mismatch is so strong that FILL would keep <50% of the image visible (prevents the "content way too large" over-zoom)
- **Orientation is baked upstream** — Auto Agent rewrites EXIF-rotated images upright (see §6 Phase 3 / §9 EXIF Orientation Baking) so InDesign always receives upright pixels. The renderer never sets `rotationAngle` (InDesign 2024 ignores the EXIF flag on place, so trusting it left ~35% of Slot_A photos sideways)
- Populates `PageTitle` (big-four category), `PageTitle#3` (material / thematic subfolder name), leaves `PageTitle#4` for manual user text — on every page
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

### EXIF Orientation Baking (non-destructive)
```python
render_abs = upright_path(full_path)   # upright copy in 04_Blueprint/_oriented if EXIF-rotated, else original
elem_path  = "../" + os.path.relpath(render_abs, PROJECT_ROOT)
```
InDesign 2024 ignores the EXIF Orientation flag on place, so rotated photos must be physically rewritten upright (Pillow `ImageOps.exif_transpose`). **Never modify originals** — that would change mtimes and invalidate the AI cache, and strip the capture date used for clustering. Always write upright copies to a side folder and repoint the blueprint. Copies are cached by source mtime.

### JSX Safety Airbags
All image manipulation wrapped in `try/catch`. Errors logged, never crash.

### Pointer File Pattern
Python writes absolute blueprint path to `04_Blueprint/latest.txt`. JSX reads it on startup. Never pass path via AppleScript `with arguments`.

---

## 10. ⚠️ CRITICAL DO NOTS

### 🚫 DO NOT use Qwen2.5-VL 32B or any dynamic resolution model
Dynamic resolution → KV Cache spike → OOM → Ollama crash. `llama3.2-vision` only.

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
| Mixed media on single page | Date-only `pool_key` lumped sketches, renders, screenshots together when shot/saved same day | Added `FAMILY_BUCKET` normalization map (8 buckets: Sketch / Render / Photo / Screen / Collage / Physical / Print / Paint) and changed `pool_key = f"{date_str}::{bucket_family(family)}"`. Pages now bond by both date AND medium. Unknown families fall through unchanged — graceful degradation. AI tag drift contained by the bucket layer, so this does NOT reintroduce the V3 fragmentation pattern. |
| Pipeline buttons unreadable — white text on white surface | macOS 26 `tk.Button` ignores `bg=` parameter (native button styling overrides); only `fg=` renders, and the default `fg="white"` is invisible against the system-default light button | Changed `_button` helper to `fg=DARK`, added `highlightbackground=color, highlightthickness=2` so each button keeps a coloured border (blue/green/purple/orange) for visual identification |
| Slot name Entry text invisible — typed text not showing | macOS 26 `tk.Entry` inherits a broken default `fg="white"` on white background | Explicit `fg=DARK, insertbackground=DARK` on all `tk.Entry` widgets (slot names + Manual Route subfolder field) |
| `python3.11 -m pip` crashes with `Symbol not found: _XML_SetAllocTrackerActivationThreshold` | brew's Python 3.11.15 was compiled against a newer libexpat than the one macOS 26 ships at `/usr/lib/libexpat.1.dylib` — ABI mismatch crashes pyexpat at module load | Workaround: prefix pip operations with `DYLD_LIBRARY_PATH=/opt/homebrew/opt/expat/lib:$DYLD_LIBRARY_PATH`. The same DYLD must be set when launching the control panel if it imports any pip-installed C-extension module. Permanent fix: `brew reinstall python@3.11` rebuilds against current libexpat |
| No drag-and-drop from Finder into Raw Drop | Tkinter has no native cross-application DnD support | Added **Drop Inbox** popup using `tkinterdnd2` (optional) — large dropzone area binds `<<Drop>>` event, parses tkinterdnd2's `{path with spaces}` format, copies files into `00_Raw_Drop/` with collision-avoid renames. Falls back to `filedialog.askopenfilenames` browse picker if `tkinterdnd2` not installed. |
| Manual Route showed filenames only — hard to identify images visually before routing | `tk.Listbox` cannot display images | Refactored to `ttk.Treeview` with PhotoImage thumbnails (64 px). Pillow generates thumbnails; for `.heic` / `.dng` / `.psd` / `.gif`, sips converts to JPEG first. In-memory cache keyed by `(path, mtime, size)` with LRU-style eviction at 400 entries. Falls back to filenames-only if Pillow not installed. |
| Page title overloaded — same `page_title` field held the category on some pages and the material name on others | `resolve_page_title` returned thematic name for 3-level paths but category for 2-level | Split into `resolve_page_title` (always big-four category → `PageTitle` frame) + `resolve_material_title` (thematic/subfolder name → `PageTitle#3` frame). Blueprint now emits both `page_title` and `page_material`. `PageTitle#4` reserved for manual user text. JSX `PageTitle` loose-match fallback now skips names containing `#` so it can't grab the #3/#4 frames. |
| Inconsistent caption font size | JSX set `pointSize = 5` **before** `fontStyle = "Italic"`; applying the italic variant resets the run to the style group's default size, silently overriding 5pt wherever the font had a real italic cut | Reordered: set `fontStyle` first, `pointSize` last, each in its own `try` (so a font with no italic cut can't block sizing), via `characters.everyItem()` for full-range coverage |
| Vertical images sometimes rotated 90° | Two layers: (1) JSX forced `imgFrame.images[0].rotationAngle = 0`; (2) **InDesign 2024 does not honour the EXIF Orientation flag on place at all** — ~99/285 Slot_A photos carried tag 6/8/3 and rendered sideways | Removed the JSX `rotationAngle` reset AND bake the rotation into the pixels upstream: Auto Agent writes upright copies to `04_Blueprint/_oriented/` via Pillow `ImageOps.exif_transpose`, blueprint points there. (sips bake rejected — it can't even read the orientation tag here, let alone rewrite it; relying on InDesign native EXIF rejected — it ignores the flag) |
| Images left gaps in the frame | `FitOptions.PROPORTIONALLY` fits the image *inside* the frame | Switched to `FitOptions.FILL_PROPORTIONALLY` + `CENTER_CONTENT` — image scales to cover all four corners, overflow cropped and centred |
| Images "way too large to see" (severe over-crop) | Unconditional `FILL_PROPORTIONALLY`: when image aspect ≠ frame aspect strongly (e.g. a tall graphic in a wide frame), FILL zoomed it until only a tiny unreadable slice showed | **Smart fit** in JSX: compute `keep = fitScale/fillScale` (fraction of image still visible if filled). `keep ≥ 0.5` → FILL; `keep < 0.5` → `PROPORTIONALLY` (show whole image). Threshold tunable via the `keep >= 0.5` constant |
| Pages painted black; empty frames show as black boxes (red-X) | The template's `Img_##` frames carry a **black placeholder fill**. Empty leftover frames, and the margins left by a fit-to-whole placement, revealed that black | JSX now sets every `Img_##` rectangle's `fillColor = "None"` on each duplicated page, so uncovered area is transparent (page white) instead of black |
