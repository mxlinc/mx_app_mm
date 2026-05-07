import openpyxl
import re

ALLLINKS = r'C:\Users\abbas\ME Inc EXT\0000-MONTESSORI ONLINE\00-AllLinks\All links.xlsx'
PACKED   = r'C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\AutopackingWithDisplay.xlsx'
OUT      = r'C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\UnusedAllLinks.txt'

# Load all display values that WERE used in AutopackingWithDisplay
wb_p = openpyxl.load_workbook(PACKED, read_only=True)
used = set()
for r in wb_p.active.iter_rows(min_row=2, values_only=True):
    if r[4]:
        used.add(r[4].strip())

# Load AllLinks and find entries NOT in used
wb_l = openpyxl.load_workbook(ALLLINKS, read_only=True)
lines = []
for tab in wb_l.sheetnames:
    ws = wb_l[tab]
    tab_label = tab.split('<')[0].strip()
    for row in ws.iter_rows(min_row=2, values_only=True):
        val = row[0]
        if not val:
            continue
        display = re.sub(r'\.url$', '', str(val), flags=re.I).strip()
        if display not in used:
            lines.append(f'{tab_label}/{display}')

with open(OUT, 'w', encoding='utf-8') as f:
    f.write('\n'.join(sorted(lines)))
print(f'Done. {len(lines)} unused AllLinks entries written to {OUT}')
