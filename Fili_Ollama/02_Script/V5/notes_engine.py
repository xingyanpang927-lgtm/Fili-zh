"""
Fili Notes Engine (AI build) — CHRONOLOGICAL text injection.

No links, no filename matching (the Sorting Agent renames every image, so neither
is reliable). Instead notes are routed to pages purely by DATE: a note dated D
flows onto the page(s) whose photos were captured on D (Fili already clusters
pages by EXIF date). A note's date comes from, in order:
  1. frontmatter `date:`   2. a date in the filename   3. the file's mtime
Deterministic — no AI. Each sentence is placed once, flowing across that date's
pages in reading order.
"""
import os, re, glob, time
from collections import defaultdict

# ── parsing ──────────────────────────────────────────────────────────────
def _parse_frontmatter(text):
    fm, body = {}, text
    if text.startswith('---'):
        end = text.find('\n---', 3)
        if end != -1:
            raw, body = text[3:end].strip(), text[end + 4:].lstrip('\n')
            for line in raw.splitlines():
                if ':' in line:
                    k, v = line.split(':', 1)
                    k, v = k.strip().lower(), v.strip()
                    if k == 'tags':
                        v = [t.strip().strip('[]"\'').lstrip('#')
                             for t in re.split(r'[,\s]+', v) if t.strip().strip('[]"\'')]
                    fm[k] = v
    return fm, body

def _clean_body(text):
    text = re.sub(r'!\[\[[^\]]*\]\]|!\[[^\]]*\]\([^)]*\)', '', text)   # drop image embeds
    text = re.sub(r'^#{1,6}[ \t].*$', '', text, flags=re.M)            # drop heading lines
    text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)
    text = re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)', r'\1', text)
    text = re.sub(r'`([^`]+)`', r'\1', text)
    return re.sub(r'\n{3,}', '\n\n', text).strip()

def _to_dot_date(y, m, d):
    return f"{y}.{m}.{d}"

def _note_date(path, fm):
    """Normalised 'YYYY.MM.DD': frontmatter date → filename date → file mtime."""
    m = re.search(r'(\d{4})[-./](\d{1,2})[-./](\d{1,2})', str(fm.get('date', '') or ''))
    if m:
        return _to_dot_date(m.group(1), m.group(2).zfill(2), m.group(3).zfill(2))
    m = re.search(r'(\d{4})[-._]?(\d{2})[-._]?(\d{2})', os.path.basename(path))
    if m:
        return _to_dot_date(m.group(1), m.group(2), m.group(3))
    return time.strftime("%Y.%m.%d", time.localtime(os.path.getmtime(path)))

def parse_note(path):
    raw      = open(path, encoding='utf-8').read()
    fm, body = _parse_frontmatter(raw)
    return {
        "source": os.path.basename(path),
        "date":   _note_date(path, fm),
        "text":   _clean_body(body),
    }

def build_note_index(notes_dir):
    paths = []
    for ext in ('*.md', '*.markdown', '*.txt'):
        paths += glob.glob(os.path.join(notes_dir, '**', ext), recursive=True)
    return [parse_note(p) for p in sorted(set(paths))]

# ── chronological pooling ────────────────────────────────────────────────
def split_sentences(text):
    parts = re.split(r'(?<=[.!?])\s+|\n+', text or "")
    return [s.strip() for s in parts if len(s.strip()) > 1]

def notes_by_date(notes):
    """{ 'YYYY.MM.DD' : [sentence, …] } in chronological note order.
    Returns mutable lists so the caller can consume sentences as pages fill."""
    pool = defaultdict(list)
    for n in sorted(notes, key=lambda x: (x['date'], x['source'])):
        pool[n['date']].extend(split_sentences(n['text']))
    return dict(pool)

def distribute_sentences(sentences, n=3):
    """Spread sentences across n columns in reading order, balanced by length;
    sentences within a column join as prose. Returns n strings."""
    cols = [[] for _ in range(n)]
    if not sentences:
        return [""] * n
    target = sum(len(s) for s in sentences) / n
    col, acc = 0, 0
    for s in sentences:
        cols[col].append(s)
        acc += len(s)
        if col < n - 1 and acc >= target * (col + 1):
            col += 1
    return [" ".join(c) for c in cols]
