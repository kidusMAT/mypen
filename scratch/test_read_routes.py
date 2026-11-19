import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.test import Client
from newapp.models import Poem

client = Client()
p6 = Poem.objects.get(id=6)
client.force_login(p6.author)
r = client.get(f'/poem/read/{p6.id}/')
print(f"Poem 6 preview (by author {p6.author.username}): status={r.status_code}")
