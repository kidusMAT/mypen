import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()

from django.test import Client
from django.contrib.auth.models import User

client = Client(SERVER_NAME='127.0.0.1')
user = User.objects.first()
client.force_login(user)

# 1. Test Book Write layout
resp_book = client.get('/write/?type=book')
print("/write/?type=book status:", resp_book.status_code)
content_book = resp_book.content.decode('utf-8')
print("Has 'CHAPTERS':", 'CHAPTERS' in content_book)
print("Has 'Book details':", 'Book details' in content_book)
print("Has 'Add cover':", 'Add cover' in content_book)
print("Has 'Ongoing':", 'Ongoing' in content_book)

# 2. Test Poem Write layout
resp_poem = client.get('/write/?type=poem')
print("/write/?type=poem status:", resp_poem.status_code)
content_poem = resp_poem.content.decode('utf-8')
print("Has 'LIVE PREVIEW':", 'LIVE PREVIEW' in content_poem)
print("Has '[Poem title]':", '[Poem title]' in content_poem)
print("Has stanzas counter element:", 'poemMetrics' in content_poem)

# 3. Test Script Write layout
resp_script = client.get('/write/?type=script')
print("/write/?type=script status:", resp_script.status_code)
content_script = resp_script.content.decode('utf-8')
print("Has 'SCENES':", 'SCENES' in content_script)
print("Has 'Scene heading':", 'Scene heading' in content_script)
print("Has screenplay canvas:", 'screenplayCanvas' in content_script)
print("Has 'Next line type:':", 'Next line type:' in content_script)

# 4. Test Confessions page for emojis
resp_conf = client.get('/confessions/')
print("/confessions/ status:", resp_conf.status_code)
content_conf = resp_conf.content.decode('utf-8')
print("Has lock emoji 🔒 in confessions:", '🔒' in content_conf)
print("Has any emojis in confessions:", any(ord(c) > 0x1f000 for c in content_conf))
