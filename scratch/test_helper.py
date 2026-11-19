import os
import re
import glob

RESPONSIVE_CSS = """
/* never let the page scroll sideways */
html, body {
  overflow-x: hidden;
  max-width: 100vw;
}
img, video {
  max-width: 100%;
  height: auto;
}
.table-wrap {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
  max-width: 100%;
}

/* mobile bar is hidden on desktop */
.m-bar {
  display: none;
  padding: 10px 16px;
  border-bottom: 1px solid #ECECEC;
  background: #fff;
  width: 100%;
  box-sizing: border-box;
}
.m-bar summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  list-style: none;
  cursor: pointer;
  min-height: 44px;
}
.m-bar summary::-webkit-details-marker {
  display: none;
}
.m-logo {
  font: 600 28px "Newsreader", serif;
  color: #111;
  text-decoration: none;
}
.m-btn {
  padding: 10px 18px;
  border: 1px solid #D4D4D4;
  border-radius: 10px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 44px;
  box-sizing: border-box;
  background: #fff;
  color: #111;
}
.m-bar nav {
  display: flex;
  flex-direction: column;
  padding: 12px 0;
  gap: 2px;
}
.m-bar nav a {
  padding: 12px 14px;
  border-radius: 10px;
  text-decoration: none;
  color: #111;
  font-size: 15px;
  min-height: 44px;
  display: flex;
  align-items: center;
  box-sizing: border-box;
}
.m-bar nav a:hover {
  background: #F8F8FC;
}
.m-bar nav a.active {
  color: #111;
  background: #F1F0FB;
  font-weight: 600;
}
.m-bar .m-cta {
  background: #3B3BDB;
  color: #fff !important;
  text-align: center;
  justify-content: center;
  margin-top: 8px;
  font-weight: 500;
}
.m-bar .m-cta:hover {
  background: #2E2EC2;
}

/* ==========================================================================
   BREAKPOINT: 900px and below (tablet and phone)
   ========================================================================== */
@media (max-width: 900px) {
  /* hide the left sidebar */
  .sidebar,
  .mypen-sidebar,
  aside.mypen-sidebar,
  aside[style*="flex:0 0 240px"],
  aside[style*="flex: 0 0 240px"] {
    display: none !important;
  }

  /* show the top bar */
  .m-bar {
    display: block !important;
  }

  /* hide legacy desktop header if present */
  .global-header {
    display: none !important;
  }

  /* stack sidebar/main wrappers */
  .layout,
  .mypen-layout,
  div[style*="display:flex"][style*="min-height:"] {
    flex-direction: column !important;
    width: 100% !important;
  }

  /* reduce page padding to 20px */
  .main,
  .mypen-main,
  main,
  main[style*="padding:48px 56px"],
  main[style*="padding: 48px 56px"] {
    padding: 28px 20px !important;
    flex: 1 1 100% !important;
    width: 100% !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
  }

  /* shrink h1 to about 34px and h2 to about 24px */
  h1,
  .hero-title,
  .script-title,
  .poem-heading,
  h1[style*="font:600 68px"],
  h1[style*="font: 600 68px"],
  h1[style*="font:600 52px"],
  h1[style*="font: 600 52px"],
  h1[style*="font:600 40px"],
  h1[style*="font: 600 40px"] {
    font-size: 34px !important;
    line-height: 1.1 !important;
  }

  h2,
  .section-heading,
  .bottom-cta-heading,
  .side-box-title,
  h2[style*="font:600 28px"],
  h2[style*="font: 600 28px"],
  h2[style*="font:600 32px"],
  h2[style*="font: 600 32px"] {
    font-size: 24px !important;
  }

  /* make card grids 2 columns */
  .grid,
  .books-grid,
  .works-grid,
  .poems-grid,
  .tips-grid,
  .contests-grid,
  div[style*="grid-template-columns:repeat(4"],
  div[style*="grid-template-columns: repeat(4"],
  div[style*="grid-template-columns:repeat(3"],
  div[style*="grid-template-columns: repeat(3"] {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
    gap: 16px !important;
  }

  /* Side-by-side editors stack on narrow screens */
  .editor-columns,
  .script-layout,
  .prompt-layout,
  .reviews-layout,
  .hero-row,
  div[style*="gap:24px;align-items:flex-start"],
  div[style*="gap: 24px; align-items: flex-start"],
  div[style*="gap:48px;align-items:center"],
  div[style*="gap: 48px; align-items: center"],
  div[style*="gap:56px;padding:72px 56px"],
  div[style*="gap: 56px; padding: 72px 56px"] {
    flex-direction: column !important;
    flex-wrap: wrap !important;
    gap: 20px !important;
  }

  /* Chapter list, details panel, comments panel stack */
  .editor-columns > div,
  .script-content-col,
  .script-side-col,
  div[style*="flex:0 0 160px"],
  div[style*="flex: 0 0 160px"],
  div[style*="flex:0 0 260px"],
  div[style*="flex: 0 0 260px"],
  div[style*="flex:0 0 150px"],
  div[style*="flex: 0 0 150px"],
  div[style*="flex:0 0 240px"],
  div[style*="flex: 0 0 240px"],
  div[style*="flex:1 1 280px"],
  div[style*="flex: 1 1 280px"],
  article#story-article,
  .hero-text,
  .hero-preview {
    flex: 1 1 100% !important;
    width: 100% !important;
    max-width: 100% !important;
    position: static !important;
    box-sizing: border-box !important;
  }

  #reading-content-box > div,
  div[style*="padding:72px 56px"] {
    padding: 24px 16px !important;
  }

  #reading-top-bar,
  div[style*="padding:16px 56px"] {
    padding: 12px 16px !important;
  }

  #screenplayCanvas {
    padding: 24px 16px !important;
  }

  .stats-strip,
  div[style*="border-radius:16px"][style*="margin-bottom:64px"] {
    flex-direction: row !important;
    flex-wrap: wrap !important;
  }
  .stat-item {
    flex: 1 1 45% !important;
    padding: 16px 20px !important;
  }

  .highlight-cards {
    flex-direction: column !important;
    gap: 16px !important;
  }
}

/* ==========================================================================
   BREAKPOINT: 520px and below (small phones)
   ========================================================================== */
@media (max-width: 520px) {
  /* text-card grids become 1 column */
  .grid,
  .grid:not(.covers),
  .poems-grid,
  .tips-grid,
  .contests-grid,
  .works-grid:not(.covers):not(#grid-books),
  .highlight-cards > * {
    grid-template-columns: 1fr !important;
  }

  /* book covers stay 2 across */
  .grid.covers,
  .books-grid,
  #grid-books,
  .covers {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
    gap: 12px !important;
  }

  /* buttons and tap targets at least 44px tall */
  button,
  .btn,
  a.btn,
  .m-btn,
  .btn-start-writing,
  .btn-auth,
  .hero-btn-primary,
  .hero-link-secondary,
  .bottom-cta-btn,
  .theme-btn,
  .mode-pill,
  .elem-type-btn,
  input[type="button"],
  input[type="submit"],
  select {
    min-height: 44px !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    box-sizing: border-box !important;
  }

  .stat-item {
    flex: 1 1 100% !important;
    border-right: none !important;
    border-bottom: 1px solid #ECECEC !important;
  }
  .stat-item:last-child {
    border-bottom: none !important;
  }

  .main,
  .mypen-main,
  main {
    padding: 20px 16px !important;
  }
}
"""

def generate_m_bar(active_page=""):
    def is_act(page_name):
        return ' class="active"' if active_page == page_name else ""
    
    def is_cta_act():
        return ' class="m-cta active"' if active_page in ['write', 'start_writing'] else ' class="m-cta"'

    return f'''    <!-- Mobile Top Bar -->
    <header class="m-bar">
      <details>
        <summary><span class="m-logo">Mypen</span><span class="m-btn">Menu</span></summary>
        <nav>
          <a href="{{% url 'index' %}}"{is_act('home')}>Home</a>
          <a href="{{% url 'discover' %}}"{is_act('discover')}>Discover</a>
          <a href="{{% url 'trending' %}}"{is_act('trending')}>Trending</a>
          <a href="{{% url 'poems' %}}"{is_act('poems')}>Poems</a>
          <a href="{{% url 'scripts' %}}"{is_act('scripts')}>Scripts</a>
          <a href="{{% url 'books' %}}"{is_act('books')}>Books</a>
          <a href="{{% url 'confessions' %}}"{is_act('confessions')}>Confessions</a>
          <a href="{{% url 'movie_reviews' %}}"{is_act('reviews')}>Reviews</a>
          <a href="{{% url 'search' %}}"{is_act('search')}>Search</a>
          {{% if user.is_authenticated %}}
          <a href="{{% url 'library' %}}"{is_act('library')}>Library</a>
          <a href="{{% url 'dashboard' %}}"{is_act('dashboard')}>Dashboard</a>
          <a href="{{% url 'notifications' %}}"{is_act('notifications')}>Notifications</a>
          <a href="{{% url 'edit_profile' %}}"{is_act('settings')}>Settings</a>
          {{% else %}}
          <a href="{{% url 'account_login' %}}"{is_act('signin')}>Sign in</a>
          {{% endif %}}
          <a href="{{% url 'daily_prompt' %}}"{is_act('prompt')}>Daily prompt</a>
          <a href="{{% url 'contest_list' %}}"{is_act('contests')}>Contests</a>
          <a href="{{% url 'writing_tips' %}}"{is_act('tips')}>Writing tips</a>
          {{% if user.is_authenticated %}}
          <a href="{{% url 'profile_view' user.username %}}"{is_act('author')}>Author profile</a>
          <a href="{{% url 'account_logout' %}}">Sign out</a>
          {{% endif %}}
          <a href="{{% url 'write' %}}"{is_cta_act()}>Start writing</a>
        </nav>
      </details>
    </header>
'''

print("Helper defined.")
