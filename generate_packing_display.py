import os
import re
import openpyxl
import difflib

ALLLINKS_PATH = r'C:\Users\abbas\ME Inc EXT\0000-MONTESSORI ONLINE\00-AllLinks\All links.xlsx'
AUTOPACKING_PATH = r'C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\AutoPacking.xlsx'
OUTPUT_PATH = r'C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\AutopackingWithDisplay.xlsx'

# ── Routing: AutoPacking w_topic → AllLinks tab name ─────────────────────────
def get_tab(w_sub, w_topic):
    if w_sub == 'math':
        return 'Math'
    topic = w_topic.lower()
    if topic == 'gws':
        return 'GWS'
    if topic == 'writing':
        return 'Writing'
    if topic in ('advancedreaders', 'montessorireader'):
        return 'Readers'
    if topic in ('sounds', 'pinkblue', 'green'):
        return 'Lessons'
    return None

# ── Normalization helpers ─────────────────────────────────────────────────────
def normalize_display(raw, tab):
    """Normalize an AllLinks display name for matching."""
    s = re.sub(r'\.url$', '', raw, flags=re.I).strip()
    if tab == 'Readers':
        # Strip "Book - NN - " prefix
        s = re.sub(r'^Book\s*-\s*\d+\s*-\s*', '', s, flags=re.I)
    elif tab == 'GWS':
        # Strip "NNN - Grammar " or "NNN - Word Study - "
        s = re.sub(r'^\d+\s*-\s*(grammar|word study)\s*[-–]?\s*', '', s, flags=re.I)
    elif tab == 'Math':
        # Strip leading "NNN - " if present
        s = re.sub(r'^\d+\s*-\s*', '', s)
    elif tab == 'Writing':
        # Keep full string; strip ".url" already done
        pass
    elif tab == 'Lessons':
        # Strip "NN - " prefix
        s = re.sub(r'^\d+\s*-\s*', '', s)
    # Final: lowercase, remove non-alphanumeric
    return re.sub(r'[^a-z0-9]', '', s.lower())

def normalize_wfile(w_file):
    """Normalize a w_file name for matching."""
    s = w_file
    # Strip leading number prefix like "001-" or "01-"
    s = re.sub(r'^\d+[-_]', '', s)
    return re.sub(r'[^a-z0-9]', '', s.lower())

# ── Load AllLinks into per-tab lookup {normalized_key: original_display} ─────
print("Loading AllLinks...")
wb_links = openpyxl.load_workbook(ALLLINKS_PATH, read_only=True)
tab_lookup = {}   # tab_name → {norm_key: display_str}
for tab_name in wb_links.sheetnames:
    ws = wb_links[tab_name]
    lookup = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        val = row[0]
        if not val:
            continue
        display = re.sub(r'\.url$', '', str(val), flags=re.I).strip()
        norm = normalize_display(str(val), tab_name.split(' ')[0])
        lookup[norm] = display
    tab_lookup[tab_name.split(' ')[0]] = lookup   # key by first word of tab name
    print(f"  {tab_name}: {len(lookup)} entries loaded")

# ── Load AutoPacking ──────────────────────────────────────────────────────────
print("\nLoading AutoPacking...")
wb_pack = openpyxl.load_workbook(AUTOPACKING_PATH, read_only=True)
ws_pack = wb_pack.active
rows = list(ws_pack.iter_rows(values_only=True))
headers = rows[0]
data = rows[1:]
print(f"  {len(data)} rows")

# ── Match each row ────────────────────────────────────────────────────────────
def find_display(w_sub, w_topic, w_file):
    tab = get_tab(w_sub, w_topic)
    if not tab:
        return ''
    lookup = tab_lookup.get(tab, {})
    if not lookup:
        return ''
    norm_file = normalize_wfile(w_file)
    keys = list(lookup.keys())
    matches = difflib.get_close_matches(norm_file, keys, n=1, cutoff=0.60)
    if matches:
        return lookup[matches[0]]
    return ''

print("\nMatching rows...")
matched = 0
unmatched = 0
results = []
for row in data:
    w_type, w_sub, w_topic, w_file, _ = row
    display = find_display(str(w_sub or ''), str(w_topic or ''), str(w_file or ''))
    if display:
        matched += 1
    else:
        unmatched += 1
    results.append((w_type, w_sub, w_topic, w_file, display))

print(f"  Matched: {matched}  |  Unmatched (blank): {unmatched}")

# ── Write output Excel ────────────────────────────────────────────────────────
print(f"\nWriting {OUTPUT_PATH}...")
wb_out = openpyxl.Workbook()
ws_out = wb_out.active
ws_out.title = 'Sheet1'
ws_out.append(['w_type', 'w_sub', 'w_topic', 'w_file', 'w_display'])
for row in results:
    ws_out.append(list(row))
wb_out.save(OUTPUT_PATH)
print(f"Done. {len(results)} rows written.")
