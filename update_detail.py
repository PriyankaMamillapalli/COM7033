from pathlib import Path
import re
p=Path('templates/detail.html')
s=p.read_text(encoding='utf-8')
if re.search(r'\{\{\s*c\.reference\s*\}\}',s):
    print('Detail reference already present.')
else:
    pattern=r'(<h1\b[^>]*>\s*Request\s+)\{\{\s*c\.id\s*\}\}'
    updated,n=re.subn(pattern,r'\1{{c.reference}}',s)
    if n!=1: raise SystemExit('Detail heading differs; no changes made. Send current templates/detail.html.')
    p.write_text(updated,encoding='utf-8')
    print('Detail heading updated.')
