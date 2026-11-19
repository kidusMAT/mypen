import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()

from django.test import Client
from newapp.models import Book, Contest, Chapter

client = Client(SERVER_NAME='127.0.0.1')

# 1. Test /books/
resp = client.get('/books/')
print(f"/books/ status: {resp.status_code}")
content = resp.content.decode('utf-8')
print("Has 'ክረምት' on /books/:", 'ክረምት' in content)
print("Has 'ተባቅተናል' on /books/:", 'ተባቅተናል' in content)
print("Has 'ጻድቁ ሃበሻ' on /books/:", 'ጻድቁ ሃበሻ' in content)
print("Has 'ተክለወልድ' on /books/:", 'ተክለወልድ' in content)

# 2. Test / (Home)
resp_home = client.get('/')
print(f"/ status: {resp_home.status_code}")
content_home = resp_home.content.decode('utf-8')
print("Has 'ክረምት' on /:", 'ክረምት' in content_home)
print("Has 'ተባቅተናል' on /:", 'ተባቅተናል' in content_home)

# 3. Test /contests/
resp_contests = client.get('/contests/')
print(f"/contests/ status: {resp_contests.status_code}")
content_contests = resp_contests.content.decode('utf-8')
print("Has 'ክረምት Fiction Contest' on /contests/:", 'ክረምት Fiction Contest' in content_contests)
print("Has '10,000 ETB' on /contests/:", '10,000 ETB' in content_contests)

# 4. Test /search/?q=ክረምት
resp_search = client.get('/search/?q=ክረምት')
print(f"/search/?q=ክረምት status: {resp_search.status_code}")
content_search = resp_search.content.decode('utf-8')
print("Has 'ክረምት' in search results:", 'ክረምት' in content_search)

# 5. Test /book/<id>/
book = Book.objects.filter(title='ክረምት').first()
if book:
    resp_book = client.get(f'/book/{book.id}/')
    print(f"/book/{book.id}/ status: {resp_book.status_code}")
    content_b = resp_book.content.decode('utf-8')
    print("Has chapters listed:", 'ምዕራፍ' in content_b)
