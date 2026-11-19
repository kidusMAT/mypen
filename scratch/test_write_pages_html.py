import os, sys, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.test import Client
from django.contrib.auth.models import User
from newapp.models import Chapter, Script, Poem

client = Client()
user = User.objects.first()
if user:
    client.force_login(user)

routes_to_test = [
    ('/chapter/write/18/', 'Write Chapter 18'),
    ('/poem/write/6/', 'Write Poem 6'),
    ('/script/write/16/', 'Write Script 16'),
    ('/write/', 'Write Choose Type'),
    ('/write/?type=book', 'Write Book (New)'),
    ('/write/?type=poem', 'Write Poem (New)'),
    ('/write/?type=script', 'Write Script (New)'),
    ('/chapter/18/read/', 'Read Chapter 18'),
    ('/script/16/read/', 'Read Script 16'),
    ('/poem/6/read/', 'Read Poem 6'),
]

for url, label in routes_to_test:
    res = client.get(url, follow=True)
    content = res.content.decode('utf-8')
    status = res.status_code
    
    # Check for leaked HTML tags in textareas or inputs
    textarea_matches = re.findall(r'<textarea[^>]*>(.*?)</textarea>', content, re.DOTALL)
    leaked_in_textarea = False
    for t in textarea_matches:
        # Check if raw HTML tags like <div>, <span>, <br>, <b> exist inside textarea
        if re.search(r'<(div|span|br|b|i|p|strong|em)\b', t, re.IGNORECASE):
            leaked_in_textarea = True
            print(f"[{label}] LEAK IN TEXTAREA! Content: {repr(t[:100])}")
            
    # Check if raw HTML tags exist in live preview
    preview_match = re.search(r'id="previewBody"[^>]*>(.*?)</div>', content, re.DOTALL)
    leaked_in_preview = False
    if preview_match:
        pb = preview_match.group(1)
        if re.search(r'<(div|span|br|b|i|p)\b', pb, re.IGNORECASE):
            leaked_in_preview = True
            print(f"[{label}] LEAK IN PREVIEW! Content: {repr(pb[:100])}")
            
    # Check if raw JSON or unrendered tags in script view
    script_box = re.search(r'class="screenplay-box"[^>]*>(.*?)</div>', content, re.DOTALL)
    leaked_in_script = False
    if script_box:
        sb = script_box.group(1)
        if re.search(r'<(div|span)\b', sb, re.IGNORECASE) and 'class="sc-line' not in sb:
            leaked_in_script = True
            print(f"[{label}] LEAK IN SCRIPT BOX! Content: {repr(sb[:100])}")
            
    print(f"Route {url} ({label}) -> Status: {status}, Textarea leak: {leaked_in_textarea}, Preview leak: {leaked_in_preview}, Script leak: {leaked_in_script}")

print("\n--- Check Completed ---")
