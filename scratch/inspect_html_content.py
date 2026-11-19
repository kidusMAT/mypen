import os, sys, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from newapp.models import Script, Chapter, Poem, ScriptEpisode

print("=== SCRIPTS ===")
for sc in Script.objects.all():
    c = sc.content or ''
    if '<' in c:
        classes = set(re.findall(r'class=["\']([^"\']+)["\']', c))
        tags = set(re.findall(r'<([a-zA-Z0-9]+)', c))
        print(f"Script {sc.id} ({sc.title}): tags={tags}, classes={classes}")
        print("First 200 chars:", repr(c[:200]))

print("\n=== CHAPTER SAMPLE ===")
for ch in Chapter.objects.all()[:3]:
    c = ch.content or ''
    if '<' in c:
        print(f"Chapter {ch.id} ({ch.title}) sample: {repr(c[:250])}")
