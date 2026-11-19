import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.contrib.auth.models import User
from newapp.models import Poem, Script, ScriptEpisode, AuthorProfile

tsadiku = User.objects.filter(username='tsadiku_habesha').first()
teklewold = User.objects.filter(username='teklewold_teklealfa').first()
sarah = User.objects.filter(username='sarah_writes').first()

# 1. Real Ethiopian Poems
poems_data = [
    {
        'title': 'እሳት ወይ አበባ',
        'author': tsadiku,
        'content': """በሰው ልጅ ሕይወት ውስጥ፣
እሳት አለ አበባ፣
ከአመድ የሚወለድ፣
ከእንባ የሚገባ።

የነገውን ብርሃን፣
በልብህ እሰረው፣
ጽናቱን ሳትለቅ፣
መንገዱን ቀጥለው።""",
        'views': 420,
    },
    {
        'title': 'የብዕር እንባ',
        'author': teklewold,
        'content': """ብዕሬ ስታለቅስ፣ ወረቀት ሲርስ፣
የውስጤን ሰቀቀን፣ ማን ይሆን የሚደርስ?
ቃላት ተሰባስበው፣ ቅኔን ሲቀኙ፣
የልቤን ምስጢራት፣ ባንድ ላይ አገኙ።

በዝምታ መሀል፣ ጩኸት ይደመጣል፣
የነፍሴ ናፍቆትም፣ ከሰማይ ይደርሳል።""",
        'views': 385,
    },
    {
        'title': 'የክረምት ዝናብ',
        'author': tsadiku,
        'content': """ዝናቡ ሲያወርድ፣ በጣሪያው ላይ ድምፁ፣
ያለፈው ትዝታ፣ መጣ ከማህደሩ።
ጭጋጉ ሲሸፍን፣ የተራራውን ጫፍ፣
ፍቅርህ በልቤ ውስጥ፣ አበበ እንደ ጽጌረዳ ቅጠል።""",
        'views': 510,
    },
    {
        'title': 'አዲስ ቀን',
        'author': sarah,
        'content': """ፀሐይ ስትወጣ፣ ከደመና ጀርባ፣
አዲስ ተስፋ ይዞ፣ ልባችን ገባ።
ትናንት የነበረው፣ ሀዘን ተረስቷል፣
የሕይወት ጉዞም፣ በደስታ ቀጥሏል።""",
        'views': 230,
    }
]

for p in poems_data:
    obj, created = Poem.objects.get_or_create(
        title=p['title'],
        defaults={
            'author': p['author'],
            'content': p['content'],
            'status': 'PUBLISHED',
            'views': p['views'],
        }
    )
    if not created:
        obj.author = p['author']
        obj.content = p['content']
        obj.status = 'PUBLISHED'
        obj.views = p['views']
        obj.save()
    print(f"Poem '{obj.title}' saved with ID {obj.id}")

# 2. Real Ethiopian Scripts
scripts_data = [
    {
        'title': 'የቀለበት መንገድ (Ring Road)',
        'author': tsadiku,
        'genre': 'Drama',
        'script_format': 'FEATURE_FILM',
        'description': 'A gripping Addis Ababa drama following a night taxi driver who stumbles into an underground mystery during the torrential rainy season.',
        'content': """INT. TAXI - NIGHT

Rain hammers against the cracked windshield of a vintage blue-and-white Lada. A neon sign outside blinks through the deluge: "BOLE MEDHANIALEM".

YONAS (30s), worn out with sharp, observant eyes, wipes the fogged-up glass with a frayed rag.

In the rearview mirror, he catches sight of THE PASSENGER (50s), clutching a leather briefcase to his chest.

YONAS
ወዴት ነው የሚሄዱት ጋሼ? ወደ ቦሌ ወይስ ወደ መገናኛ?

PASSENGER
(voice trembling)
መገናኛን እለፈው... ቀለበት መንገዱን ይዘህ ወደ ቃሊቲ አዙር።

YONAS
ዝናቡ እየበረታ ነው። መንገዱ ሊዘጋ ይችላል።

PASSENGER
የፈለገውን ያህል እከፍልሃለሁ። ብቻ በፍጥነት ንዳ። ማንም እንዳይከተለን።

Yonas glances at the side mirror. Headlights of a black pickup truck flicker behind them in the storm.""",
        'views': 640,
    },
    {
        'title': 'የከተማው ጭስ (City Fog)',
        'author': teklewold,
        'genre': 'Mystery',
        'script_format': 'EPISODIC',
        'description': 'An Addis Ababa detective uncovers an interconnected conspiracy stretching from historical Piazza alleyways to high-rise embassies.',
        'content': """EXT. PIAZZA - EARLY MORNING

Dense fog rolls down the historical cobblestones of Churchill Avenue. The early morning church bells of St. George chime in the distance.

DETECTIVE DANIEL (40s), collar turned up against the cold, steps out of an old café holding a steaming macchiato.

ASSISTANT SARA (20s) rushes toward him, holding a forensic folder.

SARA
መርማሪ ዳንኤል! በክረምት ወንዝ ዳር አዲስ ፍንጭ ተገኝቷል።

DANIEL
(takes a sip)
የተተወው መኪና ባለቤት ታወቀ?

SARA
አዎ። ስሙ በክረምት ውድድር ተሳታፊዎች ዝርዝር ውስጥ ነበር።""",
        'views': 580,
    },
    {
        'title': 'የፍቅር ቃል',
        'author': sarah,
        'genre': 'Romance',
        'script_format': 'FEATURE_FILM',
        'description': 'A heartwarming romantic screenplay set across university campuses and historic coffee houses in Addis Ababa.',
        'content': """INT. TOMOCA COFFEE - AFTERNOON

The rich aroma of dark roasted Ethiopian coffee fills the narrow, vibrant café. The vintage espresso machine HISSES with steam.

HELEN (20s), holding an architecture sketchbook, sits at the corner wooden counter.

MICHAEL (20s), wearing a damp rain jacket, rushes in to escape the afternoon shower and stops dead in his tracks.

MICHAEL
ይቅርታ... እዚህ መቀመጥ እችላለሁ?

Helen looks up from her drawing. Her eyes meet his.

HELEN
(softly)
አዎ... ክፍት ነው።""",
        'views': 410,
    }
]

for s in scripts_data:
    obj, created = Script.objects.get_or_create(
        title=s['title'],
        defaults={
            'author': s['author'],
            'genre': s['genre'],
            'script_format': s['script_format'],
            'description': s['description'],
            'content': s['content'],
            'status': 'PUBLISHED',
            'views': s['views'],
        }
    )
    if not created:
        obj.author = s['author']
        obj.genre = s['genre']
        obj.script_format = s['script_format']
        obj.description = s['description']
        obj.content = s['content']
        obj.status = 'PUBLISHED'
        obj.views = s['views']
        obj.save()

    print(f"Script '{obj.title}' saved with ID {obj.id}")

    # Add episodes if EPISODIC
    if obj.script_format == 'EPISODIC':
        ep1, _ = ScriptEpisode.objects.get_or_create(
            script=obj,
            order=1,
            defaults={
                'title': 'ክፍል ፩ - ምስጢራዊው ቦርሳ',
                'content': obj.content,
                'status': 'PUBLISHED',
                'views': 350,
            }
        )
        ep2, _ = ScriptEpisode.objects.get_or_create(
            script=obj,
            order=2,
            defaults={
                'title': 'ክፍል ፪ - በጭጋግ ውስጥ',
                'content': """INT. POLICE HEADQUARTERS - DAY

Rain drums against the tall arched windows. On the whiteboard, photographs of the suspects are pinned with red string connecting them.

DANIEL
እውነቱ ያለው እዚህ አይደለም። ፋይሉን ያቃጠለው ሰው አሁንም በከተማው ውስጥ አለ።""",
                'status': 'PUBLISHED',
                'views': 290,
            }
        )
        print(f"  Episodes created for '{obj.title}'")

print("All poems and scripts seeded successfully!")
