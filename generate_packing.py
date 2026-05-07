import os
import openpyxl

packs_dir = r'C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\packs'
output_file = r'C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\AutoPacking.xlsx'

wb = openpyxl.Workbook()
ws = wb.active
ws.title = 'Sheet1'

ws.append(['w_type', 'w_sub', 'w_topic', 'w_file', 'w_display'])

for w_sub in sorted(os.listdir(packs_dir)):
    sub_path = os.path.join(packs_dir, w_sub)
    if not os.path.isdir(sub_path):
        continue
    for w_topic in sorted(os.listdir(sub_path)):
        topic_path = os.path.join(sub_path, w_topic)
        if not os.path.isdir(topic_path):
            continue
        for w_file in sorted(os.listdir(topic_path)):
            file_path = os.path.join(topic_path, w_file)
            if not os.path.isdir(file_path):
                continue
            ws.append(['packs', w_sub, w_topic, w_file, ''])

wb.save(output_file)
print(f"Done. {ws.max_row - 1} rows written to {output_file}")
