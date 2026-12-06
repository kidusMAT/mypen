from django.contrib import admin
from django import forms

from .models import (
    AuthorProfile, Book, Chapter, Confession, ConfessionComment, Contest,
    ContestParticipant, Script, Poem, DailyPrompt, PromptResponse, SundayIssue,
    ScreenIssue, VerseIssue, NightIssue,
)

admin.site.register(AuthorProfile)
admin.site.register(Book)
admin.site.register(Chapter)
admin.site.register(DailyPrompt)
admin.site.register(PromptResponse)
admin.site.register(SundayIssue)
admin.site.register(ScreenIssue)
admin.site.register(VerseIssue)
admin.site.register(NightIssue)

class ContestAdminForm(forms.ModelForm):
    class Meta:
        model = Contest
        fields = '__all__'
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # If editing an existing contest, filter winner choices to only show participants
        if self.instance and self.instance.pk:
            participant_users = self.instance.participants.values_list('user', flat=True)
            self.fields['winner'].queryset = self.fields['winner'].queryset.filter(id__in=participant_users)

@admin.register(Contest)
class ContestAdmin(admin.ModelAdmin):
    form = ContestAdminForm
    list_display = ('title', 'contest_type', 'status', 'participant_count', 'start_date', 'end_date', 'winner', 'winner_phone')
    list_filter = ('status', 'contest_type', 'created_at')
    search_fields = ('title', 'description', 'winner__username')
    readonly_fields = ('participant_count', 'created_at', 'winner_phone')

    def winner_phone(self, obj):
        if obj.winner:
            return getattr(getattr(obj.winner, 'authorprofile', None), 'phone_number', None) or '-'
        return '-'
    winner_phone.short_description = 'Winner Phone'

@admin.register(ContestParticipant)
class ContestParticipantAdmin(admin.ModelAdmin):
    list_display = ('contest', 'user', 'user_phone', 'user_email', 'entry_type', 'joined_at')
    list_filter = ('contest', 'entry_type', 'joined_at')
    search_fields = ('user__username', 'contest__title', 'user__authorprofile__phone_number')
    readonly_fields = ('joined_at',)

    def user_phone(self, obj):
        return getattr(getattr(obj.user, 'authorprofile', None), 'phone_number', None) or '-'
    user_phone.short_description = 'Phone Number'

    def user_email(self, obj):
        return obj.user.email or '-'
    user_email.short_description = 'Email' 

@admin.register(Script)
class ScriptAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'genre', 'status', 'handpicked', 'created_at')
    list_filter = ('status', 'handpicked', 'genre', 'created_at')
    search_fields = ('title', 'author__username', 'genre')

@admin.register(Poem)
class PoemAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'status', 'handpicked', 'created_at')
    list_filter = ('status', 'handpicked', 'created_at')
    search_fields = ('title', 'author__username')


@admin.register(Confession)
class ConfessionAdmin(admin.ModelAdmin):
    list_display = ('id', 'short_content', 'user', 'like_count', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('content', 'user__username')
    readonly_fields = ('created_at', 'like_count')
    filter_horizontal = ('likes',)
    ordering = ('-created_at',)

    @admin.display(description='Confession')
    def short_content(self, obj):
        return obj.content[:80] + ('…' if len(obj.content) > 80 else '')

    @admin.display(description='Likes')
    def like_count(self, obj):
        return obj.likes.count()


@admin.register(ConfessionComment)
class ConfessionCommentAdmin(admin.ModelAdmin):
    list_display = ('id', 'confession', 'user', 'short_content', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('content', 'user__username', 'confession__content')
    readonly_fields = ('created_at',)
    ordering = ('-created_at',)

    @admin.display(description='Comment')
    def short_content(self, obj):
        return obj.content[:80] + ('…' if len(obj.content) > 80 else '')


# Register your models here.
