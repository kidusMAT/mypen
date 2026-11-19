with open('templates/newapp/read_script.html', encoding='utf-8') as f:
    text = f.read()

import re
m = re.search(r'\.screenplay-box\s*{[^}]+}', text)
if m:
    print(m.group(0))
