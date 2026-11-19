import os, sys, re, html, json
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from newapp.models import Script

class ScriptHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines = []
        self.current_tag = None
        self.current_class = ""
        self.buffer = []
        
    def handle_starttag(self, tag, attrs):
        attr_dict = dict(attrs)
        classes = attr_dict.get('class', '')
        # Flush previous buffer if new block tag
        if tag in ('div', 'p'):
            self._flush()
            self.current_tag = tag
            self.current_class = classes
            
    def handle_endtag(self, tag):
        if tag in ('div', 'p'):
            self._flush()
            self.current_tag = None
            self.current_class = ""
            
    def handle_data(self, data):
        self.buffer.append(data)
        
    def _flush(self):
        text = "".join(self.buffer).strip()
        self.buffer = []
        if not text:
            return
            
        c = self.current_class
        line_type = "action"
        if "script-scene" in c:
            line_type = "scene"
        elif "script-character" in c:
            line_type = "character"
        elif "script-dialogue" in c:
            line_type = "dialogue"
        elif "script-parenthetical" in c:
            line_type = "parenthetical"
        elif "script-transition" in c:
            line_type = "transition"
        elif "script-center" in c:
            if text.startswith("INT.") or text.startswith("EXT."):
                line_type = "scene"
            else:
                line_type = "action"
        elif "script-left" in c:
            if text.startswith("INT.") or text.startswith("EXT."):
                line_type = "scene"
            else:
                line_type = "action"
        else:
            if text.startswith("INT.") or text.startswith("EXT."):
                line_type = "scene"
                
        self.lines.append({"type": line_type, "text": text})

def parse_script_html(html_text):
    if not html_text:
        return []
    parser = ScriptHTMLParser()
    parser.feed(html_text)
    parser._flush()
    return parser.lines

print("--- Testing Script 16 (አዝማች) ---")
sc16 = Script.objects.get(id=16)
lines16 = parse_script_html(sc16.content)
print(f"Total lines parsed: {len(lines16)}")
for l in lines16[:8]:
    print(l)

print("\n--- Testing Script 21 (ውሃና መስታወት) ---")
sc21 = Script.objects.get(id=21)
lines21 = parse_script_html(sc21.content)
print(f"Total lines parsed: {len(lines21)}")
for l in lines21[:6]:
    print(l)
