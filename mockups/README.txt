Mypen redesign - page code

static/  (20 pages) Plain HTML with inline styles. Open them in a browser as they are, or copy the markup into your site's templates.
source/  (28 pages) The original design files. Pages that use {{...}}, sc-if or sc-for (interactive ones) only exist here:
         Author, Notify, Poem, Prompt, Read, Script, Settings, Story
         Their buttons (save, like, follow, theme, comments, toggles) are written in the design tool's own syntax, not plain JavaScript.
         The layout markup inside them is normal HTML and can be copied; the behaviour must be rewritten in your site's own code.

Every page uses the same left sidebar (the <aside> block). Put it once in your base template.
Fonts: Inter and Newsreader (Google Fonts link at the top of each page).
Colours: ink #111, accent #3B3BDB, soft tints #F1F0FB #E4E2FB #FFE7D6, borders #ECECEC.
All text marked [in brackets] is placeholder. Replace it with your template variables.
