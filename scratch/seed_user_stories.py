import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta
from newapp.models import AuthorProfile, Book, Chapter, Contest, ContestParticipant, Script, ScriptEpisode, Poem

def run():
    print("Seeding Tsadiku Habesha and Teklewold Teklealfa stories and contests...")

    # 1. Author 1: Tsadiku Habesha (ጻድቁ ሃበሻ)
    u1, _ = User.objects.get_or_create(username='tsadiku_habesha', defaults={'email': 'tsadiku@mypen.et', 'first_name': 'ጻድቁ', 'last_name': 'ሃበሻ'})
    u1.set_password('mypen123')
    u1.save()
    p1, _ = AuthorProfile.objects.get_or_create(user=u1)
    p1.pen_name = 'ጻድቁ ሃበሻ'
    p1.bio = 'ጸሐፊ እና ደራሲ። ስሜትንና እውነታን በቃላት የሚስል ድምፅ።'
    p1.phone_number = '+251911223344'
    p1.save()

    # 2. Author 2: Teklewold Teklealfa (ተክለወልድ ተክለአልፋ)
    u2, _ = User.objects.get_or_create(username='teklewold_teklealfa', defaults={'email': 'teklewold@mypen.et', 'first_name': 'ተክለወልድ', 'last_name': 'ተክለአልፋ'})
    u2.set_password('mypen123')
    u2.save()
    p2, _ = AuthorProfile.objects.get_or_create(user=u2)
    p2.pen_name = 'ተክለወልድ ተክለአልፋ'
    p2.bio = 'ደራሲ እና ተራኪ። የሰው ልጅ ውስጣዊ ህይወት እና ማህበራዊ ግጭቶች ቃኝ።'
    p2.phone_number = '+251922334455'
    p2.save()

    # 3. Book: ክረምት (Kremet)
    kremet, created = Book.objects.get_or_create(
        title='ክረምት',
        author=u1,
        defaults={
            'genre': 'Mystery',
            'status': 'PUBLISHED',
            'description': 'የህይወት መጋረጃ ሲገለጥ የህይወት ብርሃን ስትደምቅ ሰፊው የህይወት ታሪክ በትንሿ ህንጻ መድረክነት ለታዳሚዎቿ እንዲህ ባለ ድንቅ ሁኔታ ይቀርባል።',
            'views': 106,
            'handpicked': True,
            'read_time': '15 min'
        }
    )
    kremet.genre = 'Mystery'
    kremet.status = 'PUBLISHED'
    kremet.views = 106
    kremet.handpicked = True
    kremet.description = 'የህይወት መጋረጃ ሲገለጥ የህይወት ብርሃን ስትደምቅ ሰፊው የህይወት ታሪክ በትንሿ ህንጻ መድረክነት ለታዳሚዎቿ እንዲህ ባለ ድንቅ ሁኔታ ይቀርባል።'
    kremet.save()

    # Chapters for ክረምት
    ch_kremet = [
        ('ምዕራፍ ፩ - ዝናቡ ሲጀምር', """የህይወት መጋረጃ ሲገለጥ የህይወት ብርሃን ስትደምቅ ሰፊው የህይወት ታሪክ በትንሿ ህንጻ መድረክነት ለታዳሚዎቿ እንዲህ ባለ ድንቅ ሁኔታ ይቀርባል። ዝናቡ ከሰማይ ሲወርድ ድምፁ የከተማዋን ጩኸት ጸጥ አሰኘው።

በመንገዱ ዳር የቆመው ሰው ጃንጥላውን ይዞ ቆሟል። ያየው ነገር ግን ተራ ዝናብ ብቻ አልነበረም፤ የትዝታ ማዕበል እንጂ።

እያንዳንዱ የዝናብ ጠብታ በጣሪያው ላይ ሲያርፍ፣ ልቡ ውስጥ ለረጅም ዓመታት ተቀብሮ የኖረው ሚስጥር ቀስ በቀስ መንቃት ጀመረ።

ምሽቱ እየጨለመ ሲሄድ፣ በቤቱ መስኮት በኩል የሚታየው ብርሃን ብቻ የህይወት ምልክት መስሎ ይታይ ነበር። ወደ ውስጠኛው ክፍል ተራምዶ የጠረጴዛውን መሳቢያ ከፈተ።"""),
        ('ምዕራፍ ፪ - ያልተመለሱ ጥያቄዎች', """በጠረጴዛው መሳቢያ ውስጥ የነበረው አሮጌ ደብዳቤ አቧራ ለብሷል። ጽሁፉ በክረምቱ እርጥበት ምክንያት ትንሽ የደበዘዘ ቢሆንም፣ መልእክቱ አሁንም ግልጽ ነበር።

"እውነቱን የምትፈልግ ከሆነ፣ ዝናቡ ወደሚቆምበት ስፍራ አትሂድ፤ ወደ ምንጩ ተጓዝ።"

ይህ ቃል ምን ማለት እንደሆነ ለማወቅ ብዙ ሌሊቶችን እንቅልፍ አጥቶ አሳልፏል። አሁን ግን ጊዜው ደርሷል።

የቤቱን በር ዘግቶ ወደ ውጭ ወጣ። የከተማዋ ጎዳናዎች በጭጋግ እና በውሃ ተሞልተዋል። ቀጣዩ እርምጃ ወደየት እንደሚወስደው እርግጠኛ ባይሆንም፣ ወደኋላ መመለስ እንደማይችል አውቆታል።"""),
        ('ምዕራፍ ፫ - ድምጾች በጭጋግ ውስጥ', """ከሩቅ የሚሰማው የደወል ድምፅ ከዝናቡ ጋር ተደባልቆ ይመጣል። ሰው አልባ በሆኑት መንገዶች ላይ ፈጣን የእግር ኮቴ ይሰማል።

ማንም ሰው በዚህ ሰዓት ውጭ አይወጣም። ታዲያ ከኋላው የሚከተለው ማን ነው?

ወደ ኋላ ዞር ሲል ግን ጥላ ብቻ ነው ያየው። ልቡ በድንጋጤ ይመታ ጀመር።

የቀድሞ ትዝታዎች እንደ ፊልም በአይኖቹ ፊት ይሽከረከራሉ። የዚያን ቀን ምሽት የተከሰተውን ማንም አያስታውሰውም፣ እሱ ብቻ ካልሆነ በቀር።"""),
        ('ምዕራፍ ፬ - እውነቱ ሲገለጥ', """በአሮጌው ህንጻ ደጃፍ ላይ ሲደርስ በሩ በትንሹ ተከፍቶ ነበር። ውስጡ በጨለማ የተዋጠ ቢሆንም፣ ከውስጥ ደካማ የሻማ ብርሃን ይታያል።

ደረጃዎቹን አንድ በአንድ እየወጣ ወደ ላይኛው ፎቅ አመራ። በየእርምጃው የወለሉ እንጨት ይጮሃል።

በክፍሉ መሃል አንዲት ሴት ቆማለች። ፊቷን ወደ መስኮቱ አዙራ ዝናቡን ትመለከታለች።

"መጥተሃል አይደል?" አለችው ሳትዞር። ድምጿ እንደ ክረምቱ ንፋስ ቀዝቃዛ ነበር። እውነቱ በመጨረሻ ፊት ለፊት ተገለጠ።""")
    ]

    for order, (title, content) in enumerate(ch_kremet, start=1):
        ch, _ = Chapter.objects.get_or_create(book=kremet, order=order, defaults={'title': title, 'content': content, 'status': 'PUBLISHED'})
        ch.title = title
        ch.content = content
        ch.status = 'PUBLISHED'
        ch.views = 25 * order
        ch.save()

    print(f"Book '{kremet.title}' seeded with {kremet.chapters.count()} chapters.")

    # 4. Book: ተባቅተናል (Tebaktenal)
    tebaktenal, created = Book.objects.get_or_create(
        title='ተባቅተናል',
        author=u2,
        defaults={
            'genre': 'Mystery',
            'status': 'PUBLISHED',
            'description': 'ተባቅተናል - ያልተነገረ እውነት እና የተሰወረ ምስጢር በከተማዋ ሰማይ ስር… በሁለት ወዳጆች መካከል የተፈጠረ ያልተጠበቀ ውዝግብ።',
            'views': 156,
            'handpicked': True,
            'read_time': '10 min'
        }
    )
    tebaktenal.genre = 'Mystery'
    tebaktenal.status = 'PUBLISHED'
    tebaktenal.views = 156
    tebaktenal.handpicked = True
    tebaktenal.description = 'ተባቅተናል - ያልተነገረ እውነት እና የተሰወረ ምስጢር በከተማዋ ሰማይ ስር… በሁለት ወዳጆች መካከል የተፈጠረ ያልተጠበቀ ውዝግብ።'
    tebaktenal.save()

    # Chapters for ተባቅተናል
    ch_tebaktenal = [
        ('ምዕራፍ ፩ - ቃል ኪዳኑ ሲሰበር', """ለሁለት አስርት ዓመታት የቆየው የወዳጅነት ማሰሪያ በአንድ ምሽት ይበጠሳል ብሎ ማንም አልገመተም ነበር። እኛ ግን ያኔውኑ ተባቅተናል።

በካፌው ጥግ ተቀምጠው የነበሩት ሁለቱ ሰዎች እርስ በእርስ አይተያዩም። በጠረጴዛው ላይ የተቀመጠው ሰነድ ህይወታቸውን ለዘላለም የሚቀይር ነበር።

"ይህንን ካደረግን በኋላ መመለሻ የለም፣" አለ ተክለወልድ ድምፁን ዝቅ አድርጎ።

መልስ አልነበረም። ውሳኔው ተላልፏል፤ ቀጣዩ ምዕራፍ የሚጀምረው ከዚህ በኋላ ነው።"""),
        ('ምዕራፍ ፪ - የፍጻሜው መጀመሪያ', """ከተማዋ ሌሊቱን ሙሉ ሳትተኛ አደረች። ፖሊሶች፣ ምስክሮች እና የተደበቁ ወገኖች ሁሉም የየራሳቸውን ድርሻ ሲወጡ አደሩ።

የተሰወረው እውነት ቀስ በቀስ ወደ አደባባይ እየወጣ ነበር። እያንዳንዱ ሰው የራሱን ስህተት ለመሸፈን ሲሞክር፣ የበለጠ እየተዘፈቀ ሄደ።

"እኛ እኮ ተባቅተናል!" የሚለው ቃል በክፍሉ ውስጥ አስተጋባ። ከዚያ በኋላ ጸጥታ ነገሰ።""")
    ]

    for order, (title, content) in enumerate(ch_tebaktenal, start=1):
        ch, _ = Chapter.objects.get_or_create(book=tebaktenal, order=order, defaults={'title': title, 'content': content, 'status': 'PUBLISHED'})
        ch.title = title
        ch.content = content
        ch.status = 'PUBLISHED'
        ch.views = 35 * order
        ch.save()

    print(f"Book '{tebaktenal.title}' seeded with {tebaktenal.chapters.count()} chapters.")

    # 5. Contests
    now = timezone.now()
    
    # Active featured contest: ክረምት Fiction Contest
    kremet_contest, _ = Contest.objects.get_or_create(
        title='ክረምት Fiction Contest',
        defaults={
            'description': 'የክረምት ልብወለድ የጽሁፍ ውድድር። በክረምት፣ በዝናብ፣ በትዝታ እና በከተማ ሚስጥራት ዙሪያ የሚያጠነጥኑ አዳዲስ ልብወለዶችን እና ታሪኮችን ይፃፉ። ምርጥ ስራዎች አንባቢዎችን ያሸንፋሉ፣ የ 10,000 ብር ሽልማትም ይሸለማሉ!',
            'start_date': now - timedelta(days=7),
            'end_date': now + timedelta(days=23),
            'prize': '10,000 ETB',
            'status': 'ACTIVE',
            'contest_type': 'BOOK'
        }
    )
    kremet_contest.description = 'የክረምት ልብወለድ የጽሁፍ ውድድር። በክረምት፣ በዝናብ፣ በትዝታ እና በከተማ ሚስጥራት ዙሪያ የሚያጠነጥኑ አዳዲስ ልብወለዶችን እና ታሪኮችን ይፃፉ። ምርጥ ስራዎች አንባቢዎችን ያሸንፋሉ፣ የ 10,000 ብር ሽልማትም ይሸለማሉ!'
    kremet_contest.status = 'ACTIVE'
    kremet_contest.prize = '10,000 ETB'
    kremet_contest.contest_type = 'BOOK'
    kremet_contest.start_date = now - timedelta(days=7)
    kremet_contest.end_date = now + timedelta(days=23)
    kremet_contest.save()

    # Link participant to this contest
    ContestParticipant.objects.get_or_create(
        contest=kremet_contest,
        user=u1,
        defaults={'entry_type': 'BOOK', 'entry_id': kremet.id}
    )
    ContestParticipant.objects.get_or_create(
        contest=kremet_contest,
        user=u2,
        defaults={'entry_type': 'BOOK', 'entry_id': tebaktenal.id}
    )

    # Completed Contest with real past winners
    completed_contest, _ = Contest.objects.get_or_create(
        title='Annual Ethiopian Fiction Championship',
        defaults={
            'description': 'The premier writing competition celebrating original fiction across Ethiopia.',
            'start_date': now - timedelta(days=90),
            'end_date': now - timedelta(days=15),
            'prize': '25,000 ETB',
            'status': 'COMPLETED',
            'contest_type': 'BOOK',
            'winner': u1,
            'winning_entry_id': kremet.id
        }
    )
    completed_contest.status = 'COMPLETED'
    completed_contest.winner = u1
    completed_contest.winning_entry_id = kremet.id
    completed_contest.save()

    print("Contests seeded successfully!")

if __name__ == '__main__':
    run()
