"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from newapp.views import (
    index, trending, scripts , books , poems, write, write_chapter , create_content, discover, feed, dashboard, earnings, support_writer, payout_view, paid_chapter_view, membership_view, commissions_view, manage_book, add_chapter, save_chapter_ajax, add_chapter_ajax, update_book_metadata_ajax, view_book_public, delete_book, delete_script, delete_poem, read_chapter, about, contact, privacy, terms, toggle_like_chapter, toggle_bookmark_book, toggle_like_book, writing_tips, contests, contest_list, contest_detail, join_contest, write_script, save_script_ajax, create_script_ajax, read_script, read_poem, coming_soon, write_poem, create_poem_ajax, save_poem_ajax, toggle_like_script, toggle_bookmark_script, toggle_like_poem, toggle_bookmark_poem, delete_book_ajax, submit_contest_entry, update_phone_number, reviews_page, movie_detail_page, ajax_add_movie, ajax_add_movie_comment, ajax_rate_movie, ajax_delete_movie_comment, book_review_detail_page, ajax_add_book_review, ajax_add_book_comment, ajax_rate_book_review, ajax_delete_book_comment, ajax_delete_profile_comment, profile_view, edit_profile, add_profile_comment, get_profile_comments_ajax, authors_list, confessions_page, get_confessions_ajax, get_confession_comments_ajax, add_confession_ajax, toggle_like_confession, add_confession_comment_ajax, ajax_delete_confession, ajax_delete_confession_comment, ajax_delete_movie, ajax_delete_book_review, ajax_delete_contest, ajax_upload_cover, ajax_remove_cover, ajax_update_status, write_episode, read_episode, save_episode_ajax, add_episode_ajax, manage_script, ajax_live_search, create_contest, manage_contests, edit_contest, library_view, search_page, notifications_page, daily_prompt,
    admin_home, admin_reports, admin_reports_resolve, admin_content, admin_content_toggle_feature, admin_content_toggle_hide, admin_users, admin_users_toggle_status, admin_payouts, admin_payouts_action, admin_contests, admin_featured, admin_settings, admin_issue_builder, sunday_issue, sunday_archive, screen_issue, newsstand, verse_issue, night_issue
)
from django.views.generic.base import RedirectView


urlpatterns = [
    path('coming-soon/', coming_soon, name='coming_soon'),
    # Admin Portal Suite (under /only_for_me/ before Django admin catch-all)
    path('only_for_me/portal/', admin_home, name='admin_home'),
    path('only_for_me/reports/', admin_reports, name='admin_reports'),
    path('only_for_me/reports/resolve/', admin_reports_resolve, name='admin_reports_resolve'),
    path('only_for_me/content/', admin_content, name='admin_content'),
    path('only_for_me/content/toggle-feature/', admin_content_toggle_feature, name='admin_content_toggle_feature'),
    path('only_for_me/content/toggle-hide/', admin_content_toggle_hide, name='admin_content_toggle_hide'),
    path('only_for_me/users/', admin_users, name='admin_users'),
    path('only_for_me/users/toggle-status/', admin_users_toggle_status, name='admin_users_toggle_status'),
    # path('only_for_me/payouts/', admin_payouts, name='admin_payouts'),
    # path('only_for_me/payouts/action/', admin_payouts_action, name='admin_payouts_action'),
    path('only_for_me/contests/', admin_contests, name='admin_contests'),
    path('only_for_me/featured/', admin_featured, name='admin_featured'),
    path('only_for_me/issues/', admin_issue_builder, name='admin_issue_builder'),
    path('only_for_me/settings/', admin_settings, name='admin_settings'),
    path('only_for_me/', admin.site.urls),
    path('', index, name='index'),
    path('favicon.ico', RedirectView.as_view(url='/static/newapp/images/favicon.svg?v=3', permanent=False)),
    path('discover/', discover, name='discover'),
    path('trending/', trending, name='trending'),
    path('library/', library_view, name='library'),
    path('search/', search_page, name='search'),
    path('notifications/', notifications_page, name='notifications'),
    path('prompt/', daily_prompt, name='daily_prompt'),
    path('daily-prompt/', daily_prompt),
    path('papers/', newsstand, name='newsstand'),
    path('verse/', verse_issue, name='verse_issue'),
    path('verse/<int:issue_number>/', verse_issue, name='verse_issue_detail'),
    path('night/', night_issue, name='night_issue'),
    path('night/<int:issue_number>/', night_issue, name='night_issue_detail'),
    path('sunday/', sunday_issue, name='sunday_issue'),
    path('sunday/archive/', sunday_archive, name='sunday_archive'),
    path('sunday/<int:issue_number>/', sunday_issue, name='sunday_issue_detail'),
    path('screen/', screen_issue, name='screen_issue'),
    path('screen/<int:issue_number>/', screen_issue, name='screen_issue_detail'),
    path('ajax/live-search/', ajax_live_search, name='ajax_live_search'),
    path('feed/', feed, name='feed'),
    path('dashboard/', dashboard, name='dashboard'),
    path('support/', support_writer, name='support_writer'),
    path('support/<str:username>/', support_writer, name='support_writer_user'),
    # FUTURE MONETIZATION (archived in future_monetization/ until licensed)
    # path('earnings/', earnings, name='earnings'),
    # path('payout/', payout_view, name='payout'),
    # path('paid-chapter/', paid_chapter_view, name='paid_chapter'),
    # path('chapter/<int:chapter_id>/unlock/', paid_chapter_view, name='unlock_chapter'),
    # path('membership/', membership_view, name='membership'),
    # path('membership/<str:username>/', membership_view, name='membership_user'),
    # path('commissions/', commissions_view, name='commissions'),
    path('book/<int:book_id>/manage/', manage_book, name='manage_book'),
    path('script/<int:script_id>/manage/', manage_script, name='manage_script'),
    path('book/<int:book_id>/add-chapter/', add_chapter, name='add_chapter'),
    path('ajax/save-chapter/<int:chapter_id>/', save_chapter_ajax, name='save_chapter_ajax'),
    path('ajax/add-chapter/<int:book_id>/', add_chapter_ajax, name='add_chapter_ajax'),
    path('ajax/update-book-metadata/<int:book_id>/', update_book_metadata_ajax, name='update_book_metadata_ajax'),
    path('book/<int:book_id>/view/', view_book_public, name='view_book_public'),
    path('ajax/delete-book/<int:book_id>/', delete_book, name='delete_book'),
    path('chapter/<int:chapter_id>/read/', read_chapter, name='read_chapter'),

    path('poems/', poems, name='poems'),
    path('scripts/', scripts, name='scripts'),
    path('books/', books, name='books'),
    path('write/', write, name='write'),
    path('accounts/', include('allauth.urls')), 
    path('write/new/', create_content, name='create_content'),
    path('chapter/write/<int:chapter_id>/', write_chapter, name='write_chapter'),# This handles everything
    path('script/write/<int:script_id>/', write_script, name='write_script'),
    path('script/read/<int:script_id>/', read_script, name='read_script'),
    path('poem/read/<int:poem_id>/', read_poem, name='read_poem'),
    path('ajax/create-script/', create_script_ajax, name='create_script_ajax'),
    path('ajax/save-script/<int:script_id>/', save_script_ajax, name='save_script_ajax'),
    path('episode/write/<int:episode_id>/', write_episode, name='write_episode'),
    path('episode/read/<int:episode_id>/', read_episode, name='read_episode'),
    path('ajax/add-episode/<int:script_id>/', add_episode_ajax, name='add_episode_ajax'),
    path('ajax/save-episode/<int:episode_id>/', save_episode_ajax, name='save_episode_ajax'),
    path('poem/write/<int:poem_id>/', write_poem, name='write_poem'),
    path('ajax/create-poem/', create_poem_ajax, name='create_poem_ajax'),
    path('ajax/save-poem/<int:poem_id>/', save_poem_ajax, name='save_poem_ajax'),
    path('about/', about, name='about'),
    path('contact/', contact, name='contact'),
    path('privacy/', privacy, name='privacy'),
    path('terms/', terms, name='terms'),
    path('writing-tips/', writing_tips, name='writing_tips'),

    path('contests/', contest_list, name='contest_list'),
    path('contests/manage/', manage_contests, name='manage_contests'),
    path('contests/<int:contest_id>/edit/', edit_contest, name='edit_contest'),
    path('contests/new/', create_contest, name='create_contest'),
    path('contests/<int:contest_id>/', contest_detail, name='contest_detail'),
    path('contests/<int:contest_id>/join/', join_contest, name='join_contest'),
    path('ajax/toggle-like-chapter/<int:chapter_id>/', toggle_like_chapter, name='toggle_like_chapter'),
    path('ajax/toggle-bookmark-book/<int:book_id>/', toggle_bookmark_book, name='toggle_bookmark_book'),
    path('ajax/toggle-like-book/<int:book_id>/', toggle_like_book, name='toggle_like_book'),
    path('ajax/toggle-like-script/<int:script_id>/', toggle_like_script, name='toggle_like_script'),
    path('ajax/toggle-bookmark-script/<int:script_id>/', toggle_bookmark_script, name='toggle_bookmark_script'),
    path('ajax/toggle-like-poem/<int:poem_id>/', toggle_like_poem, name='toggle_like_poem'),
    path('ajax/toggle-bookmark-poem/<int:poem_id>/', toggle_bookmark_poem, name='toggle_bookmark_poem'),
    path('ajax/delete-book/<int:book_id>/', delete_book_ajax, name='delete_book_ajax'), # This is likely redundant but kept for safety
    path('ajax/delete-script/<int:script_id>/', delete_script, name='delete_script'),
    path('ajax/delete-poem/<int:poem_id>/', delete_poem, name='delete_poem'),
    path('ajax/submit-contest-entry/', submit_contest_entry, name='submit_contest_entry'),
    path('ajax/update-phone-number/', update_phone_number, name='update_phone_number'),
    
    # Profile & Authors
    path('profile/<str:username>/', profile_view, name='profile_view'),
    path('profile/edit/me/', edit_profile, name='edit_profile'),
    path('profile/<str:username>/comment/', add_profile_comment, name='add_profile_comment'),
    path('ajax/profile/<str:username>/comments/', get_profile_comments_ajax, name='get_profile_comments_ajax'),
    path('authors/', authors_list, name='authors_list'),
    
    # Confessions
    path('confessions/', confessions_page, name='confessions'),
    path('ajax/confessions/', get_confessions_ajax, name='get_confessions_ajax'),
    path('ajax/confessions/<int:confession_id>/comments/', get_confession_comments_ajax, name='get_confession_comments_ajax'),
    path('ajax/confessions/add/', add_confession_ajax, name='add_confession_ajax'),
    path('ajax/confessions/<int:confession_id>/like/', toggle_like_confession, name='toggle_like_confession'),
    path('ajax/confessions/<int:confession_id>/comment/', add_confession_comment_ajax, name='add_confession_comment_ajax'),
    path('ajax/confessions/<int:confession_id>/delete/', ajax_delete_confession, name='ajax_delete_confession'),
    path('ajax/confessions/comment/<int:comment_id>/delete/', ajax_delete_confession_comment, name='ajax_delete_confession_comment'),
    
    # Movie & Book Reviews
    path('reviews/', reviews_page, name='movie_reviews'),
    path('reviews/movie/<int:movie_id>/', movie_detail_page, name='movie_detail'),
    path('reviews/book/<int:book_review_id>/', book_review_detail_page, name='book_review_detail'),
    path('ajax/reviews/movie/add/', ajax_add_movie, name='ajax_add_movie'),
    path('ajax/reviews/book/add/', ajax_add_book_review, name='ajax_add_book_review'),
    path('ajax/reviews/movie/<int:movie_id>/comment/', ajax_add_movie_comment, name='ajax_add_movie_comment'),
    path('ajax/reviews/book/<int:book_review_id>/comment/', ajax_add_book_comment, name='ajax_add_book_comment'),
    path('ajax/reviews/movie/<int:movie_id>/rate/', ajax_rate_movie, name='ajax_rate_movie'),
    path('ajax/reviews/book/<int:book_review_id>/rate/', ajax_rate_book_review, name='ajax_rate_book_review'),
    path('ajax/reviews/movie/comment/<int:comment_id>/delete/', ajax_delete_movie_comment, name='ajax_delete_movie_comment'),
    path('ajax/reviews/book/comment/<int:comment_id>/delete/', ajax_delete_book_comment, name='ajax_delete_book_comment'),
    path('ajax/movie/<int:movie_id>/delete/', ajax_delete_movie, name='ajax_delete_movie'),
    path('ajax/book-review/<int:review_id>/delete/', ajax_delete_book_review, name='ajax_delete_book_review'),
    path('ajax/profile/comment/<int:comment_id>/delete/', ajax_delete_profile_comment, name='ajax_delete_profile_comment'),
    path('ajax/delete-contest/<int:contest_id>/', ajax_delete_contest, name='ajax_delete_contest'),
    path('ajax/upload-cover/<str:item_type>/<int:item_id>/', ajax_upload_cover, name='ajax_upload_cover'),
    path('ajax/remove-cover/<str:item_type>/<int:item_id>/', ajax_remove_cover, name='ajax_remove_cover'),
    path('ajax/update-status/<str:item_type>/<int:item_id>/', ajax_update_status, name='ajax_update_status'),
    #google search console verification

]



from django.conf import settings
from django.conf.urls.static import static

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
