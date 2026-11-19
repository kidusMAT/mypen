import os, sys, re, html, json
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
        raw = raw.replace('\r\n', '\n').replace('\r', '\n')
        raw = re.sub(r'\n{3,}', '\n\n', raw)
        lines = [line.strip() for line in raw.split('\n')]
        result = []
        for l in lines:
            if l:
                result.append(l)
            elif result and result[-1] != "":
                result.append("")
        return "\n".join(result).strip()

def clean_chapter_text(text):
    if not text or '<' not in text or '>' not in text:
        return text or ""
    parser = HTMLToPlainText()
    parser.feed(text)
    return parser.get_text()

def clean_poem_text(text):
    if not text or '<' not in text or '>' not in text:
        return text or ""
    parser = HTMLToPlainText()
    parser.feed(text)
    return parser.get_text()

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

def clean_script_to_json(text):
    if not text:
        return json.dumps([])
    # If already JSON
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return text
    except:
        pass
        
    if '<' in text and '>' in text:
        parser = ScriptHTMLParser()
        parser.feed(text)
        parser._flush()
        if parser.lines:
            return json.dumps(parser.lines, ensure_ascii=False)
            
    # Plain text fallback: split lines
    lines = []
    for l in text.split('\n'):
        l = l.strip()
        if not l:
            continue
        if l.startswith('INT.') or l.startswith('EXT.'):
            lines.append({"type": "scene", "text": l})
        else:
            lines.append({"type": "action", "text": l})
    return json.dumps(lines, ensure_ascii=False)

print("=== CHECKING ALL CHAPTERS ===")
for ch in Chapter.objects.all():
    c = ch.content or ''
    if '<' in c:
        cleaned = clean_chapter_text(c)
        print(f"Chapter {ch.id} ({ch.title}): was {len(c)} chars -> cleaned {len(cleaned)} chars. Tags remain? {'<' in cleaned and '>' in cleaned}")

print("\n=== CHECKING ALL POEMS ===")
for p in Poem.objects.all():
    c = p.content or ''
    if '<' in c:
        cleaned = clean_poem_text(c)
        print(f"Poem {p.id} ({p.title}): was {len(c)} chars -> cleaned {len(cleaned)} chars. Tags remain? {'<' in cleaned and '>' in cleaned}")

print("\n=== CHECKING ALL SCRIPTS ===")
for sc in Script.objects.all():
    c = sc.content or ''
    if '<' in c:
        cleaned_json = clean_script_to_json(c)
        parsed = json.loads(cleaned_json)
        print(f"Script {sc.id} ({sc.title}): was {len(c)} chars -> parsed {len(parsed)} screenplay lines.")

print("\n=== CHECKING ALL EPISODES ===")
for ep in ScriptEpisode.objects.all():
    c = ep.content or ''
    if '<' in c:
        cleaned_json = clean_script_to_json(c)
        parsed = json.loads(cleaned_json)
        print(f"Episode {ep.id} ({ep.title}): was {len(c)} chars -> parsed {len(parsed)} screenplay lines.")
