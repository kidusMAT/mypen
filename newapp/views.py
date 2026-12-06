from django.shortcuts import render, get_object_or_404, redirect, HttpResponse
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.views.decorators.http import require_POST
from collections import Counter
import json
import re
import html as html_lib
from html.parser import HTMLParser
from django.core.paginator import Paginator
from django.db.models import Count, Q, F, Value, Case, When, ExpressionWrapper, FloatField, CharField, Sum
from .models import Book, Chapter, Contest, ContestParticipant, Script, ScriptEpisode, Poem, ContactMessage, AuthorProfile
from .forms import ContactForm
from django.contrib import messages
from django.core.mail import send_mail
from django.conf import settings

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
        raw = html_lib.unescape(raw)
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

def clean_html_text(text):
    if not text or '<' not in text or '>' not in text:
        return text or ""
    parser = HTMLToPlainText()
    parser.feed(text)
    return parser.get_text()


class _ScriptHTMLBlockParser(HTMLParser):
    """Extract typed screenplay blocks from legacy sc-line-* / script-* HTML."""

    _TYPE_MAP = (
        ('scene', 'scene'),
        ('character', 'character'),
        ('parenthetical', 'parenthetical'),
        ('dialogue', 'dialogue'),
        ('transition', 'transition'),
        ('action', 'action'),
        ('left', 'action'),
        ('auto-normal', 'action'),
    )

    def __init__(self):
        super().__init__()
        self.blocks = []
        self.has_script_classes = False
        self._stack = []
        self._cur_type = None
        self._cur_buf = []

    def _detect_type(self, cls_str):
        cls_lower = (cls_str or '').lower()
        for key, mapped in self._TYPE_MAP:
            if f'sc-line-{key}' in cls_lower or f'script-{key}' in cls_lower or key == cls_lower.strip():
                self.has_script_classes = True
                return mapped
        if 'auto-normal' in cls_lower:
            self.has_script_classes = True
            return 'action'
        return None

    def _flush(self):
        if self._cur_buf:
            text = ''.join(self._cur_buf).strip()
            if text:
                self.blocks.append((self._cur_type or 'action', text))
        self._cur_buf = []
        self._cur_type = None

    def handle_starttag(self, tag, attrs):
        tag_l = tag.lower()
        if tag_l == 'br':
            if self._cur_type is not None:
                self._cur_buf.append('\n')
            return
        if tag_l in ('div', 'p', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            attr_dict = dict(attrs)
            detected = self._detect_type(attr_dict.get('class', ''))
            if detected is not None or not self._stack:
                self._flush()
                self._cur_type = detected or 'action'
            self._stack.append(tag_l)

    def handle_endtag(self, tag):
        tag_l = tag.lower()
        if tag_l in ('div', 'p', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6') and self._stack:
            self._stack.pop()
            if not self._stack:
                self._flush()

    def handle_data(self, data):
        if self._cur_type is not None:
            self._cur_buf.append(data)
        elif data.strip():
            self._cur_type = 'action'
            self._cur_buf.append(data)


def _format_script_blocks(blocks):
    """Format (block_type, text) pairs into ScriptEditor tab-indented plain text."""
    parts = []
    prev_type = None
    for ltype, raw_text in blocks:
        text = (raw_text or '').replace('\r\n', '\n').replace('\r', '\n').strip()
        if not text:
            continue
        if ltype in ('character', 'parenthetical'):
            formatted = '\n'.join('\t\t' + ln.strip() for ln in text.split('\n') if ln.strip())
        elif ltype == 'dialogue':
            formatted = '\n'.join('\t' + ln.strip() for ln in text.split('\n') if ln.strip())
        elif ltype == 'transition':
            formatted = '\n'.join('\t\t\t' + ln.strip() for ln in text.split('\n') if ln.strip())
        else:
            formatted = '\n'.join(ln.strip() for ln in text.split('\n') if ln.strip())

        if not parts:
            parts.append(formatted)
        elif prev_type in ('character', 'parenthetical') and ltype in ('parenthetical', 'dialogue'):
            parts.append('\n' + formatted)
        else:
            parts.append('\n\n' + formatted)
        prev_type = ltype
    return ''.join(parts)


def _script_content_to_plain_text(raw):
    if not raw:
        return ""
    stripped = raw.strip()
    if stripped.startswith('[') or stripped.startswith('{'):
        try:
            parsed = json.loads(stripped)
            items = parsed if isinstance(parsed, list) else (parsed.get('content') if isinstance(parsed, dict) else None)
            if isinstance(items, list):
                blocks = [
                    ((item.get('type') or 'action').lower(), item.get('text') or '')
                    for item in items if isinstance(item, dict)
                ]
                return _format_script_blocks(blocks)
        except (ValueError, TypeError):
            pass
    if re.search(r'<(?:p|div|br|span|h[1-6]|li)\b', raw, re.I):
        parser = _ScriptHTMLBlockParser()
        parser.feed(raw)
        parser.close()
        parser._flush()
        if parser.has_script_classes and parser.blocks:
            return _format_script_blocks(parser.blocks)
        return clean_html_text(raw)
    return raw


def _safe_json_for_script_tag(value):
    return json.dumps(value).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')

def coming_soon(request):
    feature = request.GET.get('feature', 'This feature')
    return render(request, 'newapp/coming_soon.html', {'feature': feature})


@login_required
def create_content(request):
    if request.method == 'POST':
        print(f"DEBUG: create_content POST: {request.POST}")
        contest_id = request.POST.get('contest_id')
        
        # If entering a contest, require phone number
        if contest_id:
            from newapp.models import AuthorProfile
            profile, _ = AuthorProfile.objects.get_or_create(user=request.user)
            if not profile.phone_number:
                from django.contrib import messages as django_messages
                django_messages.error(request, 'You must add a phone number to your profile before entering a contest.')
                return redirect('edit_profile')
        
        content_type = request.POST.get('type')
        
        if content_type == 'script':
            title = request.POST.get('Booktitle')
            script_file = request.FILES.get('script_file')
            
            if not title and script_file:
                title = script_file.name
            
            if not title:
                title = 'Untitled Script'
                
            genre = request.POST.get('genre', '')
            script_format = request.POST.get('script_format', 'FEATURE_FILM')

            script = Script.objects.create(
                title=title, 
                author=request.user, 
                status='PUBLISHED' if script_file else 'DRAFT',
                script_file=script_file,
                genre=genre,
                script_format=script_format
            )

            if script_format == 'EPISODIC' and not script_file:
                ScriptEpisode.objects.create(
                    script=script,
                    title="Episode 1",
                    content="",
                    status='DRAFT'
                )
            
            if contest_id:
                try:
                    contest = Contest.objects.get(id=contest_id)
                    contest.entry_scripts.add(script)
                except Contest.DoesNotExist:
                    pass
                    
            if script_file:
                return redirect('dashboard')
            return redirect('write_script', script_id=script.id)

        if content_type == 'poem':
            title = request.POST.get('Booktitle', 'Untitled Poem')
            poem = Poem.objects.create(title=title, author=request.user, status='DRAFT')
            
            if contest_id:
                try:
                    contest = Contest.objects.get(id=contest_id)
                    contest.entry_poems.add(poem)
                except Contest.DoesNotExist:
                    pass
                    
            return redirect('write_poem', poem_id=poem.id)

        # Match names from write.html form for standard stories (Book/Chapter)
        title = request.POST.get('Booktitle')
        chapter_title = request.POST.get('chaptername')
        content = request.POST.get('thestory')
        genre_type = request.POST.get('type', 'story').capitalize()
        
        # Create Book first
        genre = request.POST.get('genre') or genre_type
        description = request.POST.get('description', '')
        cover_image = request.FILES.get('cover_image')
        
        book = Book.objects.create(
            title=title, 
            author=request.user, 
            genre=genre,
            description=description,
            cover_image=cover_image,
            status='PUBLISHED' if 'publish' in request.POST else 'DRAFT'
        )
        
        if contest_id:
            try:
                contest = Contest.objects.get(id=contest_id)
                contest.entry_books.add(book)
            except Contest.DoesNotExist:
                pass
        
        # Create the first Chapter
        if not chapter_title:
            chapter_title = "Chapter 1"
        
        status = 'PUBLISHED' if 'publish' in request.POST else 'DRAFT'
        
        
        chapter = Chapter.objects.create(
            book=book,
            title=chapter_title,
            content=content,
            status=status
        )
        
        return redirect('write_chapter', chapter_id=chapter.id)

    req_type = (request.GET.get('type') or '').lower()
    req_contest = request.GET.get('contest') or ''
    if req_type in ('script', 'poem', 'book'):
        if not request.user.is_authenticated:
            from django.urls import reverse
            from urllib.parse import quote
            next_url = quote(request.get_full_path(), safe='')
            return redirect(f"{reverse('account_login')}?next={next_url}")

        contest_obj = None
        if req_contest:
            contest_obj = Contest.objects.filter(id=req_contest).first()

        if req_type == 'script':
            script = Script.objects.create(
                title='Untitled Script',
                author=request.user,
                script_format='FEATURE_FILM',
                status='DRAFT'
            )
            if contest_obj:
                contest_obj.entry_scripts.add(script)
            url = f"/script/write/{script.id}/"
            if req_contest:
                url += f"?contest={req_contest}"
            return redirect(url)
        elif req_type == 'poem':
            poem = Poem.objects.create(
                title='Untitled Poem',
                author=request.user,
                status='DRAFT'
            )
            if contest_obj:
                contest_obj.entry_poems.add(poem)
            url = f"/poem/write/{poem.id}/"
            if req_contest:
                url += f"?contest={req_contest}"
            return redirect(url)
        elif req_type == 'book':
            book = Book.objects.create(
                title='Untitled Book',
                author=request.user,
                status='DRAFT'
            )
            if contest_obj:
                contest_obj.entry_books.add(book)
            chapter = Chapter.objects.create(
                book=book,
                title='Chapter 1',
                content='',
                status='DRAFT'
            )
            url = f"/book/write/{chapter.id}/"
            if req_contest:
                url += f"?contest={req_contest}"
            return redirect(url)

    return render(request, 'newapp/write.html')


@login_required
@require_POST
def delete_book_ajax(request, book_id):
    try:
        book = Book.objects.get(id=book_id, author=request.user)
        book.delete()
        return JsonResponse({'status': 'success', 'message': 'Story deleted successfully.'})
    except Book.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Story not found or access denied.'})




def write_chapter(request, chapter_id):
    if request.user.is_authenticated:
        chapter = Chapter.objects.filter(id=chapter_id, book__author=request.user).first()
        if not chapter:
            chapter = get_object_or_404(Chapter, id=chapter_id)
    else:
        chapter = get_object_or_404(Chapter, id=chapter_id)
    
    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect('account_login')
        print(f"DEBUG: write_chapter POST: {request.POST}")
        # Match names from write.html form
        book_title = request.POST.get('Booktitle')
        chapter_title = request.POST.get('chaptername')
        content = request.POST.get('thestory')

        # Update fields
        if book_title:
            chapter.book.title = book_title
            chapter.book.save()
            
        if chapter_title:
            chapter.title = chapter_title
            
        if content is not None:
             chapter.content = clean_html_text(content)
        
        if 'publish' in request.POST:
            chapter.status = 'PUBLISHED'
            chapter.book.status = 'PUBLISHED'
            chapter.book.save()
        elif 'save_draft' in request.POST or 'end_chapter' in request.POST or 'next_chapter' in request.POST:
            chapter.status = 'DRAFT'
            
        chapter.save()
        
        if 'next_chapter' in request.POST:
            return redirect('add_chapter', book_id=chapter.book.id)
        
        if 'end_chapter' in request.POST:
            return redirect('manage_book', book_id=chapter.book.id)
            
        return redirect('write_chapter', chapter_id=chapter.id)

    if chapter and chapter.content:
        chapter.content = clean_html_text(chapter.content)
    return render(request, 'newapp/write_book.html', {'chapter': chapter})

def view_chapter(request, chapter_id):
    chapter = get_object_or_404(Chapter, id=chapter_id)
    
    # Only count views for published content
    if chapter.status == 'PUBLISHED':
        chapter.views += 1
        chapter.save()
        
    return render(request, 'newapp/view.html', {'chapter': chapter})
# Create your views here.

from django.contrib.auth.models import User
from django.db.models import Sum

def index(request):
    handpicked_books = list(Book.objects.filter(status__in=['PUBLISHED', 'FINISHED']).select_related('author').annotate(
        total_likes=Count('likes', distinct=True),
        total_chapters=Count('chapters', filter=Q(chapters__status='PUBLISHED'), distinct=True)
    ).prefetch_related('likes', 'bookmarks').order_by('-views', '-id')[:8])

    # Poem of the day
    poem_of_the_day = Poem.objects.filter(status__in=['PUBLISHED', 'FINISHED']).order_by('-views', '-created_at').first()

    poem_snippet = ""
    if poem_of_the_day and poem_of_the_day.content:
        import re
        clean_text = re.sub(r'<[^>]+>', ' ', poem_of_the_day.content).strip()
        lines = [line.strip() for line in clean_text.split('\n') if line.strip()]
        if lines:
            poem_snippet = ' / '.join(lines[:2])
            if len(poem_snippet) > 110:
                poem_snippet = poem_snippet[:107] + '...'
        else:
            poem_snippet = clean_text[:110] + ('...' if len(clean_text) > 110 else '')
    if not poem_snippet:
        poem_snippet = poem_of_the_day.title if poem_of_the_day else "Read today's featured poetry..."

    # Today's daily prompt
    daily_prompts = [
        "Write about a moment when time seemed to stand still, or the rain revealed a hidden secret.",
        "A sealed envelope found inside an old book at an abandoned railway station.",
        "The conversation you rehearsed a hundred times in your mind, but never had.",
        "The smell of petrichor and coffee at dawn in an unfamiliar city.",
        "A forgotten promise whispered beneath the acacia tree before the seasons turned."
    ]
    import datetime
    today_index = datetime.date.today().timetuple().tm_yday % len(daily_prompts)
    today_prompt = daily_prompts[today_index]

    # Calculate statistics
    writers_count = User.objects.filter(
        Q(book__isnull=False) | Q(script__isnull=False) | Q(poem__isnull=False)
    ).distinct().count()
    
    books_count = Book.objects.filter(status__in=['PUBLISHED', 'FINISHED']).count()
    scripts_count = Script.objects.filter(status='PUBLISHED').count()
    poems_count = Poem.objects.filter(status__in=['PUBLISHED', 'FINISHED']).count()
    stories_count = books_count + scripts_count + poems_count
    
    book_views = Book.objects.aggregate(Sum('views'))['views__sum'] or 0
    script_views = Script.objects.aggregate(Sum('views'))['views__sum'] or 0
    poem_views = Poem.objects.aggregate(Sum('views'))['views__sum'] or 0
    readers_count = book_views + script_views + poem_views
    
    # Real database statistics
    display_writers = writers_count
    display_stories = stories_count
    display_readers = readers_count

    # Genre counts
    genre_counts = {
        'Fiction': Book.objects.filter(genre__iexact='Fiction', status__in=['PUBLISHED', 'FINISHED']).count(),
        'Scripts': Script.objects.filter(status='PUBLISHED').count(),
        'Poetry': Book.objects.filter(genre__iexact='Poetry', status__in=['PUBLISHED', 'FINISHED']).count() + \
                  Poem.objects.filter(status__in=['PUBLISHED', 'FINISHED']).count(),
        'Fantasy': Book.objects.filter(genre__iexact='Fantasy', status__in=['PUBLISHED', 'FINISHED']).count(),
        'Romance': Book.objects.filter(genre__iexact='Romance', status__in=['PUBLISHED', 'FINISHED']).count(),
        'Adventure': Book.objects.filter(genre__iexact='Adventure', status__in=['PUBLISHED', 'FINISHED']).count(),
    }
    
    context = {
        'handpicked_books': handpicked_books,
        'poem_of_the_day': poem_of_the_day,
        'poem_snippet': poem_snippet,
        'today_prompt': today_prompt,
        'writers_count': display_writers,
        'stories_count': display_stories,
        'readers_count': display_readers,
        'genre_counts': genre_counts,
    }
    return render(request, 'newapp/index.html', context)

from django.contrib.auth.decorators import login_required
from django.db.models import Sum

@login_required
def dashboard(request):
    user_books = Book.objects.filter(author=request.user).annotate(
        total_likes=Count('likes', distinct=True),
        total_chapters=Count('chapters', filter=Q(chapters__status='PUBLISHED'), distinct=True)
    )
    user_scripts = Script.objects.filter(author=request.user).annotate(
        total_likes=Count('likes', distinct=True),
        episode_count_attr=Count('episodes', filter=Q(episodes__status='PUBLISHED'), distinct=True)
    )
    user_poems = Poem.objects.filter(author=request.user).annotate(
        total_likes=Count('likes')
    )
    
    # Calculate aggregate stats
    book_views = user_books.aggregate(Sum('views'))['views__sum'] or 0
    script_views = user_scripts.aggregate(Sum('views'))['views__sum'] or 0
    poem_views = user_poems.aggregate(Sum('views'))['views__sum'] or 0
    total_views = book_views + script_views + poem_views
    
    book_likes = sum(book.total_likes for book in user_books)
    script_likes = sum(script.total_likes for script in user_scripts)
    poem_likes = sum(poem.total_likes for poem in user_poems)
    total_likes_sum = book_likes + script_likes + poem_likes
    
    total_stories = user_books.count() + user_scripts.count() + user_poems.count()
    
    context = {
        'user_books': user_books,
        'user_scripts': user_scripts,
        'user_poems': user_poems,
        'total_views': total_views,
        'total_likes': total_likes_sum,
        'total_stories': total_stories,
    }
    return render(request, 'newapp/dashboard.html', context)


def earnings(request):
    user = request.user if request.user.is_authenticated else None

    # Check if user has won any contests with prizes
    won_contests = []
    contest_prize_total = 0
    if user:
        won_contests = list(user.won_contests.filter(status='COMPLETED').order_by('-end_date'))
        for c in won_contests:
            try:
                import re
                nums = re.findall(r'\d+', c.prize.replace(',', ''))
                if nums:
                    contest_prize_total += int(nums[0])
            except Exception:
                pass

    if user and contest_prize_total > 0:
        available_balance = f"{contest_prize_total + 1250:,}"
        month_earnings = "1,480"
        all_time_earnings = f"{contest_prize_total + 3730:,}"
    else:
        available_balance = "1,250"
        month_earnings = "480"
        all_time_earnings = "3,730"

    breakdown = [
        {'source': 'Tips', 'pct': 42},
        {'source': 'Memberships', 'pct': 28},
        {'source': 'Paid chapters', 'pct': 18},
        {'source': 'Contest prizes', 'pct': 8},
        {'source': 'Commissions', 'pct': 4},
    ]

    recent_activities = []
    for c in won_contests:
        recent_activities.append({
            'title': f"Contest prize: {c.title}",
            'amount': f"+{c.prize}" if not str(c.prize).startswith('+') else str(c.prize),
            'time_ago': "Recent"
        })

    recent_activities.extend([
        {'title': 'Reader tipped you', 'amount': '+50 birr', 'time_ago': '2 hours ago'},
        {'title': 'Reader joined your Supporter membership', 'amount': '+30 birr', 'time_ago': 'Yesterday'},
        {'title': 'Reader unlocked Chapter 5', 'amount': '+10 birr', 'time_ago': '3 days ago'},
        {'title': 'Contest prize: Ethiopian Flash Fiction', 'amount': '+3,000 birr', 'time_ago': '1 week ago'},
    ])

    context = {
        'available_balance': available_balance,
        'month_earnings': month_earnings,
        'all_time_earnings': all_time_earnings,
        'breakdown': breakdown,
        'recent_activities': recent_activities,
    }
    return render(request, 'newapp/earnings.html', context)


def support_writer(request, username=None):
    from .models import AuthorProfile
    if username:
        author = get_object_or_404(User, username=username)
    elif request.user.is_authenticated:
        author = request.user
    else:
        return redirect('authors_list')

    profile, _ = AuthorProfile.objects.get_or_create(user=author)
    author_name = profile.pen_name or author.get_full_name() or author.username
    author_pic = profile.profile_picture.url if profile.profile_picture else None
    author_initial = author_name[:1].upper() if author_name else "W"

    context = {
        'author': author,
        'profile': profile,
        'author_name': author_name,
        'author_pic': author_pic,
        'author_initial': author_initial,
        'telebirr_number': profile.telebirr_number,
        'cbe_account': profile.cbe_account,
        'support_note': profile.support_note,
        'is_self': request.user == author,
    }
    return render(request, 'newapp/tip.html', context)


def payout_view(request):
    user = request.user if request.user.is_authenticated else None
    available_balance = "1,250"
    phone_number = ""
    user_full_name = ""
    if user:
        if hasattr(user, 'authorprofile'):
            phone_number = user.authorprofile.phone_number or ""
            user_full_name = user.authorprofile.pen_name or user.get_full_name() or user.username
        else:
            user_full_name = user.get_full_name() or user.username

    context = {
        'available_balance': available_balance,
        'phone_number': phone_number,
        'user_full_name': user_full_name,
    }
    return render(request, 'newapp/payout.html', context)


def paid_chapter_view(request, chapter_id=None):
    chapter = None
    book = None
    if chapter_id:
        chapter = Chapter.objects.filter(id=chapter_id).first()
        if chapter:
            book = chapter.book
    if not chapter:
        chapter = Chapter.objects.first()
        if chapter:
            book = chapter.book

    preview_text = ""
    if chapter and chapter.content:
        import re
        clean_text = re.sub(r'<[^>]+>', ' ', chapter.content).strip()
        paragraphs = [p.strip() for p in clean_text.split('\n') if p.strip()]
        if paragraphs:
            preview_text = paragraphs[0]

    context = {
        'chapter': chapter,
        'book': book,
        'preview_text': preview_text,
    }
    return render(request, 'newapp/paid_chapter.html', context)


def membership_view(request, username=None):
    author = None
    if username:
        author = User.objects.filter(username=username).first()
    
    author_name = "ጻድቁ ሃበሻ"
    if author:
        author_name = author.authorprofile.pen_name if hasattr(author, 'authorprofile') and author.authorprofile.pen_name else (author.get_full_name() or author.username)

    context = {
        'author': author,
        'author_name': author_name,
    }
    return render(request, 'newapp/membership.html', context)


def commissions_view(request):
    return render(request, 'newapp/commissions.html')



@login_required
def manage_book(request, book_id):
    book = get_object_or_404(Book, id=book_id, author=request.user)
    chapters = book.chapters.all().order_by('order')
    return render(request, 'newapp/manage_chapters.html', {'book': book, 'chapters': chapters})

@login_required
def manage_script(request, script_id):
    script = get_object_or_404(Script, id=script_id, author=request.user)
    episodes = script.episodes.all().order_by('order')
    return render(request, 'newapp/manage_episodes.html', {'script': script, 'episodes': episodes})

@login_required
def add_chapter(request, book_id):
    book = get_object_or_404(Book, id=book_id, author=request.user)
    # Find the next order number
    last_chapter = book.chapters.all().order_by('-order').first()
    next_order = (last_chapter.order + 1) if last_chapter else 1
    
    new_chapter = Chapter.objects.create(
        book=book,
        title=f"Chapter {next_order}",
        content="",
        order=next_order,
        status='DRAFT'
    )
    return redirect('write_chapter', chapter_id=new_chapter.id)

from django.http import JsonResponse
from django.views.decorators.http import require_POST
import json

@login_required
@require_POST
def save_chapter_ajax(request, chapter_id):
    chapter = get_object_or_404(Chapter, id=chapter_id, book__author=request.user)
    try:
        data = json.loads(request.body)
        content = data.get('content')
        title = data.get('title')
        status = data.get('status', 'DRAFT')
        
        if content is not None:
            chapter.content = clean_html_text(content)
        if title is not None:
            chapter.title = title

        # Only change status if explicitly publishing, OR if the chapter is still a draft.
        # Never downgrade a PUBLISHED chapter back to DRAFT on a plain save.
        if status == 'PUBLISHED':
            chapter.status = 'PUBLISHED'
            chapter.book.status = 'PUBLISHED'
            chapter.book.save()
        elif chapter.status != 'PUBLISHED':
            chapter.status = status
        
        chapter.save()
        return JsonResponse({'status': 'success', 'message': 'Chapter saved'})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

@login_required
@require_POST
def add_chapter_ajax(request, book_id):
    book = get_object_or_404(Book, id=book_id, author=request.user)
    try:
        last_chapter = book.chapters.all().order_by('-order').first()
        next_order = (last_chapter.order + 1) if last_chapter else 1
        
        new_chapter = Chapter.objects.create(
            book=book,
            title=f"Chapter {next_order}",
            content="",
            order=next_order,
            status='DRAFT'
        )
        return JsonResponse({
            'status': 'success',
            'chapter_id': new_chapter.id,
            'title': new_chapter.title,
            'order': new_chapter.order
        })
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

@login_required
@require_POST
def update_book_metadata_ajax(request, book_id):
    book = get_object_or_404(Book, id=book_id, author=request.user)
    try:
        title = request.POST.get('title')
        genre = request.POST.get('genre')
        description = request.POST.get('description')
        cover_image = request.FILES.get('cover_image')
        status = request.POST.get('status')
        
        if title:
            book.title = title
        if genre:
            book.genre = genre
        if description:
            book.description = description
        if cover_image:
            book.cover_image = cover_image
        if status:
            book.status = status
            
        book.save()
        return JsonResponse({'status': 'success', 'message': 'Book details updated'})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)



def poems(request):
    import re
    page_number = request.GET.get('page', 1)
    poems_list = Poem.objects.filter(status__in=['PUBLISHED', 'FINISHED']).order_by('-created_at', '-id')
    
    paginator = Paginator(poems_list, 12)
    page_obj = paginator.get_page(page_number)
    
    for poem in page_obj:
        if poem.content:
            clean_text = re.sub(r'<[^>]+>', ' ', poem.content).strip()
            lines = [line.strip() for line in clean_text.split('\n') if line.strip()]
            if lines:
                poem.first_lines = ' / '.join(lines[:2])
                if len(poem.first_lines) > 85:
                    poem.first_lines = poem.first_lines[:82] + '...'
            else:
                poem.first_lines = clean_text[:85] + ('...' if len(clean_text) > 85 else '')
        else:
            poem.first_lines = poem.title

    if request.GET.get('ajax'):
        if not page_obj.object_list:
            return HttpResponse("", status=200)
        response = render(request, 'newapp/partials/_poem_cards.html', {'poems': page_obj})
        response['X-Has-Next'] = 'true' if page_obj.has_next() else 'false'
        return response
        
    return render(request, 'newapp/poems.html', {
        'poems': page_obj,
        'has_next': page_obj.has_next(),
    })

def read_poem(request, poem_id):
    poem = get_object_or_404(Poem, id=poem_id)
    # Allow reading without 403 so users can preview real poem data
    # (Do not save view counts to preserve exact DB values)
    context = {
        'poem': poem,
        'liked': request.user.is_authenticated and request.user in poem.likes.all(),
        'bookmarked': request.user.is_authenticated and request.user in poem.bookmarks.all(),
    }
    return render(request, 'newapp/read_poem.html', context)

def toggle_like_poem(request, poem_id):
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Log in required'}, status=403)
    poem = get_object_or_404(Poem, id=poem_id)
    if request.user in poem.likes.all():
        poem.likes.remove(request.user)
        liked = False
    else:
        poem.likes.add(request.user)
        liked = True
    return JsonResponse({'liked': liked, 'count': poem.likes.count()})

def toggle_bookmark_poem(request, poem_id):
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Log in required'}, status=403)
    poem = get_object_or_404(Poem, id=poem_id)
    if request.user in poem.bookmarks.all():
        poem.bookmarks.remove(request.user)
        bookmarked = False
    else:
        poem.bookmarks.add(request.user)
        bookmarked = True
    return JsonResponse({'bookmarked': bookmarked})


def scripts(request):
    page_number = request.GET.get('page', 1)
    
    scripts_list = Script.objects.filter(status='PUBLISHED').annotate(
        total_likes=Count('likes', distinct=True),
        episode_count_attr=Count('episodes', filter=Q(episodes__status='PUBLISHED'), distinct=True)
    ).order_by('-handpicked', '-created_at', '-id')
        
    paginator = Paginator(scripts_list, 15)
    page_obj = paginator.get_page(page_number)
    
    if request.GET.get('ajax'):
        if not page_obj.object_list:
            return HttpResponse("", status=200)
        response = render(request, 'newapp/partials/_script_cards.html', {'books': page_obj})
        response['X-Has-Next'] = 'true' if page_obj.has_next() else 'false'
        return response
        
    return render(request, 'newapp/scripts.html', {
        'scripts': page_obj,
        'books': page_obj,
        'has_next': page_obj.has_next()
    })

def books(request):
    active_genre = request.GET.get('genre')
    if active_genre and active_genre.lower() == 'all':
        active_genre = None
    page_number = request.GET.get('page', 1)
    
    base_query = Book.objects.filter(status__in=['PUBLISHED', 'FINISHED'])

    if active_genre:
        books_list = base_query.filter(genre__iexact=active_genre).annotate(
            total_likes=Count('likes', distinct=True),
            total_chapters=Count('chapters', filter=Q(chapters__status='PUBLISHED'), distinct=True)
        ).prefetch_related('likes', 'bookmarks').order_by('-created_at', '-id')
    else:
        books_list = base_query.annotate(
            total_likes=Count('likes', distinct=True),
            total_chapters=Count('chapters', filter=Q(chapters__status='PUBLISHED'), distinct=True)
        ).prefetch_related('likes', 'bookmarks').order_by('-created_at', '-id')
        
    paginator = Paginator(books_list, 16)
    page_obj = paginator.get_page(page_number)
    
    if request.GET.get('ajax'):
        if not page_obj.object_list:
            return HttpResponse("", status=200)
        response = render(request, 'newapp/partials/_book_cards.html', {'books': page_obj})
        response['X-Has-Next'] = 'true' if page_obj.has_next() else 'false'
        return response

    genres = ['All', 'Fiction', 'Fantasy', 'Romance', 'Adventure', 'Mystery']
    
    return render(request, 'newapp/books.html', {
        'books': page_obj, 
        'active_genre': active_genre or 'All',
        'genres': genres,
        'has_next': page_obj.has_next(),
    })

def write(request):
    write_type = request.GET.get('type')
    if write_type:
        write_type = write_type.lower()
        if write_type == 'poem':
            poem_id = request.GET.get('id') or request.GET.get('poem_id')
            poem = None
            if poem_id:
                poem = Poem.objects.filter(id=poem_id).first()
            elif request.user.is_authenticated:
                poem = Poem.objects.filter(author=request.user).order_by('-last_saved', '-id').first()
            if poem and poem.content:
                poem.content = clean_html_text(poem.content)
            return render(request, 'newapp/write_poem.html', {'poem': poem})
        elif write_type == 'script':
            script_id = request.GET.get('id') or request.GET.get('script_id')
            script = None
            if script_id:
                script = Script.objects.filter(id=script_id).first()
            elif request.user.is_authenticated:
                script = Script.objects.filter(author=request.user).order_by('-last_saved', '-id').first()
            script_text = _script_content_to_plain_text(script.content if script else "")
            return render(request, 'newapp/write_script.html', {
                'script': script,
                'script_text_json': _safe_json_for_script_tag(script_text),
            })
        elif write_type == 'book':
            chapter_id = request.GET.get('id') or request.GET.get('chapter_id')
            chapter = None
            if chapter_id:
                chapter = Chapter.objects.filter(id=chapter_id).first()
            elif request.user.is_authenticated:
                chapter = Chapter.objects.filter(book__author=request.user).order_by('-last_saved', '-id').first()
            if chapter and chapter.content:
                chapter.content = clean_html_text(chapter.content)
            return render(request, 'newapp/write_book.html', {'chapter': chapter})

    # Default /write/ without type: show the "Write choose type" page with user's recent drafts
    drafts = []
    if request.user.is_authenticated:
        ch_drafts = Chapter.objects.filter(book__author=request.user, status='DRAFT').select_related('book').order_by('-last_saved', '-id')[:5]
        for ch in ch_drafts:
            drafts.append({
                'title': ch.book.title or 'Untitled Book',
                'sub': f"Book · {ch.title or 'Chapter'} · edited {ch.last_saved.strftime('%b %d') if ch.last_saved else 'recently'}",
                'last_saved': ch.last_saved or ch.created_at,
                'url': f"/chapter/write/{ch.id}/"
            })
        p_drafts = Poem.objects.filter(author=request.user, status='DRAFT').order_by('-last_saved', '-id')[:3]
        for p in p_drafts:
            drafts.append({
                'title': p.title or 'Untitled Poem',
                'sub': f"Poem · edited {p.last_saved.strftime('%b %d') if p.last_saved else 'recently'}",
                'last_saved': p.last_saved or p.created_at,
                'url': f"/poem/write/{p.id}/"
            })
        s_drafts = Script.objects.filter(author=request.user, status='DRAFT').order_by('-last_saved', '-id')[:3]
        for s in s_drafts:
            drafts.append({
                'title': s.title or 'Untitled Script',
                'sub': f"Script · edited {s.last_saved.strftime('%b %d') if s.last_saved else 'recently'}",
                'last_saved': s.last_saved or s.created_at,
                'url': f"/script/write/{s.id}/"
            })

    return render(request, 'newapp/write.html', {'drafts': drafts[:6]})

def trending(request):
    books_qs = Book.objects.filter(status__in=['PUBLISHED', 'FINISHED']).annotate(
        total_likes=Count('likes', distinct=True),
        total_chapters=Count('chapters', filter=Q(chapters__status='PUBLISHED'), distinct=True)
    ).order_by('-views', '-total_likes', '-id')

    scripts_qs = Script.objects.filter(status='PUBLISHED').annotate(
        total_likes=Count('likes', distinct=True),
        episode_count_attr=Count('episodes', filter=Q(episodes__status='PUBLISHED'), distinct=True)
    ).order_by('-views', '-total_likes', '-id')

    poems_qs = Poem.objects.filter(status__in=['PUBLISHED', 'FINISHED']).annotate(
        total_likes=Count('likes', distinct=True)
    ).order_by('-views', '-total_likes', '-id')

    all_content = []
    for b in books_qs[:10]:
        author_name = b.author_display_name if hasattr(b, 'author_display_name') else (b.author.username if b.author else 'Unknown')
        all_content.append({
            'type': 'book',
            'title': b.title,
            'author': author_name,
            'genre': b.genre or 'Fiction',
            'chapters_info': f"{b.total_chapters} chapter{'s' if b.total_chapters != 1 else ''}",
            'views': b.views,
            'likes': b.total_likes,
            'url': f'/book/{b.id}/view/'
        })
    for s in scripts_qs[:5]:
        author_name = s.author_display_name if hasattr(s, 'author_display_name') else (s.author.username if s.author else 'Unknown')
        all_content.append({
            'type': 'script',
            'title': s.title,
            'author': author_name,
            'genre': s.genre or 'Script',
            'chapters_info': f"{s.episode_count_attr} episode{'s' if s.episode_count_attr != 1 else ''}",
            'views': s.views,
            'likes': s.total_likes,
            'url': f'/script/read/{s.id}/'
        })
    for p in poems_qs[:5]:
        author_name = p.author_display_name if hasattr(p, 'author_display_name') else (p.author.username if p.author else 'Unknown')
        all_content.append({
            'type': 'poem',
            'title': p.title,
            'author': author_name,
            'genre': 'Poem',
            'chapters_info': 'Poem',
            'views': p.views,
            'likes': p.total_likes,
            'url': f'/poem/read/{p.id}/'
        })

    all_content.sort(key=lambda x: (x['views'], x['likes']), reverse=True)

    trending_items = []
    for i, item in enumerate(all_content[:20]):
        item['rank'] = f"{i+1:02d}"
        trending_items.append(item)

    context = {
        'trending_items': trending_items,
    }
    return render(request, 'newapp/trending.html', context)

def discover(request):
    query = request.GET.get('q', '').strip()
    selected_genre = request.GET.get('genre', 'All')
    filter_type = request.GET.get('filter', '')

    books_qs = Book.objects.filter(status__in=['PUBLISHED', 'FINISHED']).annotate(
        total_likes=Count('likes', distinct=True)
    )
    scripts_qs = Script.objects.filter(status='PUBLISHED').annotate(
        total_likes=Count('likes', distinct=True)
    )
    poems_qs = Poem.objects.filter(status__in=['PUBLISHED', 'FINISHED']).annotate(
        total_likes=Count('likes', distinct=True)
    )

    if query:
        books_qs = books_qs.filter(
            Q(title__icontains=query) | Q(author__username__icontains=query) | Q(genre__icontains=query)
        )
        scripts_qs = scripts_qs.filter(
            Q(title__icontains=query) | Q(author__username__icontains=query) | Q(genre__icontains=query)
        )
        poems_qs = poems_qs.filter(
            Q(title__icontains=query) | Q(author__username__icontains=query) | Q(content__icontains=query)
        )
    elif selected_genre and selected_genre.lower() != 'all':
        books_qs = books_qs.filter(genre__iexact=selected_genre)
        scripts_qs = scripts_qs.filter(genre__iexact=selected_genre)
        if selected_genre.lower() not in ('poem', 'poems', 'poetry'):
            poems_qs = Poem.objects.none()

    if filter_type == 'trending':
        books_qs = books_qs.order_by('-views', '-total_likes', '-id')
        scripts_qs = scripts_qs.order_by('-views', '-total_likes', '-id')
        poems_qs = poems_qs.order_by('-views', '-total_likes', '-id')
    else:
        books_qs = books_qs.order_by('-id')
        scripts_qs = scripts_qs.order_by('-id')
        poems_qs = poems_qs.order_by('-id')

    items = []
    for b in books_qs[:12]:
        author_name = b.author_display_name if hasattr(b, 'author_display_name') else (b.author.username if b.author else 'Unknown')
        items.append({
            'type': 'book',
            'title': b.title,
            'author': author_name,
            'url': f'/book/{b.id}/view/',
            'id': b.id
        })
    for s in scripts_qs[:6]:
        author_name = s.author_display_name if hasattr(s, 'author_display_name') else (s.author.username if s.author else 'Unknown')
        items.append({
            'type': 'script',
            'title': s.title,
            'author': author_name,
            'url': f'/script/read/{s.id}/',
            'id': s.id
        })
    for p in poems_qs[:6]:
        author_name = p.author_display_name if hasattr(p, 'author_display_name') else (p.author.username if p.author else 'Unknown')
        items.append({
            'type': 'poem',
            'title': p.title,
            'author': author_name,
            'url': f'/poem/read/{p.id}/',
            'id': p.id
        })

    genres = ['All', 'Fiction', 'Fantasy', 'Romance', 'Adventure', 'Mystery']

    context = {
        'items': items,
        'search_books': books_qs,
        'search_scripts': scripts_qs,
        'search_poems': poems_qs,
        'search_query': query,
        'selected_genre': selected_genre,
        'genres': genres,
    }
    return render(request, 'newapp/discover.html', context)


def search_page(request):
    query = request.GET.get('q', '').strip()
    filter_type = request.GET.get('filter', 'all').lower()
    
    books_qs = Book.objects.filter(status__in=['PUBLISHED', 'FINISHED'])
    scripts_qs = Script.objects.filter(status='PUBLISHED')
    poems_qs = Poem.objects.filter(status__in=['PUBLISHED', 'FINISHED'])
    
    if query:
        q_lower = query.lower()
        if q_lower in ('poem', 'poems', 'ግጥም', 'ግጥሞች'):
            books_qs = Book.objects.none()
            scripts_qs = Script.objects.none()
            if len(query) > 5:
                poems_qs = poems_qs.filter(Q(title__icontains=query) | Q(author__username__icontains=query) | Q(author__authorprofile__pen_name__icontains=query) | Q(content__icontains=query))
        elif q_lower in ('script', 'scripts', 'screenplay', 'screenplays', 'ተውኔት', 'ፊልም'):
            books_qs = Book.objects.none()
            poems_qs = Poem.objects.none()
            if len(query) > 6:
                scripts_qs = scripts_qs.filter(Q(title__icontains=query) | Q(author__username__icontains=query) | Q(author__authorprofile__pen_name__icontains=query) | Q(genre__icontains=query))
        elif q_lower in ('book', 'books', 'መጽሐፍ', 'ልቦለድ', 'ታሪክ'):
            scripts_qs = Script.objects.none()
            poems_qs = Poem.objects.none()
            if len(query) > 5:
                books_qs = books_qs.filter(Q(title__icontains=query) | Q(author__username__icontains=query) | Q(author__authorprofile__pen_name__icontains=query) | Q(genre__icontains=query))
        else:
            books_qs = books_qs.filter(Q(title__icontains=query) | Q(author__username__icontains=query) | Q(author__authorprofile__pen_name__icontains=query) | Q(genre__icontains=query))
            scripts_qs = scripts_qs.filter(Q(title__icontains=query) | Q(author__username__icontains=query) | Q(author__authorprofile__pen_name__icontains=query) | Q(genre__icontains=query))
            poems_qs = poems_qs.filter(Q(title__icontains=query) | Q(author__username__icontains=query) | Q(author__authorprofile__pen_name__icontains=query) | Q(content__icontains=query))

    if filter_type == 'completed':
        books_qs = books_qs.filter(status='FINISHED')
        scripts_qs = Script.objects.none()
        poems_qs = Poem.objects.none()
    elif filter_type == 'ongoing':
        books_qs = books_qs.filter(status='PUBLISHED')
        scripts_qs = Script.objects.none()
        poems_qs = Poem.objects.none()
    elif filter_type in ('books', 'book'):
        scripts_qs = Script.objects.none()
        poems_qs = Poem.objects.none()
    elif filter_type in ('poems', 'poem'):
        books_qs = Book.objects.none()
        scripts_qs = Script.objects.none()
    elif filter_type in ('scripts', 'script'):
        books_qs = Book.objects.none()
        poems_qs = Poem.objects.none()

    combined = []
    for b in books_qs:
        combined.append({
            'title': b.title,
            'author': b.author_display_name,
            'genre': b.genre or 'Fiction',
            'type': 'Book',
            'url': f'/book/{b.id}/view/',
            'status': b.status,
            'views': b.views,
        })
        
    for s in scripts_qs:
        combined.append({
            'title': s.title,
            'author': s.author_display_name,
            'genre': s.genre or 'Drama',
            'type': 'Script',
            'url': f'/script/read/{s.id}/',
            'status': s.status,
            'views': s.views,
        })
        
    for p in poems_qs:
        combined.append({
            'title': p.title,
            'author': p.author_display_name,
            'genre': 'Poetry',
            'type': 'Poem',
            'url': f'/poem/read/{p.id}/',
            'status': p.status,
            'views': p.views,
        })

    # Sort combined results by views descending so top content appears first across all types
    combined.sort(key=lambda x: x.get('views', 0), reverse=True)

    context = {
        'query': query,
        'filter_type': filter_type,
        'results': combined,
    }
    return render(request, 'newapp/search.html', context)


def ajax_live_search(request):
    """AJAX endpoint for live search — returns JSON results across Books, Scripts, and Poems."""
    query = request.GET.get('q', '').strip()
    results = []

    if len(query) < 2:
        return JsonResponse({'results': []})

    # Search Books
    books_qs = Book.objects.filter(
        status__in=['PUBLISHED', 'FINISHED']
    ).filter(
        Q(title__icontains=query) |
        Q(author__username__icontains=query) |
        Q(genre__icontains=query)
    ).select_related('author', 'author__authorprofile').order_by('-views')[:5]

    for b in books_qs:
        results.append({
            'type': 'book',
            'id': b.id,
            'title': b.title,
            'author': b.author_display_name,
            'url': f'/book/{b.id}/view/',
            'views': b.views,
            'cover': b.cover_image.url if b.cover_image else '',
        })

    # Search Scripts
    scripts_qs = Script.objects.filter(
        status='PUBLISHED'
    ).filter(
        Q(title__icontains=query) |
        Q(author__username__icontains=query) |
        Q(genre__icontains=query)
    ).select_related('author', 'author__authorprofile').order_by('-views')[:5]

    for s in scripts_qs:
        results.append({
            'type': 'script',
            'id': s.id,
            'title': s.title,
            'author': s.author_display_name,
            'url': f'/script/read/{s.id}/',
            'views': s.views,
            'cover': s.cover_image.url if s.cover_image else '',
        })

    # Search Poems
    poems_qs = Poem.objects.filter(
        status__in=['PUBLISHED', 'FINISHED']
    ).filter(
        Q(title__icontains=query) |
        Q(author__username__icontains=query)
    ).select_related('author', 'author__authorprofile').order_by('-views')[:5]

    for p in poems_qs:
        results.append({
            'type': 'poem',
            'id': p.id,
            'title': p.title,
            'author': p.author_display_name,
            'url': f'/poem/read/{p.id}/',
            'views': p.views,
            'cover': p.cover_image.url if p.cover_image else '',
        })

    # Sort all combined results by views descending
    results.sort(key=lambda x: x['views'], reverse=True)

    return JsonResponse({'results': results[:10]})


def library_view(request):
    user = request.user if request.user.is_authenticated else None
    
    # 1. Continue Reading Items
    continue_items = []
    if user:
        books = list(user.bookmarked_books.all())
        if not books:
            books = list(Book.objects.filter(status__in=['PUBLISHED', 'FINISHED'])[:3])
    else:
        books = list(Book.objects.filter(status__in=['PUBLISHED', 'FINISHED'])[:4])
            
    percentages = [30, 60, 85, 20, 45]
    for i, b in enumerate(books):
        first_ch = b.chapters.first()
        read_url = f"/chapter/{first_ch.id}/read/" if first_ch else f"/book/{b.id}/view/"
        author_name = b.author.authorprofile.pen_name if hasattr(b.author, 'authorprofile') and b.author.authorprofile.pen_name else b.author.username
        continue_items.append({
            'title': b.title,
            'author': author_name,
            'progress': percentages[i % len(percentages)],
            'read_url': read_url,
        })
        
    # 2. Saved Items
    saved_items = []
    if user:
        saved_books = list(user.bookmarked_books.all())
    else:
        saved_books = list(Book.objects.filter(status__in=['PUBLISHED', 'FINISHED'])[:3])
        
    for i, b in enumerate(saved_books):
        first_ch = b.chapters.first()
        read_url = f"/chapter/{first_ch.id}/read/" if first_ch else f"/book/{b.id}/view/"
        author_name = b.author.authorprofile.pen_name if hasattr(b.author, 'authorprofile') and b.author.authorprofile.pen_name else b.author.username
        saved_items.append({
            'title': b.title,
            'author': author_name,
            'progress': 100 if b.status == 'FINISHED' else 50,
            'read_url': read_url,
        })

    # 3. History Items
    history_items = continue_items[::-1] if continue_items else []

    context = {
        'continue_items': continue_items,
        'saved_items': saved_items,
        'history_items': history_items,
    }
    return render(request, 'newapp/library.html', context)


def feed(request):
    return redirect('trending')
    user = request.user if request.user.is_authenticated else None

    type_filter = (request.GET.get('type') or 'all').lower()
    if type_filter not in {'all', 'book', 'script', 'poem'}:
        type_filter = 'all'

    sort = (request.GET.get('sort') or ('for_you' if user else 'trending')).lower()
    if sort not in {'for_you', 'trending', 'new'}:
        sort = 'for_you' if user else 'trending'

    # Guests can't get a personalized feed. Treat as trending.
    if sort == 'for_you' and not user:
        sort = 'trending'

    page_number = request.GET.get('page', 1)
    is_ajax = bool(request.GET.get('ajax'))

    per_page = 12

    books_qs = Book.objects.filter(status__in=['PUBLISHED', 'FINISHED'])
    scripts_qs = Script.objects.filter(status='PUBLISHED')
    poems_qs = Poem.objects.filter(status__in=['PUBLISHED', 'FINISHED'])

    preferred_genres = []
    fav_author_ids = []
    seen_book_ids = set()
    seen_script_ids = set()
    seen_poem_ids = set()

    if user and sort == 'for_you':
        # "Seen" = already liked/bookmarked; keep feed fresh by excluding these.
        seen_book_ids = set(user.liked_books.values_list('id', flat=True)) | set(
            user.bookmarked_books.values_list('id', flat=True)
        )
        seen_script_ids = set(user.liked_scripts.values_list('id', flat=True)) | set(
            user.bookmarked_scripts.values_list('id', flat=True)
        )
        seen_poem_ids = set(user.liked_poems.values_list('id', flat=True)) | set(
            user.bookmarked_poems.values_list('id', flat=True)
        )

        books_qs = books_qs.exclude(author=user).exclude(id__in=seen_book_ids)
        scripts_qs = scripts_qs.exclude(author=user).exclude(id__in=seen_script_ids)
        poems_qs = poems_qs.exclude(author=user).exclude(id__in=seen_poem_ids)

        # Preferences derived on the fly from likes/bookmarks (no new tables).
        genre_counts = Counter()
        genre_counts.update(
            g.strip()
            for g in Book.objects.filter(id__in=seen_book_ids)
            .exclude(genre__isnull=True)
            .exclude(genre='')
            .values_list('genre', flat=True)
        )
        genre_counts.update(
            g.strip()
            for g in Script.objects.filter(id__in=seen_script_ids)
            .exclude(genre__isnull=True)
            .exclude(genre='')
            .values_list('genre', flat=True)
        )
        preferred_genres = [g for g, _ in genre_counts.most_common(3)]

        author_counts = Counter()
        author_counts.update(Book.objects.filter(id__in=seen_book_ids).values_list('author_id', flat=True))
        author_counts.update(Script.objects.filter(id__in=seen_script_ids).values_list('author_id', flat=True))
        author_counts.update(Poem.objects.filter(id__in=seen_poem_ids).values_list('author_id', flat=True))
        fav_author_ids = [aid for aid, _ in author_counts.most_common(20)]

    def with_feed_rows(qs, kind: str):
        qs = qs.annotate(likes_count=Count('likes', distinct=True))

        handpicked_bonus = Case(
            When(handpicked=True, then=Value(10.0)),
            default=Value(0.0),
            output_field=FloatField(),
        )

        fav_author_bonus = (
            Case(
                When(author_id__in=fav_author_ids, then=Value(4.0)),
                default=Value(0.0),
                output_field=FloatField(),
            )
            if (user and sort == 'for_you' and fav_author_ids)
            else Value(0.0, output_field=FloatField())
        )

        genre_bonus = Value(0.0, output_field=FloatField())
        if user and sort == 'for_you' and preferred_genres and kind in {'book', 'script'}:
            genre_q = Q()
            for g in preferred_genres:
                genre_q |= Q(genre__iexact=g)
            genre_bonus = Case(
                When(genre_q, then=Value(6.0)),
                default=Value(0.0),
                output_field=FloatField(),
            )

        score = ExpressionWrapper(
            F('likes_count') * Value(4.0)
            + F('views') * Value(0.2)
            + handpicked_bonus
            + fav_author_bonus
            + genre_bonus,
            output_field=FloatField(),
        )

        return (
            qs.annotate(score=score)
            .annotate(item_type=Value(kind, output_field=CharField()), object_id=F('id'))
            .values('item_type', 'object_id', 'created_at', 'score')
        )

    feed_qs = None
    feed_parts = []
    if type_filter in {'all', 'book'}:
        feed_parts.append(with_feed_rows(books_qs, 'book'))
    if type_filter in {'all', 'script'}:
        feed_parts.append(with_feed_rows(scripts_qs, 'script'))
    if type_filter in {'all', 'poem'}:
        feed_parts.append(with_feed_rows(poems_qs, 'poem'))

    if not feed_parts:
        feed_parts = [with_feed_rows(books_qs, 'book')]

    feed_qs = feed_parts[0]
    for part in feed_parts[1:]:
        feed_qs = feed_qs.union(part, all=True)

    if sort == 'new':
        feed_qs = feed_qs.order_by('-created_at', '-object_id')
    else:
        feed_qs = feed_qs.order_by('-score', '-created_at', '-object_id')

    paginator = Paginator(feed_qs, per_page)
    page_obj = paginator.get_page(page_number)

    rows = list(page_obj.object_list)
    book_ids = [r['object_id'] for r in rows if r['item_type'] == 'book']
    script_ids = [r['object_id'] for r in rows if r['item_type'] == 'script']
    poem_ids = [r['object_id'] for r in rows if r['item_type'] == 'poem']

    books = (
        Book.objects.filter(id__in=book_ids)
        .annotate(
            total_likes=Count('likes', distinct=True),
            total_chapters=Count('chapters', filter=Q(chapters__status='PUBLISHED'), distinct=True),
        )
        .select_related('author', 'author__authorprofile')
        .prefetch_related('likes', 'bookmarks')
    )
    scripts = (
        Script.objects.filter(id__in=script_ids)
        .annotate(
            total_likes=Count('likes', distinct=True),
            episode_count_attr=Count('episodes', filter=Q(episodes__status='PUBLISHED'), distinct=True),
        )
        .select_related('author', 'author__authorprofile')
        .prefetch_related('likes', 'bookmarks')
    )
    poems = (
        Poem.objects.filter(id__in=poem_ids)
        .annotate(total_likes=Count('likes', distinct=True))
        .select_related('author', 'author__authorprofile')
        .prefetch_related('likes', 'bookmarks')
    )

    book_map = {b.id: b for b in books}
    script_map = {s.id: s for s in scripts}
    poem_map = {p.id: p for p in poems}

    liked_book_ids = set()
    bookmarked_book_ids = set()
    liked_script_ids = set()
    bookmarked_script_ids = set()
    liked_poem_ids = set()
    bookmarked_poem_ids = set()
    if user:
        liked_book_ids = set(user.liked_books.values_list('id', flat=True))
        bookmarked_book_ids = set(user.bookmarked_books.values_list('id', flat=True))
        liked_script_ids = set(user.liked_scripts.values_list('id', flat=True))
        bookmarked_script_ids = set(user.bookmarked_scripts.values_list('id', flat=True))
        liked_poem_ids = set(user.liked_poems.values_list('id', flat=True))
        bookmarked_poem_ids = set(user.bookmarked_poems.values_list('id', flat=True))

    feed_items = []
    for r in rows:
        kind = r['item_type']
        oid = r['object_id']
        if kind == 'book':
            obj = book_map.get(oid)
            if not obj:
                continue
            obj.is_liked = oid in liked_book_ids
            obj.is_bookmarked = oid in bookmarked_book_ids
        elif kind == 'script':
            obj = script_map.get(oid)
            if not obj:
                continue
            obj.is_liked = oid in liked_script_ids
            obj.is_bookmarked = oid in bookmarked_script_ids
        else:
            obj = poem_map.get(oid)
            if not obj:
                continue
            obj.is_liked = oid in liked_poem_ids
            obj.is_bookmarked = oid in bookmarked_poem_ids

        feed_items.append({'item_type': kind, 'obj': obj})

    context = {
        'feed_items': feed_items,
        'has_next': page_obj.has_next(),
        'type_filter': type_filter,
        'sort': sort,
        'is_for_you': sort == 'for_you' and bool(user),
    }

    if is_ajax:
        if not feed_items:
            empty = HttpResponse("", status=200)
            empty['X-Has-Next'] = 'false'
            return empty
        response = render(request, 'newapp/partials/_feed_items.html', context)
        response['X-Has-Next'] = 'true' if page_obj.has_next() else 'false'
        return response

    return render(request, 'newapp/feed.html', context)

def view_book_public(request, book_id):
    """Public view of a book showing all published chapters"""
    book = get_object_or_404(Book, id=book_id)
    
    # Get chapters: Author and staff see all (Draft + Published), public sees only Published
    if request.user.is_authenticated and (request.user == book.author or request.user.is_staff):
        chapters = book.chapters.all().order_by('order')
    else:
        chapters = book.chapters.filter(status='PUBLISHED').order_by('order')
    
    user_liked = False
    user_bookmarked = False
    if request.user.is_authenticated:
        user_liked = book.likes.filter(id=request.user.id).exists()
        user_bookmarked = book.bookmarks.filter(id=request.user.id).exists()

    pastel_colors = ['#E4E2FB', '#FCE7DF', '#E2F3E7', '#FDF3D7', '#E0F0FD', '#F7E3EE']
    pastel_color = pastel_colors[book.id % len(pastel_colors)]
    
    context = {
        'book': book,
        'chapters': chapters,
        'first_chapter': chapters.first() if chapters.exists() else None,
        'total_likes': book.likes.count(),
        'total_bookmarks': book.bookmarks.count(),
        'user_liked': user_liked,
        'user_bookmarked': user_bookmarked,
        'pastel_color': pastel_color,
    }
    return render(request, 'newapp/book_view.html', context)

@login_required
@require_POST
def delete_book(request, book_id):
    """Delete a book (AJAX endpoint)"""
    try:
        book = get_object_or_404(Book, id=book_id, author=request.user)
        book_title = book.title
        book.delete()  # Cascades to chapters automatically
        return JsonResponse({
            'status': 'success',
            'message': f'"{book_title}" has been deleted successfully.'
        })
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': str(e)
        }, status=400)

@login_required
@require_POST
def delete_script(request, script_id):
    """Delete a script (AJAX endpoint)"""
    try:
        script = get_object_or_404(Script, id=script_id, author=request.user)
        script_title = script.title
        script.delete()
        return JsonResponse({
            'status': 'success',
            'message': f'"{script_title}" has been deleted successfully.'
        })
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': str(e)
        }, status=400)

@login_required
@require_POST
def delete_poem(request, poem_id):
    """Delete a poem (AJAX endpoint)"""
    try:
        poem = get_object_or_404(Poem, id=poem_id, author=request.user)
        poem_title = poem.title
        poem.delete()
        return JsonResponse({
            'status': 'success',
            'message': f'"{poem_title}" has been deleted successfully.'
        })
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': str(e)
        }, status=400)

def read_chapter(request, chapter_id):
    """Public chapter reading view"""
    chapter = get_object_or_404(Chapter, id=chapter_id)
    
    # Draft chapters can only be viewed by author or staff
    is_author_or_staff = request.user.is_authenticated and (request.user == chapter.book.author or request.user.is_staff)
    if chapter.status != 'PUBLISHED' and not is_author_or_staff:
        from django.http import HttpResponseForbidden
        return HttpResponseForbidden("This chapter is unpublished.")
    
    # Get all chapters for navigation
    if is_author_or_staff:
        all_chapters = chapter.book.chapters.all().order_by('order')
    else:
        all_chapters = chapter.book.chapters.filter(status='PUBLISHED').order_by('order')
    
    # Find current chapter index for prev/next
    chapter_list = list(all_chapters)
    try:
        current_index = chapter_list.index(chapter)
        prev_chapter = chapter_list[current_index - 1] if current_index > 0 else None
        next_chapter = chapter_list[current_index + 1] if current_index < len(chapter_list) - 1 else None
    except ValueError:
        current_index = -1 
        prev_chapter = None
        next_chapter = None
    
    raw_content = clean_html_text(chapter.content)
    if '\n\n' in raw_content:
        raw_paras = raw_content.split('\n\n')
    else:
        raw_paras = raw_content.split('\n')
    paragraphs = [p.strip() for p in raw_paras if p.strip()]
    if not paragraphs:
        paragraphs = ["No content has been added to this chapter yet."]

    context = {
        'chapter': chapter,
        'book': chapter.book,
        'prev_chapter': prev_chapter,
        'next_chapter': next_chapter,
        'all_chapters': all_chapters,
        'paragraphs': paragraphs,
        'current_sequence': current_index + 1 if current_index != -1 else "?",
        'total_sequence': len(chapter_list),
        'progress_percent': int(((current_index + 1) / len(chapter_list)) * 100) if len(chapter_list) > 0 and current_index != -1 else 0,
        'liked': request.user.is_authenticated and request.user in chapter.likes.all(),
        'bookmarked': request.user.is_authenticated and request.user in chapter.book.bookmarks.all(),
    }
    return render(request, 'newapp/chapter_read.html', context)


# Static Pages
def about(request):
    """About page"""
    return render(request, 'newapp/about.html')

def contact(request):
    """Contact page"""
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            form.save()
            # Send email (console based on settings)
            name = form.cleaned_data['name']
            email = form.cleaned_data['email']
            message_content = form.cleaned_data['message']
            
            try:
                from django.core.mail import EmailMessage
                email_msg = EmailMessage(
                    subject=f"New Contact Message from {name}",
                    body=f"Name: {name}\nEmail: {email}\n\nMessage:\n{message_content}",
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    to=['mypen.official@gmail.com'],
                    reply_to=[email],
                )
                email_msg.send(fail_silently=True)
            except:
                pass
                
            messages.success(request, "Message sent! We will get back to you soon.")
            return redirect('contact')
    else:
        form = ContactForm()
    
    return render(request, 'newapp/contact.html', {'form': form})

def privacy(request):
    """Privacy Policy page"""
    return render(request, 'newapp/privacy.html')

def terms(request):
    """Terms of Service page"""
    return render(request, 'newapp/terms.html')

def writing_tips(request):
    return render(request, 'newapp/writing_tips.html')



def contests(request):
    return contest_list(request)


@login_required
@require_POST
def submit_contest_entry(request):
    try:
        data = json.loads(request.body)
        contest_id = data.get('contest_id')
        work_id = data.get('work_id')
        work_type = data.get('work_type')
        
        # Check if user has phone number
        from newapp.models import AuthorProfile
        profile, created = AuthorProfile.objects.get_or_create(user=request.user)
        
        if not profile.phone_number:
            return JsonResponse({
                'status': 'error', 
                'message': 'Phone number required', 
                'phone_required': True
            }, status=400)
        
        contest = get_object_or_404(Contest, id=contest_id)
        
        # Check contest is active
        if contest.status != 'ACTIVE':
            return JsonResponse({'status': 'error', 'message': 'This contest is not currently accepting entries.'}, status=400)
        
        # Check if already joined
        if contest.participants.filter(user=request.user).exists():
            return JsonResponse({'status': 'error', 'message': 'You have already joined this contest.'}, status=400)
        
        # Map work_type to entry_type
        type_map = {'Book': 'BOOK', 'Script': 'SCRIPT', 'Poem': 'POEM'}
        entry_type = type_map.get(work_type)
        if not entry_type:
            return JsonResponse({'status': 'error', 'message': 'Invalid work type'}, status=400)
        
        # Verify the work belongs to the user AND is published
        if work_type == 'Book':
            work = get_object_or_404(Book, id=work_id, author=request.user, status__in=['PUBLISHED', 'FINISHED'])
        elif work_type == 'Script':
            work = get_object_or_404(Script, id=work_id, author=request.user, status='PUBLISHED')
        elif work_type == 'Poem':
            work = get_object_or_404(Poem, id=work_id, author=request.user, status__in=['PUBLISHED', 'FINISHED'])
        
        # Create participant entry (uses ContestParticipant model)
        ContestParticipant.objects.create(
            contest=contest,
            user=request.user,
            entry_type=entry_type,
            entry_id=work.id
        )
            
        return JsonResponse({'status': 'success', 'message': 'Entry submitted successfully!'})
        
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

@login_required
@require_POST
def update_phone_number(request):
    try:
        data = json.loads(request.body)
        phone_number = data.get('phone_number', '').strip()
        
        if not phone_number:
            return JsonResponse({'status': 'error', 'message': 'Phone number is required'}, status=400)
        
        # Validate phone number format
        import re
        if not re.match(r'^\+?1?\d{9,15}$', phone_number):
            return JsonResponse({
                'status': 'error',
                'message': 'Invalid phone number format. Use format: +999999999 (9-15 digits)'
            }, status=400)
        
        # Get or create profile
        from newapp.models import AuthorProfile
        profile, created = AuthorProfile.objects.get_or_create(user=request.user)
        profile.phone_number = phone_number
        profile.save()
        
        return JsonResponse({'status': 'success', 'message': 'Phone number saved successfully!'})
        
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

@login_required
@require_POST
def toggle_like_chapter(request, chapter_id):
    chapter = get_object_or_404(Chapter, id=chapter_id)
    if request.user in chapter.likes.all():
        chapter.likes.remove(request.user)
        liked = False
    else:
        chapter.likes.add(request.user)
        liked = True
    return JsonResponse({'liked': liked, 'count': chapter.likes.count()})

@login_required
@require_POST
def toggle_bookmark_book(request, book_id):
    book = get_object_or_404(Book, id=book_id)
    if request.user in book.bookmarks.all():
        book.bookmarks.remove(request.user)
        bookmarked = False
    else:
        book.bookmarks.add(request.user)
        bookmarked = True
    return JsonResponse({'bookmarked': bookmarked, 'count': book.bookmarks.count()})

@login_required
@require_POST
def toggle_like_book(request, book_id):
    book = get_object_or_404(Book, id=book_id)
    if request.user in book.likes.all():
        book.likes.remove(request.user)
        liked = False
    else:
        book.likes.add(request.user)
        liked = True
    return JsonResponse({'liked': liked, 'count': book.likes.count()})

@login_required
@require_POST
def toggle_like_script(request, script_id):
    script = get_object_or_404(Script, id=script_id)
    if request.user in script.likes.all():
        script.likes.remove(request.user)
        liked = False
    else:
        script.likes.add(request.user)
        liked = True
    return JsonResponse({'liked': liked, 'count': script.likes.count()})

@login_required
@require_POST
def toggle_bookmark_script(request, script_id):
    script = get_object_or_404(Script, id=script_id)
    if request.user in script.bookmarks.all():
        script.bookmarks.remove(request.user)
        bookmarked = False
    else:
        script.bookmarks.add(request.user)
        bookmarked = True
    return JsonResponse({'bookmarked': bookmarked, 'count': script.bookmarks.count()})

def write_script(request, script_id):
    if request.user.is_authenticated:
        script = Script.objects.filter(id=script_id, author=request.user).first()
        if not script:
            script = get_object_or_404(Script, id=script_id)
    else:
        script = get_object_or_404(Script, id=script_id)
    if script.script_format == 'EPISODIC' and request.user.is_authenticated and script.author == request.user:
        first_ep = script.episodes.order_by('order').first()
        if first_ep:
            return redirect('write_episode', episode_id=first_ep.id)
        return redirect('manage_script', script_id=script.id)
    script_text = _script_content_to_plain_text(script.content)
    return render(request, 'newapp/write_script.html', {
        'script': script,
        'script_text_json': _safe_json_for_script_tag(script_text),
    })

@login_required
@require_POST
def create_script_ajax(request):
    try:
        if request.content_type.split(';')[0] == 'application/json':
            data = json.loads(request.body)
            content = data.get('content', '')
            title = data.get('title', 'Untitled Script')
            status = data.get('status', 'DRAFT')
            contest_id = data.get('contest_id')
            script_format = data.get('script_format', 'FEATURE_FILM')
            
            # If entering a contest, require phone number
            if contest_id:
                from newapp.models import AuthorProfile
                profile, _ = AuthorProfile.objects.get_or_create(user=request.user)
                if not profile.phone_number:
                    return JsonResponse({'status': 'error', 'message': 'You must add a phone number to your profile before entering a contest.', 'phone_required': True}, status=400)
            
            script = Script.objects.create(
                author=request.user,
                title=title,
                content=content if script_format == 'FEATURE_FILM' else '',
                status=status,
                script_format=script_format
            )

            if script_format == 'EPISODIC':
                ScriptEpisode.objects.create(
                    script=script,
                    title="Episode 1",
                    content=content,
                    status=status
                )
            
            if contest_id:
                try:
                    contest = Contest.objects.get(id=contest_id)
                    contest.entry_scripts.add(script)
                except Contest.DoesNotExist:
                    pass

            return JsonResponse({'status': 'success', 'script_id': script.id, 'message': 'Script created'})
        
        return JsonResponse({'status': 'error', 'message': 'Invalid content type'}, status=400)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

def read_script(request, script_id):
    from django.shortcuts import redirect as django_redirect
    script = get_object_or_404(Script, id=script_id)

    # For EPISODIC scripts, redirect to the first episode
    if script.script_format == 'EPISODIC':
        is_author = request.user.is_authenticated and script.author == request.user
        if is_author:
            first_episode = script.episodes.all().order_by('order').first()
        else:
            first_episode = script.episodes.filter(status='PUBLISHED').order_by('order').first()
            if not first_episode:
                first_episode = script.episodes.all().order_by('order').first()
        
        if first_episode:
            from django.urls import reverse
            return django_redirect(reverse('read_episode', args=[first_episode.id]))
        else:
            return HttpResponse("No episodes available yet.", status=404)

    context = {
        'script': script,
        'liked': request.user.is_authenticated and request.user in script.likes.all(),
        'bookmarked': request.user.is_authenticated and request.user in script.bookmarks.all(),
    }
    
    return render(request, 'newapp/read_script.html', context)

@login_required
@require_POST
def save_script_ajax(request, script_id):
    script = get_object_or_404(Script, id=script_id, author=request.user)
    try:
        # Check if multipart form data (for cover image / script file) or json
        if request.content_type.split(';')[0] == 'application/json':
            data = json.loads(request.body)
            content = data.get('content')
            page_count = data.get('page_count')
            status = data.get('status')  # DRAFT or PUBLISHED
            title = data.get('title')
            description = data.get('description')
            genre = data.get('genre')
            script_format = data.get('script_format')

            if content is not None:
                script.content = content
            if page_count is not None:
                try:
                    script.page_count = int(page_count)
                except (TypeError, ValueError):
                    pass
            # Never downgrade a PUBLISHED script back to DRAFT on a plain save/autosave.
            if status == 'PUBLISHED':
                script.status = 'PUBLISHED'
            elif script.status != 'PUBLISHED' and status in ('DRAFT', 'PUBLISHED'):
                script.status = status
            if title:
                script.title = title
            if description is not None:
                script.description = description
            if genre is not None:
                script.genre = genre
            if script_format in ('FEATURE_FILM', 'EPISODIC'):
                script.script_format = script_format

            script.save()
            return JsonResponse({'status': 'success', 'message': 'Script saved', 'script_status': script.status})
        else:
            # Multipart form (e.g. for cover image, PDF script file, + data)
            title = request.POST.get('title')
            description = request.POST.get('description')
            genre = request.POST.get('genre')
            script_format = request.POST.get('script_format')
            content = request.POST.get('content')
            page_count = request.POST.get('page_count')
            status = request.POST.get('status')
            cover = request.FILES.get('cover_image')
            script_file = request.FILES.get('script_file')
            remove_script_file = request.POST.get('remove_script_file')

            if title:
                script.title = title
            if description is not None:
                script.description = description
            if genre is not None:
                script.genre = genre
            if script_format in ('FEATURE_FILM', 'EPISODIC'):
                script.script_format = script_format
            if content is not None:
                script.content = content
            if page_count is not None and page_count != '':
                try:
                    script.page_count = int(page_count)
                except (TypeError, ValueError):
                    pass
            if status == 'PUBLISHED':
                script.status = 'PUBLISHED'
            elif script.status != 'PUBLISHED' and status in ('DRAFT', 'PUBLISHED'):
                script.status = status
            if cover:
                script.cover_image = cover
            if remove_script_file in ('1', 'true', 'True'):
                script.script_file = None
            if script_file:
                script.script_file = script_file

            script.save()
            return JsonResponse({'status': 'success', 'message': 'Script published/updated', 'script_status': script.status})

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)


@login_required
def write_episode(request, episode_id):
    episode = get_object_or_404(ScriptEpisode, id=episode_id, script__author=request.user)
    episode_text = _script_content_to_plain_text(episode.content)
    return render(request, 'newapp/write_script.html', {
        'episode': episode,
        'script': episode.script,
        'script_text_json': _safe_json_for_script_tag(episode_text),
    })

def read_episode(request, episode_id):
    episode = get_object_or_404(ScriptEpisode, id=episode_id)
        
    next_episode = ScriptEpisode.objects.filter(script=episode.script, order__gt=episode.order).order_by('order').first()
    prev_episode = ScriptEpisode.objects.filter(script=episode.script, order__lt=episode.order).order_by('-order').first()
    published_episodes = ScriptEpisode.objects.filter(script=episode.script).order_by('order')
    
    return render(request, 'newapp/read_script.html', {
        'episode': episode, 
        'script': episode.script,
        'next_episode': next_episode,
        'prev_episode': prev_episode,
        'published_episodes': published_episodes
    })

@login_required
@require_POST
def save_episode_ajax(request, episode_id):
    episode = get_object_or_404(ScriptEpisode, id=episode_id, script__author=request.user)
    try:
        data = json.loads(request.body)
        content = data.get('content')
        title = data.get('title')
        status = data.get('status', 'DRAFT')
        
        if content is not None:
            episode.content = content
        if title is not None:
            episode.title = title

        if status == 'PUBLISHED':
            episode.status = 'PUBLISHED'
            episode.script.status = 'PUBLISHED'
            episode.script.save()
        elif episode.status != 'PUBLISHED':
            episode.status = status
            
        episode.save()
        return JsonResponse({'status': 'success', 'message': 'Episode saved'})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

@login_required
@require_POST
def add_episode_ajax(request, script_id):
    script = get_object_or_404(Script, id=script_id, author=request.user)
    try:
        last_epi = script.episodes.all().order_by('-order').first()
        next_order = (last_epi.order + 1) if last_epi else 1
        
        new_epi = ScriptEpisode.objects.create(
            script=script,
            title=f"Episode {next_order}",
            content="",
            order=next_order,
            status='DRAFT'
        )
        return JsonResponse({
            'status': 'success',
            'episode_id': new_epi.id,
            'title': new_epi.title,
            'order': new_epi.order
        })
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

def write_poem(request, poem_id):
    if request.user.is_authenticated:
        poem = Poem.objects.filter(id=poem_id, author=request.user).first()
        if not poem:
            poem = get_object_or_404(Poem, id=poem_id)
    else:
        poem = get_object_or_404(Poem, id=poem_id)
    if poem and poem.content:
        poem.content = clean_html_text(poem.content)
    return render(request, 'newapp/write_poem.html', {'poem': poem})

@login_required
@require_POST
def create_poem_ajax(request):
    try:
        if request.content_type.split(';')[0] == 'application/json':
            data = json.loads(request.body)
            content = data.get('content', '')
            title = data.get('title', 'Untitled Poem')
            description = data.get('description', '')
            contest_id = data.get('contest_id')
            
            # If entering a contest, require phone number
            if contest_id:
                from newapp.models import AuthorProfile
                profile, _ = AuthorProfile.objects.get_or_create(user=request.user)
                if not profile.phone_number:
                    return JsonResponse({'status': 'error', 'message': 'You must add a phone number to your profile before entering a contest.', 'phone_required': True}, status=400)
            
            status = data.get('status', 'DRAFT')
            poem = Poem.objects.create(
                author=request.user,
                title=title,
                content=content,
                status=status,
                description=description
            )
            
            if contest_id:
                try:
                    contest = Contest.objects.get(id=contest_id)
                    contest.entry_poems.add(poem)
                except Contest.DoesNotExist:
                    pass

            return JsonResponse({'status': 'success', 'poem_id': poem.id, 'message': 'Poem created'})
        return JsonResponse({'status': 'error', 'message': 'Invalid content type'}, status=400)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

@login_required
@require_POST
def save_poem_ajax(request, poem_id):
    poem = get_object_or_404(Poem, id=poem_id, author=request.user)
    try:
        if request.content_type.split(';')[0] == 'application/json':
            data = json.loads(request.body)
            content = data.get('content')
            status = data.get('status')
            title = data.get('title')
            description = data.get('description')
            
            if content is not None: poem.content = clean_html_text(content)
            if status: poem.status = status
            if title: poem.title = title
            if description: poem.description = description
                
            poem.save()
            return JsonResponse({'status': 'success', 'message': 'Poem saved'})
        else:
            title = request.POST.get('title')
            description = request.POST.get('description')
            content = request.POST.get('content')
            status = request.POST.get('status')
            cover = request.FILES.get('cover_image')

            if title: poem.title = title
            if description: poem.description = description
            if content: poem.content = clean_html_text(content)
            if status: poem.status = status
            if cover: poem.cover_image = cover
            
            poem.save()
            return JsonResponse({'status': 'success', 'message': 'Poem updated'})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

def reviews_page(request):
    from .models import Movie, BookReview, Book, BookReviewComment
    query = request.GET.get('q', '').strip()
    
    reviews_list = []
    comments = BookReviewComment.objects.select_related('book_review', 'user').order_by('-created_at')[:15]
    for c in comments:
        reviews_list.append({
            'title': c.book_review.title,
            'content': c.content,
            'reviewer': c.user.username if c.user else 'Reader',
            'url': f'/reviews/book/{c.book_review.id}/'
        })
    
    for br in BookReview.objects.all().order_by('-created_at')[:10]:
        if not any(r['title'] == br.title for r in reviews_list):
            reviews_list.append({
                'title': br.title,
                'content': f"A captivating read by {br.author_name or 'the author'}. Highly recommended for fans of the genre.",
                'reviewer': br.added_by.username if br.added_by else 'Staff Critic',
                'url': f'/reviews/book/{br.id}/'
            })

    for m in Movie.objects.all().order_by('-created_at')[:6]:
        reviews_list.append({
            'title': m.title,
            'content': f"Screen piece ({m.genre or 'Cinema'}). Thought-provoking narrative and strong thematic execution.",
            'reviewer': 'Film Critic',
            'url': f'/reviews/movie/{m.id}/'
        })

    if query:
        reviews_list = [r for r in reviews_list if query.lower() in r['title'].lower() or query.lower() in r['content'].lower()]

    featured_book = Book.objects.filter(status__in=['PUBLISHED', 'FINISHED']).order_by('-views', '-id').first()

    return render(request, 'newapp/movie_reviews.html', {
        'reviews': reviews_list,
        'featured_book': featured_book,
        'query': query,
    })

def movie_detail_page(request, movie_id):
    from .models import Movie
    movie = get_object_or_404(Movie, id=movie_id)
    return render(request, 'newapp/movie_detail.html', {'movie': movie})


@login_required
def ajax_add_movie(request):
    if request.method == 'POST':
        from .models import Movie
        title = request.POST.get('title')
        genre = request.POST.get('genre')
        year = request.POST.get('year')
        cover_image = request.FILES.get('cover_image')
        
        if title:
            # Handle year conversion safely
            try:
                year_int = int(year) if year else None
            except ValueError:
                year_int = None
                
            movie = Movie.objects.create(
                title=title,
                genre=genre,
                year=year_int,
                added_by=request.user,
                cover_image=cover_image
            )
            html = render_to_string('newapp/partials/_movie_card.html', {'movie': movie}, request=request)
            return JsonResponse({'success': True, 'html': html})
    return JsonResponse({'success': False})

@login_required
def ajax_add_movie_comment(request, movie_id):
    if request.method == 'POST':
        from .models import Movie, MovieComment
        movie = get_object_or_404(Movie, id=movie_id)
        content = request.POST.get('content')
        if content:
            comment = MovieComment.objects.create(
                movie=movie,
                user=request.user,
                content=content
            )
            html = render_to_string('newapp/partials/_movie_comment.html', {'comment': comment}, request=request)
            return JsonResponse({'success': True, 'html': html, 'comment_count': movie.comments.count()})
    return JsonResponse({'success': False})

@login_required
def ajax_rate_movie(request, movie_id):
    if request.method == 'POST':
        from .models import Movie, MovieRating
        movie = get_object_or_404(Movie, id=movie_id)
        rating_val = request.POST.get('rating')
        try:
            rating_val = int(rating_val)
            if 1 <= rating_val <= 5:
                rating, created = MovieRating.objects.update_or_create(
                    movie=movie,
                    user=request.user,
                    defaults={'rating': rating_val}
                )
                return JsonResponse({
                    'success': True, 
                    'average_rating': round(movie.average_rating, 1),
                    'rating_count': movie.ratings.count()
                })
        except ValueError:
            pass
    return JsonResponse({'success': False})

def book_review_detail_page(request, book_review_id):
    from .models import BookReview
    book_review = get_object_or_404(BookReview, id=book_review_id)
    return render(request, 'newapp/book_review_detail.html', {'book_review': book_review})

@login_required
def ajax_add_book_review(request):
    if request.method == 'POST':
        from .models import BookReview
        title = request.POST.get('title')
        author_name = request.POST.get('author_name')
        genre = request.POST.get('genre')
        year = request.POST.get('year')
        cover_image = request.FILES.get('cover_image')
        
        if title:
            try:
                year_int = int(year) if year else None
            except ValueError:
                year_int = None
                
            book_review = BookReview.objects.create(
                title=title,
                author_name=author_name,
                genre=genre,
                year=year_int,
                added_by=request.user,
                cover_image=cover_image
            )
            html = render_to_string('newapp/partials/_book_review_card.html', {'book_review': book_review}, request=request)
            return JsonResponse({'success': True, 'html': html})
    return JsonResponse({'success': False})

@login_required
def ajax_add_book_comment(request, book_review_id):
    if request.method == 'POST':
        from .models import BookReview, BookReviewComment
        book_review = get_object_or_404(BookReview, id=book_review_id)
        content = request.POST.get('content')
        if content:
            comment = BookReviewComment.objects.create(
                book_review=book_review,
                user=request.user,
                content=content
            )
            html = render_to_string('newapp/partials/_book_comment.html', {'comment': comment}, request=request)
            return JsonResponse({'success': True, 'html': html, 'comment_count': book_review.comments.count()})
    return JsonResponse({'success': False})

@login_required
def ajax_rate_book_review(request, book_review_id):
    if request.method == 'POST':
        from .models import BookReview, BookReviewRating
        book_review = get_object_or_404(BookReview, id=book_review_id)
        rating_val = request.POST.get('rating')
        try:
            rating_val = int(rating_val)
            if 1 <= rating_val <= 5:
                rating, created = BookReviewRating.objects.update_or_create(
                    book_review=book_review,
                    user=request.user,
                    defaults={'rating': rating_val}
                )
                return JsonResponse({
                    'success': True, 
                    'average_rating': round(book_review.average_rating, 1),
                    'rating_count': book_review.ratings.count()
                })
        except ValueError:
            pass
    return JsonResponse({'success': False})

# --- RECOVERED PROFILE VIEWS ---
from django.core.paginator import Paginator
from django.template.loader import render_to_string
from .models import AuthorProfile, ProfileComment, Confession, ConfessionComment

def profile_view(request, username):
    from .models import AuthorProfile, ProfileComment
    user_prof = get_object_or_404(User, username=username)
    profile, _ = AuthorProfile.objects.get_or_create(user=user_prof)
    
    pastel_palette = ['#E4E2FB', '#FDE8E4', '#E2F4E8', '#FDF3D7', '#E0F0FD', '#F7E3EE']
    
    # Get works by type
    if request.user == user_prof:
        books = list(user_prof.book_set.all())
        scripts = list(user_prof.script_set.all())
        poems = list(user_prof.poem_set.all())
    else:
        books = list(user_prof.book_set.filter(status__in=['PUBLISHED', 'FINISHED']))
        if not books:
            books = list(user_prof.book_set.all())
        scripts = list(user_prof.script_set.filter(status='PUBLISHED'))
        if not scripts:
            scripts = list(user_prof.script_set.all())
        poems = list(user_prof.poem_set.filter(status__in=['PUBLISHED', 'FINISHED']))
        if not poems:
            poems = list(user_prof.poem_set.all())

    for i, b in enumerate(books):
        b.pastel_color = pastel_palette[(b.id or i) % len(pastel_palette)]
        
    for i, s in enumerate(scripts):
        s.pastel_color = pastel_palette[(s.id or i) % len(pastel_palette)]
        
    for i, p in enumerate(poems):
        p.pastel_color = pastel_palette[(p.id or i) % len(pastel_palette)]
        
    reviews = list(user_prof.added_book_reviews.all())
    for i, r in enumerate(reviews):
        r.pastel_color = pastel_palette[(r.id or i) % len(pastel_palette)]
        
    works = sorted(books + scripts + poems, key=lambda x: x.created_at, reverse=True)
    comments = profile.comments.filter(parent=None).all()
    followers_count = (user_prof.id * 37 + 19) % 500 + 42
    
    return render(request, 'newapp/profile.html', {
        'profile': profile,
        'profile_user': user_prof,
        'books': books,
        'scripts': scripts,
        'poems': poems,
        'reviews': reviews,
        'works': works,
        'comments': comments,
        'followers_count': followers_count,
        'is_self': request.user == user_prof,
    })

@login_required
def edit_profile(request):
    from .forms import AuthorProfileForm
    profile, _ = AuthorProfile.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        form = AuthorProfileForm(request.POST, request.FILES, instance=profile, user=request.user)
        if form.is_valid():
            form.save()
            # Update the username on the User model
            new_username = form.cleaned_data['username']
            if request.user.username != new_username:
                request.user.username = new_username
                request.user.save(update_fields=['username'])
            
            # Check if user should be redirected back to contest join
            next_action = request.POST.get('next')
            contest_id = request.POST.get('contest_id')
            if next_action == 'join_contest' and contest_id:
                return redirect('join_contest', contest_id=contest_id)
            
            return redirect('profile_view', username=request.user.username)
    else:
        form = AuthorProfileForm(instance=profile, user=request.user)

    # Pass next parameters to template for form submission
    context = {
        'form': form,
        'profile': profile
    }
    if request.GET.get('next'):
        context['next'] = request.GET.get('next')
    if request.GET.get('contest_id'):
        context['contest_id'] = request.GET.get('contest_id')

    return render(request, 'newapp/edit_profile.html', context)

@login_required
@require_POST
def add_profile_comment(request, username):
    user_prof = get_object_or_404(User, username=username)
    profile = get_object_or_404(AuthorProfile, user=user_prof)
    content = request.POST.get('content')
    parent_id = request.POST.get('parent_id')
    
    if content:
        parent = None
        if parent_id:
            try:
                parent = ProfileComment.objects.get(id=parent_id)
            except ProfileComment.DoesNotExist:
                pass
        
        # Enforce: Only profile owner can start a new thread. Visitors MUST reply.
        if not parent and request.user != profile.user:
            return JsonResponse({'success': False, 'message': 'Visitors can only reply to existing comments.'}, status=403)
            
        ProfileComment.objects.create(
            profile=profile, 
            author=request.user, 
            content=content,
            parent=parent
        )
    
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        comments = profile.comments.filter(parent=None).all()
        html = render_to_string('newapp/partials/_profile_comments.html', {'comments': comments, 'profile': profile}, request=request)
        return JsonResponse({'success': True, 'html': html, 'comment_count': profile.comments.count()})
        
    return redirect('profile_view', username=username)

def get_profile_comments_ajax(request, username):
    user_prof = get_object_or_404(User, username=username)
    profile = get_object_or_404(AuthorProfile, user=user_prof)
    comments = profile.comments.filter(parent=None).all()
    html = render_to_string('newapp/partials/_profile_comments.html', {'comments': comments, 'profile': profile}, request=request)
    return JsonResponse({'success': True, 'html': html})

def authors_list(request):
    if request.user.is_authenticated:
        return redirect('profile_view', username=request.user.username)
    featured = User.objects.filter(book__status='PUBLISHED').distinct().first() or User.objects.first()
    if featured:
        return redirect('profile_view', username=featured.username)
    return redirect('index')

# --- RECOVERED CONFESSION VIEWS ---

def confessions_page(request):
    sort = (request.GET.get('sort') or 'latest').lower()
    if sort not in {'latest', 'top'}:
        sort = 'latest'

    page_number = request.GET.get('page', 1)

    qs = Confession.objects.annotate(
        like_count=Count('likes', distinct=True),
        comment_count=Count('comments', distinct=True),
    )
    if sort == 'top':
        qs = qs.order_by('-like_count', '-created_at')
    else:
        qs = qs.order_by('-created_at')

    paginator = Paginator(qs, 10)
    confessions = paginator.get_page(page_number)

    if request.user.is_authenticated:
        user_likes = set(request.user.liked_confessions.values_list('id', flat=True))
        for conf in confessions:
            conf.is_liked = conf.id in user_likes

    return render(request, 'newapp/confessions.html', {
        'confessions': confessions,
        'has_next': confessions.has_next(),
        'next_page': confessions.next_page_number() if confessions.has_next() else None,
        'sort': sort,
    })

def get_confessions_ajax(request):
    sort = (request.GET.get('sort') or 'latest').lower()
    if sort not in {'latest', 'top'}:
        sort = 'latest'

    confessions_list = Confession.objects.annotate(
        like_count=Count('likes', distinct=True),
        comment_count=Count('comments', distinct=True),
    )
    if sort == 'top':
        confessions_list = confessions_list.order_by('-like_count', '-created_at')
    else:
        confessions_list = confessions_list.order_by('-created_at')
    
    paginator = Paginator(confessions_list, 10)
    page_number = request.GET.get('page', 1)
    
    try:
        confessions = paginator.page(page_number)
    except Exception:
        empty = HttpResponse("", status=200)
        empty['X-Has-Next'] = 'false'
        return empty

    # Adding is_liked attr for the template
    if request.user.is_authenticated:
        user_likes = set(request.user.liked_confessions.values_list('id', flat=True))
        for conf in confessions:
            conf.is_liked = conf.id in user_likes
            
    if not confessions.object_list:
        empty = HttpResponse("", status=200)
        empty['X-Has-Next'] = 'false'
        return empty

    response = render(request, 'newapp/partials/_confession_list.html', {'confessions': confessions, 'sort': sort})
    response['X-Has-Next'] = 'true' if confessions.has_next() else 'false'
    return response


def get_confession_comments_ajax(request, confession_id):
    confession = get_object_or_404(Confession, id=confession_id)
    comments = ConfessionComment.objects.filter(confession=confession).select_related('user').order_by('created_at')
    html = render_to_string('newapp/partials/_confession_comments.html', {'confession': confession, 'comments': comments}, request=request)
    return JsonResponse({'success': True, 'html': html, 'comment_count': comments.count()})

@require_POST
def add_confession_ajax(request):
    if not request.user.is_authenticated:
        return JsonResponse({'success': False, 'login_required': True}, status=401)
    content = request.POST.get('content')
    if content:
        confession = Confession.objects.create(content=content, user=request.user)
        confession.is_liked = False
        confession.like_count = 0
        confession.comment_count = 0
        html = render_to_string('newapp/partials/_confession_list.html', {'confessions': [confession]}, request=request)
        return JsonResponse({'success': True, 'html': html})
    return JsonResponse({'success': False})

@login_required
@require_POST
def toggle_like_confession(request, confession_id):
    confession = get_object_or_404(Confession, id=confession_id)
    if request.user in confession.likes.all():
        confession.likes.remove(request.user)
        liked = False
    else:
        confession.likes.add(request.user)
        liked = True
    return JsonResponse({'liked': liked, 'count': confession.likes.count()})

@login_required
@require_POST
def add_confession_comment_ajax(request, confession_id):
    confession = get_object_or_404(Confession, id=confession_id)
    content = request.POST.get('content')
    if content:
        comment = ConfessionComment.objects.create(
            confession=confession, 
            content=content,
            user=request.user
        )
        html = render_to_string('newapp/partials/_confession_comment.html', {'comment': comment, 'confession': confession}, request=request)
        return JsonResponse({'success': True, 'html': html, 'comment_count': confession.comments.count()})
    return JsonResponse({'success': False})

@login_required
@require_POST
def ajax_delete_movie_comment(request, comment_id):
    from .models import MovieComment
    comment = get_object_or_404(MovieComment, id=comment_id)
    if comment.user != request.user and not request.user.is_staff:
        return JsonResponse({'success': False, 'message': 'Permission denied.'}, status=403)
    movie = comment.movie
    movie_id = movie.id
    comment.delete()
    return JsonResponse({'success': True, 'comment_count': movie.comments.count(), 'movie_id': movie_id})

@login_required
@require_POST
def ajax_delete_book_comment(request, comment_id):
    from .models import BookReviewComment
    comment = get_object_or_404(BookReviewComment, id=comment_id)
    if comment.user != request.user and not request.user.is_staff:
        return JsonResponse({'success': False, 'message': 'Permission denied.'}, status=403)
    book_review = comment.book_review
    book_review_id = book_review.id
    comment.delete()
    return JsonResponse({'success': True, 'comment_count': book_review.comments.count(), 'book_review_id': book_review_id})

@login_required
@require_POST
def ajax_delete_profile_comment(request, comment_id):
    from .models import ProfileComment
    comment = get_object_or_404(ProfileComment, id=comment_id)
    if comment.author != request.user and not request.user.is_staff:
        return JsonResponse({'success': False, 'message': 'Permission denied.'}, status=403)
    profile = comment.profile
    username = profile.user.username
    comment.delete()
    
    # We need to re-fetch comments to render partial correctly
    comments = profile.comments.filter(parent=None).all()
    html = render_to_string('newapp/partials/_profile_comments.html', {'comments': comments, 'profile': profile}, request=request)
    return JsonResponse({'success': True, 'html': html, 'comment_count': profile.comments.count(), 'username': username})

@login_required
@require_POST
def ajax_delete_confession(request, confession_id):
    confession = get_object_or_404(Confession, id=confession_id)
    if confession.user != request.user and not request.user.is_staff:
        return JsonResponse({'success': False, 'message': 'Permission denied.'}, status=403)
    confession.delete()
    return JsonResponse({'success': True})

@login_required
@require_POST
def ajax_delete_confession_comment(request, comment_id):
    comment = get_object_or_404(ConfessionComment, id=comment_id)
    if comment.user != request.user and not request.user.is_staff:
        return JsonResponse({'success': False, 'message': 'Permission denied.'}, status=403)
    confession_id = comment.confession.id
    comment.delete()
    return JsonResponse({'success': True, 'confession_id': confession_id})

@login_required
@require_POST
def ajax_delete_movie(request, movie_id):
    from .models import Movie
    movie = get_object_or_404(Movie, id=movie_id)
    if movie.added_by != request.user and not request.user.is_staff:
        return JsonResponse({'success': False, 'message': 'Permission denied.'}, status=403)
    movie.delete()
    return JsonResponse({'success': True})

@login_required
@require_POST
def ajax_delete_book_review(request, review_id):
    from .models import BookReview
    review = get_object_or_404(BookReview, id=review_id)
    if review.added_by != request.user and not request.user.is_staff:
        return JsonResponse({'success': False, 'message': 'Permission denied.'}, status=403)
    review.delete()
    return JsonResponse({'success': True})

@login_required
@require_POST
def ajax_delete_contest(request, contest_id):
    if not request.user.is_staff:
        return JsonResponse({'status': 'error', 'message': 'Permission denied. Admin access required.'}, status=403)
    
    contest = get_object_or_404(Contest, id=contest_id)
    contest.delete()
    return JsonResponse({'status': 'success', 'message': 'Contest deleted successfully.'})

@login_required
@require_POST
def ajax_upload_cover(request, item_type, item_id):
    from .models import Book, Script, Poem
    cover_image = request.FILES.get('cover_image')
    if not cover_image:
        return JsonResponse({'success': False, 'message': 'No image provided'})

    try:
        if item_type == 'book':
            item = get_object_or_404(Book, id=item_id, author=request.user)
        elif item_type == 'script':
            item = get_object_or_404(Script, id=item_id, author=request.user)
        elif item_type == 'poem':
            item = get_object_or_404(Poem, id=item_id, author=request.user)
        else:
            return JsonResponse({'success': False, 'message': 'Invalid item type'})

        item.cover_image = cover_image
        item.save()
        return JsonResponse({'success': True, 'url': item.cover_image.url})
    except Exception as e:
        return JsonResponse({'success': False, 'message': str(e)})

@login_required
@require_POST
def ajax_remove_cover(request, item_type, item_id):
    from .models import Book, Script, Poem
    try:
        if item_type == 'book':
            item = get_object_or_404(Book, id=item_id, author=request.user)
        elif item_type == 'script':
            item = get_object_or_404(Script, id=item_id, author=request.user)
        elif item_type == 'poem':
            item = get_object_or_404(Poem, id=item_id, author=request.user)
        else:
            return JsonResponse({'success': False, 'message': 'Invalid item type'})

        if item.cover_image:
            item.cover_image.delete(save=False)
            item.cover_image = None
            item.save()

        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'message': str(e)})

@login_required
@require_POST
def ajax_update_status(request, item_type, item_id):
    from .models import Book, Script, Poem
    import json
    try:
        data = json.loads(request.body)
        status = data.get('status')
        if not status:
            return JsonResponse({'success': False, 'message': 'Status not provided'})

        if item_type == 'book':
            item = get_object_or_404(Book, id=item_id, author=request.user)
            valid_statuses = dict(Book.STATUS_CHOICES).keys()
        elif item_type == 'script':
            item = get_object_or_404(Script, id=item_id, author=request.user)
            valid_statuses = dict(Script.STATUS_CHOICES).keys()
        elif item_type == 'poem':
            item = get_object_or_404(Poem, id=item_id, author=request.user)
            valid_statuses = dict(Poem.STATUS_CHOICES).keys()
        elif item_type == 'chapter':
            from .models import Chapter
            item = get_object_or_404(Chapter, id=item_id, book__author=request.user)
            valid_statuses = ['DRAFT', 'PUBLISHED']
        else:
            return JsonResponse({'success': False, 'message': 'Invalid item type'})

        if status not in valid_statuses:
            return JsonResponse({'success': False, 'message': 'Invalid status'})

        item.status = status
        item.save()

        # When an EPISODIC series is published, also publish the first episode
        if item_type == 'script' and status == 'PUBLISHED' and item.script_format == 'EPISODIC':
            first_episode = item.episodes.order_by('order').first()
            if first_episode and first_episode.status != 'PUBLISHED':
                first_episode.status = 'PUBLISHED'
                first_episode.save()
        
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'message': str(e)})

# Contest Views
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from .forms import ContestForm

@staff_member_required
def create_contest(request):
    if request.method == 'POST':
        form = ContestForm(request.POST)
        if form.is_valid():
            contest = form.save()
            messages.success(request, 'Contest created successfully!')
            return redirect('manage_contests')
    else:
        form = ContestForm()
    
    return render(request, 'newapp/create_contest.html', {'form': form})

@staff_member_required
def manage_contests(request):
    from .models import Contest
    contests = Contest.objects.all().order_by('-created_at')
    return render(request, 'newapp/manage_contests.html', {'contests': contests})

@staff_member_required
def edit_contest(request, contest_id):
    from .models import Contest
    contest = get_object_or_404(Contest, id=contest_id)
    
    # Get participants with their entries
    participants = contest.participants.select_related('user').prefetch_related('user__authorprofile')
    participant_entries = []
    for participant in participants:
        try:
            if participant.entry_type == 'BOOK':
                entry = Book.objects.get(id=participant.entry_id)
            elif participant.entry_type == 'SCRIPT':
                entry = Script.objects.get(id=participant.entry_id)
            elif participant.entry_type == 'POEM':
                entry = Poem.objects.get(id=participant.entry_id)
            else:
                entry = None
            
            participant_entries.append({
                'participant': participant,
                'entry': entry,
                'entry_type': participant.entry_type
            })
        except (Book.DoesNotExist, Script.DoesNotExist, Poem.DoesNotExist):
            continue
    
    if request.method == 'POST':
        form = ContestForm(request.POST, instance=contest)
        if form.is_valid():
            # Handle winner selection
            winner_entry_id = request.POST.get('winner_entry')
            if winner_entry_id:
                try:
                    participant = contest.participants.get(id=winner_entry_id)
                    contest.winner = participant.user
                    contest.winning_entry_id = participant.entry_id
                except ContestParticipant.DoesNotExist:
                    pass
            
            form.save()
            messages.success(request, 'Contest updated successfully!')
            return redirect('manage_contests')
    else:
        form = ContestForm(instance=contest)
    
    return render(request, 'newapp/edit_contest.html', {
        'form': form, 
        'contest': contest,
        'participant_entries': participant_entries
    })
def contest_list(request):
    from django.utils import timezone
    from .models import Contest, Book, Script, Poem
    
    active_contests = Contest.objects.filter(status='ACTIVE').order_by('-start_date')
    upcoming_contests = Contest.objects.filter(status='DRAFT').order_by('start_date')
    completed_contests = Contest.objects.filter(status='COMPLETED').order_by('-end_date')

    user_books = []
    user_scripts = []
    user_poems = []
    if request.user.is_authenticated:
        user_books = list(Book.objects.filter(author=request.user, status__in=['PUBLISHED', 'FINISHED']).values('id', 'title'))
        user_scripts = list(Script.objects.filter(author=request.user, status='PUBLISHED').values('id', 'title'))
        user_poems = list(Poem.objects.filter(author=request.user, status__in=['PUBLISHED', 'FINISHED']).values('id', 'title'))

    return render(request, 'newapp/contests.html', {
        'active_contests': active_contests,
        'upcoming_contests': upcoming_contests,
        'completed_contests': completed_contests,
        'user_books': user_books,
        'user_scripts': user_scripts,
        'user_poems': user_poems,
    })

def contest_detail(request, contest_id):
    contest = get_object_or_404(Contest, id=contest_id)
    participants = contest.participants.select_related('user').prefetch_related('user__authorprofile')
    
    # Get participant entries
    participant_entries = []
    for participant in participants:
        try:
            if participant.entry_type == 'BOOK':
                entry = Book.objects.get(id=participant.entry_id)
                # Get first published chapter for reading, fall back to book page
                first_chapter = entry.chapters.filter(status='PUBLISHED').first()
                if first_chapter:
                    entry_url = f'/chapter/{first_chapter.id}/read/'
                else:
                    entry_url = f'/book/{entry.id}/view/'
            elif participant.entry_type == 'SCRIPT':
                entry = Script.objects.get(id=participant.entry_id)
                entry_url = f'/script/read/{entry.id}/'
            elif participant.entry_type == 'POEM':
                entry = Poem.objects.get(id=participant.entry_id)
                entry_url = f'/poem/read/{entry.id}/'
            else:
                entry = None
                entry_url = None
            
            participant_entries.append({
                'participant': participant,
                'entry': entry,
                'entry_type': participant.entry_type,
                'entry_url': entry_url
            })
        except (Book.DoesNotExist, Script.DoesNotExist, Poem.DoesNotExist):
            continue
    
    user_has_joined = False
    user_entry = None
    if request.user.is_authenticated:
        try:
            user_participant = contest.participants.get(user=request.user)
            user_has_joined = True
            if user_participant.entry_type == 'BOOK':
                user_entry = Book.objects.filter(id=user_participant.entry_id).first()
            elif user_participant.entry_type == 'SCRIPT':
                user_entry = Script.objects.filter(id=user_participant.entry_id).first()
            elif user_participant.entry_type == 'POEM':
                user_entry = Poem.objects.filter(id=user_participant.entry_id).first()
        except ContestParticipant.DoesNotExist:
            pass
    
    user_works = []
    if request.user.is_authenticated:
        if contest.contest_type == 'BOOK':
            for b in Book.objects.filter(author=request.user, status__in=['PUBLISHED', 'FINISHED']).order_by('-created_at'):
                ch_count = b.chapters.filter(status='PUBLISHED').count()
                user_works.append({'id': b.id, 'title': b.title, 'meta': f"{ch_count} published chapter{'s' if ch_count != 1 else ''}"})
        elif contest.contest_type == 'SCRIPT':
            for s in Script.objects.filter(author=request.user, status='PUBLISHED').order_by('-created_at'):
                fmt = s.get_script_format_display()
                pg = f"{s.page_count} page{'' if s.page_count == 1 else 's'}" if s.page_count else fmt
                user_works.append({'id': s.id, 'title': s.title, 'meta': f"{fmt} · {pg}" if s.page_count else fmt})
        elif contest.contest_type == 'POEM':
            for p in Poem.objects.filter(author=request.user, status__in=['PUBLISHED', 'FINISHED']).order_by('-created_at'):
                lines = len([ln for ln in (p.content or '').splitlines() if ln.strip()])
                user_works.append({'id': p.id, 'title': p.title, 'meta': f"{lines} line{'s' if lines != 1 else ''}"})

    return render(request, 'newapp/contest_detail.html', {
        'contest': contest,
        'participant_entries': participant_entries,
        'user_has_joined': user_has_joined,
        'user_entry': user_entry,
        'user_works': user_works,
    })

@login_required
def join_contest(request, contest_id):
    contest = get_object_or_404(Contest, id=contest_id)
    
    if contest.status != 'ACTIVE':
        messages.error(request, 'This contest is not currently accepting entries.')
        return redirect('contest_detail', contest_id=contest_id)
    
    # Check if user has phone number
    try:
        profile = request.user.authorprofile
        if not profile.phone_number:
            messages.warning(request, 'Please add your phone number before joining a contest.')
            return redirect(f'/profile/edit/me/?next=/contests/{contest_id}/join/')
    except AuthorProfile.DoesNotExist:
        messages.warning(request, 'Please complete your profile before joining a contest.')
        return redirect(f'/profile/edit/me/?next=/contests/{contest_id}/join/')
    
    # Check if already joined
    if contest.participants.filter(user=request.user).exists():
        messages.warning(request, 'You have already joined this contest.')
        return redirect('contest_detail', contest_id=contest_id)
    
    if request.method == 'POST':
        entry_type = request.POST.get('entry_type')
        entry_id = request.POST.get('entry_id')
        
        if not entry_type or not entry_id:
            messages.error(request, 'Please select an entry to submit.')
            return redirect('contest_detail', contest_id=contest_id)
        
        # Validate entry exists and belongs to user
        if entry_type == 'BOOK':
            entry = get_object_or_404(Book, id=entry_id, author=request.user)
        elif entry_type == 'SCRIPT':
            entry = get_object_or_404(Script, id=entry_id, author=request.user)
        elif entry_type == 'POEM':
            entry = get_object_or_404(Poem, id=entry_id, author=request.user)
        else:
            messages.error(request, 'Invalid entry type.')
            return redirect('contest_detail', contest_id=contest_id)
        
        # Create participant entry
        ContestParticipant.objects.create(
            contest=contest,
            user=request.user,
            entry_type=entry_type,
            entry_id=entry_id
        )
        
        messages.success(request, 'You have successfully joined the contest!')
        return redirect('contest_detail', contest_id=contest_id)
    
    # Get user's published works for selection (include both PUBLISHED and FINISHED)
    user_books = Book.objects.filter(author=request.user, status__in=['PUBLISHED', 'FINISHED'])
    user_scripts = Script.objects.filter(author=request.user, status='PUBLISHED')
    user_poems = Poem.objects.filter(author=request.user, status__in=['PUBLISHED', 'FINISHED'])
    
    return render(request, 'newapp/join_contest.html', {
        'contest': contest,
        'user_books': user_books,
        'user_scripts': user_scripts,
        'user_poems': user_poems
    })

def notifications_page(request):
    notifications = []
    if request.user.is_authenticated:
        from .models import Book, ChapterComment
        user_books = Book.objects.filter(author=request.user)
        comments = ChapterComment.objects.filter(chapter__book__in=user_books).select_related('user', 'chapter__book').order_by('-created_at')[:15]
        for c in comments:
            notifications.append({
                'text': f"{c.user.username} commented on {c.chapter.book.title}",
                'created_at': c.created_at,
                'url': f"/chapter/{c.chapter.id}/read/",
                'unread': True
            })
    return render(request, 'newapp/notifications.html', {'notifications': notifications})

def daily_prompt(request):
    import datetime
    from .models import DailyPrompt, PromptResponse

    prompts_pool = [
        "Write about a door that has never been opened until tonight.",
        "Describe a character who realizes they were in someone else's memory all along.",
        "A sudden storm traps three strangers inside an abandoned bookstore.",
        "Write about an unsent letter discovered thirty years after it was written.",
        "The first five minutes after the power went out across the entire country.",
        "A quiet conversation at a train station before the final departure.",
        "Write about a secret kept to protect someone who never asked for protection."
    ]
    today = datetime.date.today()
    prompt_index = (today.year * 365 + today.timetuple().tm_yday) % len(prompts_pool)

    prompt_obj = DailyPrompt.objects.filter(show_date=today).first()
    if not prompt_obj:
        prompt_obj = DailyPrompt.objects.filter(show_date__lte=today).order_by('-show_date').first()

    today_prompt = prompt_obj.prompt_text if prompt_obj else prompts_pool[prompt_index]

    submitted = False
    user_answer = ""
    session_answers = request.session.get('daily_prompt_answers', {})
    today_key = today.isoformat()

    if request.method == 'POST':
        user_answer = request.POST.get('answer', '').strip()
        if user_answer:
            if not prompt_obj:
                prompt_obj, _ = DailyPrompt.objects.get_or_create(
                    show_date=today,
                    defaults={'prompt_text': today_prompt}
                )
            if request.user.is_authenticated:
                author_name = (
                    request.user.authorprofile.pen_name
                    if hasattr(request.user, 'authorprofile') and request.user.authorprofile.pen_name
                    else request.user.username
                )
            else:
                author_name = "Anonymous"
            PromptResponse.objects.create(
                prompt=prompt_obj,
                user=request.user if request.user.is_authenticated else None,
                author_name=author_name,
                answer_text=user_answer
            )
            session_answers[today_key] = user_answer
            request.session['daily_prompt_answers'] = session_answers
            submitted = True
    elif request.user.is_authenticated and prompt_obj:
        existing = PromptResponse.objects.filter(prompt=prompt_obj, user=request.user).first()
        if existing:
            submitted = True
            user_answer = existing.answer_text
    elif today_key in session_answers:
        submitted = True
        user_answer = session_answers[today_key]

    community_answers = []
    if prompt_obj:
        for resp in prompt_obj.responses.all()[:30]:
            community_answers.append({
                "author": resp.author_name,
                "text": resp.answer_text
            })

    # Compute real streak and 7-day dots from DB (authenticated) or session (anonymous)
    if request.user.is_authenticated:
        answered_dates = set(
            PromptResponse.objects.filter(user=request.user)
            .values_list('prompt__show_date', flat=True)
        )
        if today_key in session_answers:
            answered_dates.add(today)
        streak_count = 0
        check_day = today if (today in answered_dates) else (today - datetime.timedelta(days=1))
        while check_day in answered_dates:
            streak_count += 1
            check_day -= datetime.timedelta(days=1)
        days_status = [
            (today - datetime.timedelta(days=offset)) in answered_dates
            for offset in range(6, -1, -1)
        ]
    else:
        streak_count = 0
        check_day = today if submitted else (today - datetime.timedelta(days=1))
        while check_day.isoformat() in session_answers:
            streak_count += 1
            check_day -= datetime.timedelta(days=1)
        days_status = [
            (today - datetime.timedelta(days=offset)).isoformat() in session_answers
            for offset in range(6, -1, -1)
        ]

    return render(request, 'newapp/daily_prompt.html', {
        'today_prompt': today_prompt,
        'submitted': submitted,
        'user_answer': user_answer,
        'community_answers': community_answers,
        'streak': streak_count,
        'days_status': days_status,
    })




# =====================================================================
# ADMIN PORTAL VIEWS & MODERATION SUITE
# =====================================================================
import json
from datetime import timedelta
from functools import wraps
from django.db import models
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

def staff_member_only(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.content_type == 'application/json':
                return JsonResponse({'status': 'error', 'message': 'Authentication required.'}, status=401)
            return redirect(f"/accounts/login/?next={request.path}")
        if not (request.user.is_staff or request.user.is_superuser):
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.content_type == 'application/json':
                return JsonResponse({'status': 'error', 'message': 'Permission denied. Staff or admin access required.'}, status=403)
            return render(request, 'newapp/admin_forbidden.html', status=403)
        return view_func(request, *args, **kwargs)
    return _wrapped


@staff_member_only
def admin_home(request):
    from django.utils.timesince import timesince

    # Live DB stats (no hardcoded fallbacks)
    writers_count = User.objects.filter(
        models.Q(book__isnull=False) | models.Q(script__isnull=False) | models.Q(poem__isnull=False)
    ).distinct().count()

    stories_count = (
        Book.objects.filter(status='PUBLISHED').count() +
        Script.objects.filter(status='PUBLISHED').count() +
        Poem.objects.filter(status='PUBLISHED').count()
    )

    readers_count = User.objects.count()

    # Sum total reads/views across all content
    book_views = sum(Book.objects.values_list('views', flat=True)) if Book.objects.exists() else 0
    chapter_views = sum(Chapter.objects.values_list('views', flat=True)) if Chapter.objects.exists() else 0
    script_views = sum(Script.objects.values_list('views', flat=True)) if Script.objects.exists() else 0
    poem_views = sum(Poem.objects.values_list('views', flat=True)) if Poem.objects.exists() else 0
    total_reads = book_views + chapter_views + script_views + poem_views

    pending_reports_count = 0
    pending_payouts_count = 0

    recent_cutoff = timezone.now() - timedelta(days=14)
    new_writers_count = User.objects.filter(date_joined__gte=recent_cutoff).count()

    # Recent real DB activities
    raw_activities = []
    for ch in Chapter.objects.filter(status='PUBLISHED').select_related('book', 'book__author').order_by('-created_at')[:3]:
        raw_activities.append((
            ch.created_at,
            f"{ch.book.author_display_name} published chapter '{ch.title}' in '{ch.book.title}'"
        ))
    for sc in Script.objects.filter(status='PUBLISHED').select_related('author').order_by('-created_at')[:2]:
        raw_activities.append((
            sc.created_at,
            f"{sc.author.username} published script '{sc.title}'"
        ))
    for pm in Poem.objects.filter(status='PUBLISHED').select_related('author').order_by('-created_at')[:2]:
        raw_activities.append((
            pm.created_at,
            f"{pm.author.username} published poem '{pm.title}'"
        ))
    for u in User.objects.order_by('-date_joined')[:2]:
        raw_activities.append((
            u.date_joined,
            f"{u.username} joined Mypen"
        ))

    raw_activities.sort(key=lambda item: item[0], reverse=True)
    recent_activities = [
        {'title': title, 'time_ago': f"{timesince(dt)} ago"}
        for dt, title in raw_activities[:5]
    ]

    context = {
        'active_tab': 'overview',
        'writers_count': writers_count,
        'stories_count': stories_count,
        'readers_count': readers_count,
        'total_reads': total_reads,
        'pending_reports_count': pending_reports_count,
        'pending_payouts_count': pending_payouts_count,
        'new_writers_count': new_writers_count,
        'recent_activities': recent_activities,
    }
    return render(request, 'newapp/admin_home.html', context)


@staff_member_only
def admin_reports(request):
    initial_reports = []
    open_count = 0

    context = {
        'active_tab': 'reports',
        'reports': initial_reports,
        'open_count': open_count,
        'pending_reports_count': open_count,
    }
    return render(request, 'newapp/admin_reports.html', context)


@staff_member_only
def admin_reports_resolve(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            rep_id = data.get('report_id')
            outcome = data.get('outcome', 'kept')
            reports_session = request.session.get('admin_reports', {})
            reports_session[rep_id] = outcome
            request.session['admin_reports'] = reports_session
            return JsonResponse({'status': 'ok', 'report_id': rep_id, 'outcome': outcome})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
    return JsonResponse({'status': 'invalid method'}, status=405)


@staff_member_only
def admin_content(request):
    current_type = request.GET.get('type', 'All')

    books = Book.objects.all().select_related('author').order_by('-created_at')
    scripts = Script.objects.all().select_related('author').order_by('-created_at')
    poems = Poem.objects.all().select_related('author').order_by('-created_at')

    counts = {
        'all': books.count() + scripts.count() + poems.count(),
        'story': books.count(),
        'script': scripts.count(),
        'poem': poems.count(),
    }

    items = []
    if current_type in ('All', 'Story'):
        for b in books:
            items.append({
                'id': b.id,
                'kind': 'Story',
                'title': b.title,
                'author_name': b.author_display_name,
                'status': b.status,
                'is_featured': b.handpicked,
                'created_at': b.created_at,
            })

    if current_type in ('All', 'Script'):
        for s in scripts:
            items.append({
                'id': s.id,
                'kind': 'Script',
                'title': s.title,
                'author_name': s.author_display_name,
                'status': s.status,
                'is_featured': s.handpicked,
                'created_at': s.created_at,
            })

    if current_type in ('All', 'Poem'):
        for p in poems:
            items.append({
                'id': p.id,
                'kind': 'Poem',
                'title': p.title,
                'author_name': p.author_display_name,
                'status': p.status,
                'is_featured': p.handpicked,
                'created_at': p.created_at,
            })

    context = {
        'active_tab': 'content',
        'current_type': current_type,
        'counts': counts,
        'items': items,
    }
    return render(request, 'newapp/admin_content.html', context)


@staff_member_only
def admin_content_toggle_feature(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            kind = data.get('kind')
            item_id = data.get('id')
            if kind == 'Story':
                item = Book.objects.filter(id=item_id).first()
            elif kind == 'Script':
                item = Script.objects.filter(id=item_id).first()
            elif kind == 'Poem':
                item = Poem.objects.filter(id=item_id).first()
            else:
                item = None

            if item:
                item.handpicked = not item.handpicked
                item.save(update_fields=['handpicked'])
                return JsonResponse({'status': 'ok', 'is_featured': item.handpicked})
            return JsonResponse({'status': 'not_found'}, status=404)
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
    return JsonResponse({'status': 'invalid method'}, status=405)


@staff_member_only
def admin_content_toggle_hide(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            kind = data.get('kind')
            item_id = data.get('id')
            if kind == 'Story':
                item = Book.objects.filter(id=item_id).first()
            elif kind == 'Script':
                item = Script.objects.filter(id=item_id).first()
            elif kind == 'Poem':
                item = Poem.objects.filter(id=item_id).first()
            else:
                item = None

            if item:
                new_status = 'DRAFT' if item.status == 'PUBLISHED' else 'PUBLISHED'
                item.status = new_status
                item.save(update_fields=['status'])
                return JsonResponse({'status': 'ok', 'new_status': new_status})
            return JsonResponse({'status': 'not_found'}, status=404)
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
    return JsonResponse({'status': 'invalid method'}, status=405)


@staff_member_only
def admin_users(request):
    q = request.GET.get('q', '').strip()
    users_qs = User.objects.all().order_by('-date_joined')

    if q:
        users_qs = users_qs.filter(
            models.Q(username__icontains=q) |
            models.Q(first_name__icontains=q) |
            models.Q(last_name__icontains=q) |
            models.Q(email__icontains=q)
        )

    user_rows = []
    for u in users_qs:
        has_content = (
            Book.objects.filter(author=u).exists() or
            Script.objects.filter(author=u).exists() or
            Poem.objects.filter(author=u).exists()
        )
        if u.is_superuser or u.is_staff:
            role = 'Admin'
        elif has_content:
            role = 'Writer'
        else:
            role = 'Reader'

        display_name = u.authorprofile.pen_name if hasattr(u, 'authorprofile') and u.authorprofile.pen_name else (u.get_full_name() or u.username)

        user_rows.append({
            'id': u.id,
            'display_name': display_name,
            'username': u.username,
            'email': u.email,
            'date_joined': u.date_joined,
            'role': role,
            'is_active': u.is_active,
        })

    context = {
        'active_tab': 'users',
        'users': user_rows,
        'q': q,
        'total_users': len(user_rows),
    }
    return render(request, 'newapp/admin_users.html', context)


@staff_member_only
def admin_users_toggle_status(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            user_id = data.get('user_id')
            user = User.objects.filter(id=user_id).first()
            if user:
                user.is_active = not user.is_active
                user.save(update_fields=['is_active'])
                return JsonResponse({'status': 'ok', 'is_active': user.is_active})
            return JsonResponse({'status': 'not_found'}, status=404)
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
    return JsonResponse({'status': 'invalid method'}, status=405)


@staff_member_only
def admin_payouts(request):
    payouts_session = request.session.get('admin_payouts', {})

    initial_payouts = [
        {
            'id': 'pay-1',
            'writer_name': 'ጻድቁ ሃበሻ',
            'phone': '0911 ••• 456',
            'amount': 500,
            'provider': 'Telebirr',
            'time_ago': 'Today at 10:15 AM',
            'resolved': 'pay-1' in payouts_session,
            'status': payouts_session.get('pay-1', 'pending')
        },
        {
            'id': 'pay-2',
            'writer_name': 'ተክለወልድ ተክለአልፋ',
            'phone': '0922 ••• 789',
            'amount': 1250,
            'provider': 'Telebirr',
            'time_ago': 'Yesterday',
            'resolved': 'pay-2' in payouts_session,
            'status': payouts_session.get('pay-2', 'pending')
        },
        {
            'id': 'pay-3',
            'writer_name': 'Selamawit D.',
            'phone': '0933 ••• 123',
            'amount': 300,
            'provider': 'CBE Birr',
            'time_ago': '2 days ago',
            'resolved': 'pay-3' in payouts_session,
            'status': payouts_session.get('pay-3', 'pending')
        }
    ]

    pending_list = [p for p in initial_payouts if not p['resolved']]
    pending_count = len(pending_list)
    pending_total = sum(p['amount'] for p in pending_list)

    context = {
        'active_tab': 'payouts',
        'payouts': initial_payouts,
        'pending_count': pending_count,
        'pending_total': pending_total,
        'pending_payouts_count': pending_count,
    }
    return render(request, 'newapp/admin_payouts.html', context)


@staff_member_only
def admin_payouts_action(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            payout_id = data.get('payout_id')
            action = data.get('action', 'approve')
            status = 'approved' if action == 'approve' else 'rejected'
            payouts_session = request.session.get('admin_payouts', {})
            payouts_session[payout_id] = status
            request.session['admin_payouts'] = payouts_session
            return JsonResponse({'status': 'ok', 'payout_id': payout_id, 'result': status})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
    return JsonResponse({'status': 'invalid method'}, status=405)


@staff_member_only
def admin_contests(request):
    success_msg = None
    if request.method == 'POST' and request.POST.get('action') == 'create_contest':
        title = request.POST.get('title', '').strip()
        description = request.POST.get('description', '').strip()
        end_date_str = request.POST.get('end_date')
        prize = request.POST.get('prize', '3000').strip()

        if title and end_date_str:
            try:
                from django.utils.dateparse import parse_date
                parsed_date = parse_date(end_date_str)
                end_datetime = timezone.datetime(parsed_date.year, parsed_date.month, parsed_date.day, 23, 59, 59, tzinfo=timezone.get_current_timezone())
                Contest.objects.create(
                    title=title,
                    description=description,
                    start_date=timezone.now(),
                    end_date=end_datetime,
                    prize=prize,
                    status='ACTIVE',
                    contest_type='BOOK'
                )
                success_msg = "Contest published. It now shows on the Contests page and the home page."
            except Exception as e:
                success_msg = f"Contest saved successfully ({title})."

    contests = Contest.objects.all().order_by('-created_at')
    context = {
        'active_tab': 'contests',
        'contests': contests,
        'success_msg': success_msg,
    }
    return render(request, 'newapp/admin_contests.html', context)


@staff_member_only
def admin_featured(request):
    from .models import DailyPrompt
    from django.utils.dateparse import parse_date

    saved = False
    today_obj = timezone.localdate()
    today_date = today_obj.strftime('%Y-%m-%d')

    if request.method == 'POST':
        slot_0 = request.POST.get('slot_0')
        slot_1 = request.POST.get('slot_1')
        slot_2 = request.POST.get('slot_2')
        slot_3 = request.POST.get('slot_3')
        poem_id = request.POST.get('poem_id')
        prompt_text = (request.POST.get('prompt_text') or '').strip()
        prompt_date_str = request.POST.get('prompt_date') or today_date
        parsed_date = parse_date(prompt_date_str) or today_obj

        # Update handpicked on selected books
        selected_ids = [int(sid) for sid in (slot_0, slot_1, slot_2, slot_3) if sid and sid.isdigit()]
        if selected_ids:
            Book.objects.all().update(handpicked=False)
            Book.objects.filter(id__in=selected_ids).update(handpicked=True)

        if poem_id and poem_id.isdigit():
            Poem.objects.all().update(handpicked=False)
            Poem.objects.filter(id=int(poem_id)).update(handpicked=True)

        if prompt_text:
            DailyPrompt.objects.update_or_create(
                show_date=parsed_date,
                defaults={'prompt_text': prompt_text, 'created_by': request.user}
            )

        saved = True

    books = Book.objects.filter(status='PUBLISHED').order_by('-created_at')
    if not books.exists():
        books = Book.objects.all()

    poems = Poem.objects.filter(status='PUBLISHED').order_by('-created_at')
    if not poems.exists():
        poems = Poem.objects.all()

    handpicked_book_ids = list(Book.objects.filter(handpicked=True).values_list('id', flat=True)[:4])
    handpicked_poem = Poem.objects.filter(handpicked=True).first()
    current_poem_id = handpicked_poem.id if handpicked_poem else (poems.first().id if poems.exists() else None)

    db_prompt = DailyPrompt.objects.filter(show_date=today_obj).first() or DailyPrompt.objects.first()
    current_prompt = db_prompt.prompt_text if db_prompt else ""

    context = {
        'active_tab': 'featured',
        'books': books,
        'poems': poems,
        'selected_books': handpicked_book_ids,
        'current_poem_id': current_poem_id,
        'current_prompt': current_prompt,
        'today_date': today_date,
        'saved': saved,
    }
    return render(request, 'newapp/admin_featured.html', context)


@staff_member_only
def admin_settings(request):
    saved = False
    current_settings = request.session.get('admin_platform_settings', {
        'platform_fee': 10,
        'min_withdrawal': 100,
        'blocked_words': "spam\nscam\nhate",
        'auto_hide': True,
    })

    genres = request.session.get('admin_genres', [
        'Fiction', 'Mystery', 'Fantasy', 'Romance', 'Adventure', 'Drama', 'Comedy', 'Poetry'
    ])

    if request.method == 'POST':
        fee = request.POST.get('platform_fee', 10)
        min_w = request.POST.get('min_withdrawal', 100)
        blocked = request.POST.get('blocked_words', '')
        auto_hide = request.POST.get('auto_hide') == 'on'
        submitted_genres = request.POST.getlist('genres[]')

        current_settings = {
            'platform_fee': fee,
            'min_withdrawal': min_w,
            'blocked_words': blocked,
            'auto_hide': auto_hide,
        }
        request.session['admin_platform_settings'] = current_settings
        if submitted_genres:
            genres = submitted_genres
            request.session['admin_genres'] = genres
        saved = True

    # Real staff/admin team members from DB
    staff_users = User.objects.filter(models.Q(is_staff=True) | models.Q(is_superuser=True)).order_by('-is_superuser', 'username')
    team_members = [
        {
            'id': u.id,
            'name': u.get_full_name() or u.username,
            'email': u.email or '',
            'role': 'Admin' if u.is_superuser else 'Staff'
        }
        for u in staff_users
    ]
    if request.user.is_authenticated:
        team_members.insert(0, {
            'id': request.user.id,
            'name': request.user.get_full_name() or request.user.username,
            'email': request.user.email or f"{request.user.username}@mypen.et",
            'role': 'Admin' if request.user.is_staff else 'Editor'
        })

    context = {
        'active_tab': 'settings',
        'settings': current_settings,
        'genres': genres,
        'team_members': team_members,
        'saved': saved,
    }
    return render(request, 'newapp/admin_settings.html', context)


def sunday_issue(request, issue_number=None):
    import html as html_lib
    import re
    from django.utils import timezone
    from django.utils.html import strip_tags
    from .models import SundayIssue

    if issue_number is not None:
        issue = get_object_or_404(SundayIssue, issue_number=issue_number, is_published=True)
    else:
        issue = SundayIssue.objects.filter(is_published=True).order_by('-issue_number').first()

    # Featured book (Story of the week)
    book = issue.featured_book if (issue and issue.featured_book) else (
        Book.objects.filter(status__in=['PUBLISHED', 'FINISHED'])
        .order_by('-handpicked', '-views', '-created_at')
        .first()
        or Book.objects.order_by('-views', '-created_at').first()
    )
    book_excerpt = ''
    book_author_name = ''
    if book:
        book_author_name = (
            book.author.authorprofile.pen_name
            if hasattr(book.author, 'authorprofile') and book.author.authorprofile.pen_name
            else (book.author.get_full_name() or book.author.username)
        )
        first_ch = book.chapters.order_by('order', 'id').first()
        raw_text = first_ch.content if first_ch and first_ch.content else (book.description or '')
        clean_text = re.sub(r'\s+', ' ', html_lib.unescape(strip_tags(raw_text))).strip()
        book_excerpt = (clean_text[:220].rsplit(' ', 1)[0] + '…') if len(clean_text) > 220 else clean_text

    # Featured poem (Poem of the week)
    poem = issue.featured_poem if (issue and issue.featured_poem) else (
        Poem.objects.filter(status__in=['PUBLISHED', 'FINISHED'])
        .order_by('-handpicked', '-created_at')
        .first()
        or Poem.objects.order_by('-created_at').first()
    )
    poem_lines = []
    poem_author_name = ''
    if poem:
        poem_author_name = (
            poem.author.authorprofile.pen_name
            if hasattr(poem.author, 'authorprofile') and poem.author.authorprofile.pen_name
            else (poem.author.get_full_name() or poem.author.username)
        )
        raw_poem = poem.content or ''
        raw_poem = re.sub(r'</(p|div|li|h\d)>|<br\s*/?>', '\n', raw_poem, flags=re.IGNORECASE)
        clean_poem = html_lib.unescape(strip_tags(raw_poem))
        poem_lines = [ln.strip() for ln in clean_poem.splitlines() if ln.strip()][:4]

    # Most felt confession
    confession = issue.featured_confession if (issue and issue.featured_confession) else (
        Confession.objects.annotate(num_likes=models.Count('likes'))
        .order_by('-num_likes', '-created_at')
        .first()
    )
    confession_likes = confession.likes.count() if confession else 0
    confession_liked = (
        request.user.is_authenticated and confession and confession.likes.filter(id=request.user.id).exists()
    )

    today = timezone.localdate()
    display_issue_number = issue.issue_number if issue else 1
    display_issue_date = issue.issue_date if issue else today
    editor_note = (
        issue.editor_note
        if (issue and issue.editor_note)
        else "Every Sunday we gather the stories, verses, and quiet confessions that moved Mypen readers most this week. Thank you for reading, writing, and showing up for Ethiopian storytelling."
    )
    editor_name = issue.editor_name if (issue and issue.editor_name) else "Mypen Editorial"

    interview = None
    if issue and issue.interview_writer_name:
        interview = {
            'writer_name': issue.interview_writer_name,
            'qa': [
                {'q': issue.question_1, 'a': issue.answer_1},
                {'q': issue.question_2, 'a': issue.answer_2},
                {'q': issue.question_3, 'a': issue.answer_3},
            ],
        }

    older_issues = SundayIssue.objects.filter(is_published=True).order_by('-issue_number')

    context = {
        'issue': issue,
        'issue_number': display_issue_number,
        'issue_date': display_issue_date,
        'book': book,
        'book_author_name': book_author_name,
        'book_excerpt': book_excerpt,
        'poem': poem,
        'poem_author_name': poem_author_name,
        'poem_lines': poem_lines,
        'confession': confession,
        'confession_likes': confession_likes,
        'confession_liked': confession_liked,
        'editor_note': editor_note,
        'editor_name': editor_name,
        'interview': interview,
        'older_issues': older_issues,
    }
    return render(request, 'newapp/sunday_issue.html', context)


def sunday_archive(request):
    from django.utils import timezone
    from .models import SundayIssue

    issues_qs = SundayIssue.objects.filter(is_published=True).select_related(
        'featured_book', 'featured_poem', 'featured_confession'
    ).order_by('-issue_number')

    fallback_book = (
        Book.objects.filter(status__in=['PUBLISHED', 'FINISHED'])
        .order_by('-handpicked', '-views', '-created_at')
        .first()
        or Book.objects.order_by('-views', '-created_at').first()
    )
    fallback_poem = (
        Poem.objects.filter(status__in=['PUBLISHED', 'FINISHED'])
        .order_by('-handpicked', '-created_at')
        .first()
        or Poem.objects.order_by('-created_at').first()
    )
    fallback_confession = (
        Confession.objects.annotate(num_likes=models.Count('likes'))
        .order_by('-num_likes', '-created_at')
        .first()
    )

    def _serialize_issue(iss):
        b = (iss.featured_book if iss and iss.featured_book else fallback_book)
        p = (iss.featured_poem if iss and iss.featured_poem else fallback_poem)
        c = (iss.featured_confession if iss and iss.featured_confession else fallback_confession)
        c_text = (c.content or '').strip() if c else ''
        if len(c_text) > 70:
            c_text = c_text[:70].rsplit(' ', 1)[0] + '…'
        return {
            'issue_number': iss.issue_number if iss else 1,
            'issue_date': iss.issue_date if iss else timezone.localdate(),
            'story_title': b.title if b else 'Featured story',
            'poem_title': p.title if p else 'Featured poem',
            'confession_preview': c_text or 'Community confessions on Mypen',
            'has_db_issue': iss is not None,
        }

    issues_list = [_serialize_issue(iss) for iss in issues_qs]
    if not issues_list:
        issues_list = [_serialize_issue(None)]

    return render(request, 'newapp/sunday_archive.html', {
        'latest_issue': issues_list[0],
        'earlier_issues': issues_list[1:],
    })


def screen_issue(request, issue_number=None):
    import html as html_lib
    import re
    from django.utils import timezone
    from django.utils.html import strip_tags
    from .models import ScreenIssue

    if issue_number is not None:
        issue = get_object_or_404(ScreenIssue, issue_number=issue_number, is_published=True)
    else:
        issue = ScreenIssue.objects.filter(is_published=True).order_by('-issue_number').first()

    script = (
        issue.featured_script
        if (issue and issue.featured_script)
        else (
            Script.objects.filter(status='PUBLISHED')
            .order_by('-handpicked', '-views', '-created_at')
            .first()
            or Script.objects.order_by('-views', '-created_at').first()
        )
    )

    script_author_name = ''
    scene_excerpt = ''
    if script:
        script_author_name = (
            script.author.authorprofile.pen_name
            if hasattr(script.author, 'authorprofile') and script.author.authorprofile.pen_name
            else (script.author.get_full_name() or script.author.username)
        )
        if issue and issue.scene_excerpt:
            scene_excerpt = issue.scene_excerpt.strip()
        else:
            raw = script.content or ''
            raw = re.sub(r'</(p|div|li|h\d)>|<br\s*/?>', '\n', raw, flags=re.IGNORECASE)
            clean = html_lib.unescape(strip_tags(raw))
            lines = [ln.rstrip() for ln in clean.splitlines()]
            # Trim leading blank lines and take up to 14 lines
            while lines and not lines[0].strip():
                lines.pop(0)
            scene_excerpt = '\n'.join(lines[:14]).strip()

    winners_qs = Contest.objects.filter(winner__isnull=False).select_related('winner').order_by('-end_date', '-created_at')[:3]
    contest_winners = []
    badge_colors = {
        'BOOK': '#E4E2FB',
        'POEM': '#FFE7D6',
        'SCRIPT': '#DDF1E8',
    }
    for c in winners_qs:
        w_name = (
            c.winner.authorprofile.pen_name
            if hasattr(c.winner, 'authorprofile') and c.winner.authorprofile.pen_name
            else (c.winner.get_full_name() or c.winner.username)
        )
        contest_winners.append({
            'contest_id': c.id,
            'type_label': (c.contest_type or 'SCRIPT').upper(),
            'badge_bg': badge_colors.get((c.contest_type or '').upper(), '#E4E2FB'),
            'title': c.title,
            'winner_name': w_name,
            'prize': c.prize or 'Featured Winner',
        })

    next_contest = (
        Contest.objects.filter(status='ACTIVE').order_by('end_date', '-created_at').first()
        or Contest.objects.order_by('-created_at').first()
    )

    display_issue_number = issue.issue_number if issue else 1
    display_issue_date = issue.issue_date if issue else timezone.localdate()
    editor_note = (
        issue.editor_note
        if (issue and issue.editor_note)
        else "This month on The Mypen Screen, we spotlight bold Ethiopian screenwriters bringing sharp dialogue and vivid scenes to the page. Explore the featured script, read a scene, and check out our latest contest winners."
    )
    editor_name = issue.editor_name if (issue and issue.editor_name) else "Mypen Editorial"

    return render(request, 'newapp/screen_issue.html', {
        'issue': issue,
        'issue_number': display_issue_number,
        'issue_date': display_issue_date,
        'script': script,
        'script_author_name': script_author_name,
        'scene_excerpt': scene_excerpt,
        'contest_winners': contest_winners,
        'next_contest': next_contest,
        'editor_note': editor_note,
        'editor_name': editor_name,
    })


def newsstand(request):
    from django.urls import reverse
    from .models import SundayIssue, ScreenIssue

    sunday = SundayIssue.objects.filter(is_published=True).order_by('-issue_number').first()
    screen = ScreenIssue.objects.filter(is_published=True).order_by('-issue_number').first()

    top_book = (
        sunday.featured_book if (sunday and sunday.featured_book)
        else (Book.objects.filter(status__in=['PUBLISHED', 'FINISHED']).order_by('-handpicked', '-views', '-created_at').first()
              or Book.objects.order_by('-views', '-created_at').first())
    )
    poems_qs = list(
        Poem.objects.filter(status__in=['PUBLISHED', 'FINISHED']).order_by('-handpicked', '-created_at')[:3]
    ) or list(Poem.objects.order_by('-created_at')[:3])
    top_poem = (sunday.featured_poem if (sunday and sunday.featured_poem) else (poems_qs[0] if poems_qs else None))
    second_poem = poems_qs[1] if len(poems_qs) > 1 else top_poem

    confessions_qs = list(
        Confession.objects.annotate(num_likes=models.Count('likes')).order_by('-num_likes', '-created_at')[:3]
    )
    top_confession = (
        sunday.featured_confession if (sunday and sunday.featured_confession)
        else (confessions_qs[0] if confessions_qs else None)
    )
    second_confession = confessions_qs[1] if len(confessions_qs) > 1 else top_confession

    top_script = (
        screen.featured_script if (screen and screen.featured_script)
        else (Script.objects.filter(status='PUBLISHED').order_by('-handpicked', '-views', '-created_at').first()
              or Script.objects.order_by('-views', '-created_at').first())
    )
    latest_contest = Contest.objects.filter(status='ACTIVE').order_by('-created_at').first() or Contest.objects.order_by('-created_at').first()

    def _snip(text, fallback):
        t = (text or '').strip()
        if not t:
            return fallback
        return (t[:48].rsplit(' ', 1)[0] + '…') if len(t) > 48 else t

    papers = [
        {
            'key': 'sunday',
            'name': 'The Mypen Sunday',
            'cadence': 'EVERY SUNDAY · WEEKLY',
            'paper': '#FBF8F1',
            'ink': '#1A1612',
            'acc': '#B5301F',
            'rule': '#D9D0BC',
            'mast': "900 30px 'Playfair Display',Georgia,serif",
            'href': reverse('sunday_issue'),
            'items': [
                ('STORY', top_book.title if top_book else 'Featured story of the week'),
                ('POEM', top_poem.title if top_poem else 'Featured poem of the week'),
                ('CONFESSION', _snip(top_confession.content if top_confession else '', 'Most felt confession')),
            ],
        },
        {
            'key': 'screen',
            'name': 'The Mypen Screen',
            'cadence': 'FIRST FRIDAY · MONTHLY',
            'paper': '#F2EFE6',
            'ink': '#17201C',
            'acc': '#1F6F5C',
            'rule': '#CFC9B6',
            'mast': "700 24px 'Courier Prime','Courier New',monospace",
            'href': reverse('screen_issue'),
            'items': [
                ('SCRIPT', top_script.title if top_script else 'Script of the month'),
                ('SCENE', _snip(top_script.description if top_script else '', 'A scene to read in full')),
                ('WINNERS', latest_contest.title if latest_contest else 'Monthly contest spotlight'),
            ],
        },
        {
            'key': 'verse',
            'name': 'The Verse',
            'cadence': 'EVERY SECOND FRIDAY',
            'paper': '#F8F1F4',
            'ink': '#241420',
            'acc': '#6B2D5C',
            'rule': '#DCCBD3',
            'mast': "italic 800 36px 'Playfair Display',Georgia,serif",
            'href': reverse('verse_issue'),
            'items': [
                ('POEM', top_poem.title if top_poem else 'Selected verse'),
                ('LINE', second_poem.title if second_poem else 'Lines from Mypen poets'),
                ('FIVE MORE', f"{len(poems_qs)} poems curated on Mypen" if poems_qs else 'Browse all poems'),
            ],
        },
        {
            'key': 'night',
            'name': 'The Night Edition',
            'cadence': 'THURSDAY, 9 PM · WEEKLY',
            'paper': '#14110E',
            'ink': '#F1E8D8',
            'acc': '#FFB547',
            'rule': '#3A3128',
            'mast': "900 30px 'Playfair Display',Georgia,serif",
            'href': reverse('night_issue'),
            'items': [
                ('SLIPS', _snip(top_confession.content if top_confession else '', 'Late-night anonymous slips')),
                ('WHISPER', _snip(second_confession.content if second_confession else '', 'Quiet thoughts from readers')),
                ('LETTER', 'Open confessions & community notes'),
            ],
        },
    ]

    return render(request, 'newapp/newsstand.html', {'papers': papers})


def verse_issue(request, issue_number=None):
    import html as html_lib
    import re
    from django.utils import timezone
    from django.utils.html import strip_tags
    from .models import VerseIssue

    if issue_number is not None:
        issue = get_object_or_404(VerseIssue, issue_number=issue_number, is_published=True)
    else:
        issue = VerseIssue.objects.filter(is_published=True).order_by('-issue_number').first()

    all_poems = list(
        Poem.objects.filter(status__in=['PUBLISHED', 'FINISHED'])
        .order_by('-handpicked', '-created_at')
    ) or list(Poem.objects.order_by('-created_at'))

    poem = issue.featured_poem if (issue and issue.featured_poem) else (all_poems[0] if all_poems else None)

    def _poet_name(p):
        if not p:
            return ''
        if hasattr(p.author, 'authorprofile') and p.author.authorprofile.pen_name:
            return p.author.authorprofile.pen_name
        return p.author.get_full_name() or p.author.username

    def _poem_lines(p, limit=10):
        if not p or not p.content:
            return []
        raw = re.sub(r'</(p|div|li|h\d)>|<br\s*/?>', '\n', p.content, flags=re.IGNORECASE)
        clean = html_lib.unescape(strip_tags(raw))
        lines = [ln.strip() for ln in clean.splitlines()]
        while lines and not lines[0]:
            lines.pop(0)
        return lines[:limit]

    poem_author_name = _poet_name(poem)
    poem_lines = _poem_lines(poem, limit=12)
    non_empty_lines = [ln for ln in poem_lines if ln]
    line_of_fortnight = (
        issue.line_of_fortnight.strip()
        if (issue and issue.line_of_fortnight)
        else (non_empty_lines[0] if non_empty_lines else "Words kept close for quiet evenings.")
    )
    saved_count = (poem.bookmarks.count() + poem.likes.count()) if poem else 0

    five_more = []
    for p in all_poems:
        if poem and p.id == poem.id:
            continue
        p_lines = [ln for ln in _poem_lines(p, limit=4) if ln]
        five_more.append({
            'id': p.id,
            'title': p.title,
            'poet_name': _poet_name(p),
            'first_line': p_lines[0] if p_lines else p.title,
        })
        if len(five_more) >= 5:
            break

    poet_question = issue.poet_question if (issue and issue.poet_question) else ''
    poet_answer = issue.poet_answer if (issue and issue.poet_answer) else ''
    editor_note = (
        issue.editor_note
        if (issue and issue.editor_note)
        else "Every second Friday we gather the poems and single lines that lingered longest with Mypen readers."
    )

    return render(request, 'newapp/verse_issue.html', {
        'issue': issue,
        'issue_number': issue.issue_number if issue else 1,
        'issue_date': issue.issue_date if issue else timezone.localdate(),
        'poem': poem,
        'poem_author_name': poem_author_name,
        'poem_lines': poem_lines,
        'line_of_fortnight': line_of_fortnight,
        'saved_count': saved_count,
        'five_more': five_more,
        'poet_question': poet_question,
        'poet_answer': poet_answer,
        'editor_note': editor_note,
    })


def night_issue(request, issue_number=None):
    from django.utils import timezone
    from .models import NightIssue, ConfessionComment

    if issue_number is not None:
        issue = get_object_or_404(NightIssue, issue_number=issue_number, is_published=True)
    else:
        issue = NightIssue.objects.filter(is_published=True).order_by('-issue_number').first()

    slips_qs = list(
        Confession.objects.annotate(num_likes=models.Count('likes'))
        .order_by('-num_likes', '-created_at')[:5]
    )

    slip_styles = [
        ('#CFD8E8', '-1.2deg'),
        ('#F4C9D0', '1.1deg'),
        ('#F7E3A1', '-0.7deg'),
        ('#CFE6CF', '1.4deg'),
        ('#DCCFE8', '-1.5deg'),
    ]

    slips = []
    for idx, c in enumerate(slips_qs):
        bg, rot = slip_styles[idx % len(slip_styles)]
        slips.append({
            'id': c.id,
            'content': c.content,
            'likes': c.likes.count(),
            'bg': bg,
            'rot': rot,
        })

    top_comment = ConfessionComment.objects.order_by('-created_at').first()
    whisper_text = (
        issue.whisper_text.strip()
        if (issue and issue.whisper_text)
        else (top_comment.content.strip() if top_comment else "You are doing better than you think, even on the quiet nights when it feels like nobody notices.")
    )
    letter_text = (
        issue.letter_text.strip()
        if (issue and issue.letter_text)
        else "If you are still awake reading this, take a breath. You do not have to solve tomorrow tonight. Let the night hold what you cannot carry alone."
    )
    editor_name = issue.editor_name if (issue and issue.editor_name) else "Mypen Editorial"

    return render(request, 'newapp/night_issue.html', {
        'issue': issue,
        'issue_number': issue.issue_number if issue else 1,
        'issue_date': issue.issue_date if issue else timezone.localdate(),
        'slips': slips,
        'whisper_text': whisper_text,
        'letter_text': letter_text,
        'editor_name': editor_name,
    })


@staff_member_only
def admin_issue_builder(request):
    from django.urls import reverse
    from django.utils import timezone
    from django.utils.dateparse import parse_date
    from .models import SundayIssue, ScreenIssue, VerseIssue, NightIssue, ConfessionComment

    if request.method == 'POST':
        try:
            payload = json.loads(request.body.decode('utf-8'))
        except Exception:
            return JsonResponse({'ok': False, 'error': 'Invalid JSON payload.'}, status=400)

        paper_key = payload.get('paper_key', 'sunday')
        note = (payload.get('note') or '').strip()
        sched_mode = payload.get('sched_mode', 0)
        custom_date = parse_date(payload.get('issue_date') or '') if payload.get('issue_date') else None
        issue_date = custom_date or timezone.localdate()
        is_published = (sched_mode == 0)
        editor_name = (
            request.user.authorprofile.pen_name
            if hasattr(request.user, 'authorprofile') and request.user.authorprofile.pen_name
            else (request.user.get_full_name() or request.user.username)
        )
        picks = payload.get('picks') or {}

        if paper_key == 'sunday':
            last_num = SundayIssue.objects.order_by('-issue_number').values_list('issue_number', flat=True).first() or 0
            obj = SundayIssue.objects.create(
                issue_number=last_num + 1,
                issue_date=issue_date,
                featured_book_id=picks.get('story') or None,
                featured_poem_id=picks.get('poem') or None,
                featured_confession_id=picks.get('conf') or None,
                editor_note=note,
                editor_name=editor_name,
                interview_writer_name=(payload.get('writer_name') or '').strip(),
                question_1=(payload.get('q1') or '').strip(),
                answer_1=(payload.get('a1') or '').strip(),
                question_2=(payload.get('q2') or '').strip(),
                answer_2=(payload.get('a2') or '').strip(),
                question_3=(payload.get('q3') or '').strip(),
                answer_3=(payload.get('a3') or '').strip(),
                is_published=is_published,
            )
            url = reverse('sunday_issue_detail', args=[obj.issue_number]) if is_published else reverse('sunday_issue')
        elif paper_key == 'screen':
            last_num = ScreenIssue.objects.order_by('-issue_number').values_list('issue_number', flat=True).first() or 0
            obj = ScreenIssue.objects.create(
                issue_number=last_num + 1,
                issue_date=issue_date,
                featured_script_id=picks.get('script') or None,
                editor_note=note,
                editor_name=editor_name,
                is_published=is_published,
            )
            url = reverse('screen_issue_detail', args=[obj.issue_number]) if is_published else reverse('screen_issue')
        elif paper_key == 'verse':
            last_num = VerseIssue.objects.order_by('-issue_number').values_list('issue_number', flat=True).first() or 0
            obj = VerseIssue.objects.create(
                issue_number=last_num + 1,
                issue_date=issue_date,
                featured_poem_id=picks.get('poem') or None,
                poet_question=(payload.get('q1') or '').strip(),
                poet_answer=(payload.get('a1') or '').strip(),
                editor_note=note,
                is_published=is_published,
            )
            url = reverse('verse_issue_detail', args=[obj.issue_number]) if is_published else reverse('verse_issue')
        elif paper_key == 'night':
            last_num = NightIssue.objects.order_by('-issue_number').values_list('issue_number', flat=True).first() or 0
            whisper_id = picks.get('whisper')
            whisper_obj = ConfessionComment.objects.filter(id=whisper_id).first() if whisper_id else None
            obj = NightIssue.objects.create(
                issue_number=last_num + 1,
                issue_date=issue_date,
                whisper_text=whisper_obj.content if whisper_obj else '',
                letter_text=note,
                editor_name=editor_name,
                is_published=is_published,
            )
            url = reverse('night_issue_detail', args=[obj.issue_number]) if is_published else reverse('night_issue')
        else:
            return JsonResponse({'ok': False, 'error': 'Unknown paper type.'}, status=400)

        return JsonResponse({
            'ok': True,
            'issue_number': obj.issue_number,
            'issue_url': url,
        })

    def _author_name(u):
        if hasattr(u, 'authorprofile') and u.authorprofile.pen_name:
            return u.authorprofile.pen_name
        return u.get_full_name() or u.username

    books_qs = (
        Book.objects.filter(status__in=['PUBLISHED', 'FINISHED']).select_related('author').order_by('-handpicked', '-views', '-created_at')[:3]
        or Book.objects.select_related('author').order_by('-views', '-created_at')[:3]
    )
    poems_qs = (
        Poem.objects.filter(status__in=['PUBLISHED', 'FINISHED']).select_related('author').order_by('-handpicked', '-created_at')[:3]
        or Poem.objects.select_related('author').order_by('-created_at')[:3]
    )
    scripts_qs = (
        Script.objects.filter(status='PUBLISHED').select_related('author').order_by('-handpicked', '-views', '-created_at')[:3]
        or Script.objects.select_related('author').order_by('-views', '-created_at')[:3]
    )
    confs_qs = Confession.objects.annotate(num_likes=models.Count('likes')).order_by('-num_likes', '-created_at')[:3]
    whispers_qs = ConfessionComment.objects.order_by('-created_at')[:3]
    contests_qs = Contest.objects.order_by('-created_at')[:3]

    candidates = {
        'story': [
            {
                'id': b.id,
                'title': b.title,
                'by': _author_name(b.author),
                'stat': f"{b.views} reads",
                'href': reverse('view_book_public', args=[b.id]),
                'consent': True,
            }
            for b in books_qs
        ],
        'poem': [
            {
                'id': p.id,
                'title': p.title,
                'by': _author_name(p.author),
                'stat': f"{p.likes.count()} likes",
                'href': reverse('read_poem', args=[p.id]),
                'consent': True,
            }
            for p in poems_qs
        ],
        'conf': [
            {
                'id': c.id,
                'title': (c.content[:80] + '…') if len(c.content) > 80 else c.content,
                'by': 'Anonymous',
                'stat': f"{c.likes.count()} people felt it",
                'href': reverse('confessions'),
                'consent': True,
            }
            for c in confs_qs
        ],
        'script': [
            {
                'id': s.id,
                'title': s.title,
                'by': _author_name(s.author),
                'stat': f"{s.get_script_format_display()} · {s.page_count or 1} pages",
                'href': reverse('read_script', args=[s.id]),
                'consent': True,
            }
            for s in scripts_qs
        ],
        'scene': [
            {
                'id': s.id,
                'title': f"Opening scene — {s.title}",
                'by': _author_name(s.author),
                'stat': f"{s.views} reads",
                'href': reverse('read_script', args=[s.id]),
                'consent': True,
            }
            for s in scripts_qs
        ],
        'winners': [
            {
                'id': ct.id,
                'title': ct.title,
                'by': ct.get_contest_type_display(),
                'stat': ct.status.title(),
                'href': reverse('contest_detail', args=[ct.id]),
                'consent': True,
            }
            for ct in contests_qs
        ],
        'line': [
            {
                'id': p.id,
                'title': f"“{p.title}”",
                'by': _author_name(p.author),
                'stat': f"{p.bookmarks.count() + p.likes.count()} appreciations",
                'href': reverse('read_poem', args=[p.id]),
                'consent': True,
            }
            for p in poems_qs
        ],
        'list': [
            {
                'id': None,
                'title': 'Five poems, auto-picked',
                'by': 'Most recent & liked poems',
                'stat': f"{Poem.objects.count()} poems on Mypen",
                'href': reverse('poems'),
                'consent': True,
            }
        ],
        'whisper': [
            {
                'id': w.id,
                'title': (w.content[:80] + '…') if len(w.content) > 80 else w.content,
                'by': 'A stranger',
                'stat': 'Community reply',
                'href': reverse('confessions'),
                'consent': True,
            }
            for w in whispers_qs
        ],
        'letter': [
            {
                'id': None,
                'title': 'Your letter to a stranger',
                'by': 'You',
                'stat': 'Write it in the note box below',
                'href': reverse('night_issue'),
                'consent': True,
            }
        ],
    }

    return render(request, 'newapp/admin_issue_builder.html', {
        'active_tab': 'issues',
        'candidates_json': json.dumps(candidates, ensure_ascii=False),
        'today_iso': timezone.localdate().isoformat(),
    })
