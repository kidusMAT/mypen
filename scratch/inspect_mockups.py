import re

for filename in ['Books.dc.html', 'Main.dc.html', 'Contests.dc.html']:
    path = f'mockups/source/{filename}'
    with open(path, encoding='utf-8') as f:
        text = f.read()
    print(f'=== {filename} ===')
    matches = re.findall(r'<span style="font:600 24px/1\.15 Newsreader,serif;color:#111">([^<]+)</span>.*?<span style="font-size:14px;color:#555">([^<]+)</span>', text, re.DOTALL)
    for title, author in matches:
        print(f'  Story: {title.strip()} | Author: {author.strip()}')

    # Look for contest info
    contest_matches = re.findall(r'<div style="padding:40px;border-radius:20px;background:#F1F0FB;margin-bottom:32px">.*?</div>', text, re.DOTALL)
    for cm in contest_matches:
        print(f'  Contest box found: {cm[:300]}...')
