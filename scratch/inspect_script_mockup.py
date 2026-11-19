with open('mockups/source/Script.dc.html', encoding='utf-8') as f:
    text = f.read()

aside_end = text.find('</aside>')
print(text[aside_end+8:aside_end+3000])
