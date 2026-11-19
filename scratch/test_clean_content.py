import os, sys, re, html
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from newapp.models import Script, Chapter, Poem, ScriptEpisode

class HTMLToPlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.pieces = []
        self.block_tags = {'div', 'p', 'br', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr'}
        
    def handle_starttag(self, tag, attrs):
        if tag in self.block_tags:
            self.pieces.append('\n')
            
    def handle_endtag(self, tag):
        if tag in self.block_tags and tag != 'br':
            self.pieces.append('\n')
            
    def handle_data(self, data):
        self.pieces.append(data)
        
    def get_text(self):
        raw = "".join(self.pieces)
        raw = html.unescape(raw)
        # Normalize carriage returns
        raw = raw.replace('\r\n', '\n').replace('\r', '\n')
        # Collapse 3 or more newlines to 2 newlines (paragraph break)
        raw = re.sub(r'\n{3,}', '\n\n', raw)
        lines = [line.strip() for line in raw.split('\n')]
        # Clean leading/trailing empty lines while keeping paragraph separations
        result = []
        for l in lines:
            if l:
                result.append(l)
            elif result and result[-1] != "":
                result.append("")
        return "\n".join(result).strip()

def clean_html(text):
    if not text:
        return ""
    if '<' not in text or '>' not in text:
        return text
    parser = HTMLToPlainText()
    parser.feed(text)
    return parser.get_text()

print("--- Testing Chapter 18 ---")
ch18 = Chapter.objects.get(id=18)
cleaned_18 = clean_html(ch18.content)
print("Cleaned Ch18 preview:\n" + cleaned_18[:500])
print("Has tags:", '<' in cleaned_18 and '>' in cleaned_18)

print("\n--- Testing Poem 6 (kegeter) ---")
p6 = Poem.objects.get(id=6)
cleaned_p6 = clean_html(p6.content)
print("Original Poem 6:", repr(p6.content))
print("Cleaned Poem 6:\n" + cleaned_p6)

print("\n--- Testing Poem 7 (ግጥም) ---")
p7 = Poem.objects.get(id=7)
cleaned_p7 = clean_html(p7.content)
print("Cleaned Poem 7 preview:\n" + cleaned_p7[:250])
