/* Mypen script editor. Plain JavaScript, no framework.
   Pagination is calculated from the text (not measured from the screen), so it is predictable and testable. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.ScriptEditor = factory();
})(typeof self !== "undefined" ? self : this, function () {
  var ETHIOPIC = /[\u1200-\u139F\u2D80-\u2DDF\uAB00-\uAB2F]/;
  var COLS = 60;   // 6 inches of 12pt Courier = 60 characters per line
  var CAP = 52;    // lines per page that we allow (the page itself has room for 54)
  var TAB = 6;

  function charWidth(ch, col) {
    if (ch === "\t") return TAB - (col % TAB);
    return ETHIOPIC.test(ch) ? 1.7 : 1;      // Amharic letters are wider than Courier letters
  }

  // start index (inside one logical line) of every on-screen line after word wrapping
  function visualLines(line, cols) {
    var starts = [0], w = 0, lastSp = -1, wAfterSp = 0;
    for (var i = 0; i < line.length; i++) {
      var ch = line.charAt(i);
      if (ch === " ") { w += 1; lastSp = i; wAfterSp = 0; continue; }   // spaces may hang past the edge
      var cw = charWidth(ch, w);
      if (w + cw > cols + 1e-6) {
        if (lastSp >= 0 && lastSp + 1 > starts[starts.length - 1]) { starts.push(lastSp + 1); w = wAfterSp; }
        else { starts.push(i); w = 0; }
        lastSp = -1; wAfterSp = 0;
      }
      w += cw;
      if (lastSp >= 0) wAfterSp += cw;
    }
    return starts;
  }

  // offsets in the full text where each page starts
  function paginate(full, cols, cap) {
    cols = cols || COLS; cap = cap || CAP;
    var breaks = [0], used = 0, pos = 0, lines = full.split("\n");
    for (var li = 0; li < lines.length; li++) {
      var starts = visualLines(lines[li], cols);
      for (var k = 0; k < starts.length; k++) {
        if (used >= cap) { breaks.push(pos + starts[k]); used = 0; }
        used++;
      }
      pos += lines[li].length + 1;
    }
    return breaks;
  }

  function splitPages(full, cols, cap) {
    var b = paginate(full, cols, cap);
    return b.map(function (s, i) { return full.slice(s, i + 1 < b.length ? b[i + 1] : full.length); });
  }

  function ScriptEditor(host, opts) {
    opts = opts || {};
    this.host = host; this.opts = opts;
    this.full = opts.text || "";
    this.zoom = 1; this.pageEls = [];
    this.saveTimer = null; this.serverTimer = null;
    if (opts.storageKey && !this.full) { try { this.full = localStorage.getItem(opts.storageKey) || ""; } catch (e) {} }
    this.build();
    this.render(null);
  }

  ScriptEditor.prototype.build = function () {
    var self = this, h = this.host;
    h.classList.add("se");
    h.innerHTML =
      '<div class="se-bar"><span class="se-status" role="status"></span>' +
      '<span class="se-zoom"><button type="button" class="se-btn" data-a="zoomout" aria-label="Zoom out">\u2212</button><span class="se-zoom-label">100%</span><button type="button" class="se-btn" data-a="zoomin" aria-label="Zoom in">+</button></span>' +
      '<button type="button" class="se-btn" data-a="full">Full screen</button></div>' +
      '<div class="se-pages"></div>' +
      '<div class="se-info"><span class="se-count"></span><br>Tip: on a keyboard, Tab indents a line and Shift+Tab moves it back. On a phone, use the Indent buttons below.</div>' +
      '<div class="se-tools">' +
      '<button type="button" class="se-btn" data-a="scene">Scene</button><button type="button" class="se-btn" data-a="action">Action</button>' +
      '<button type="button" class="se-btn" data-a="char">Character</button><button type="button" class="se-btn" data-a="dia">Dialogue</button>' +
      '<button type="button" class="se-btn" data-a="trans">Transition</button><span class="se-sep"></span>' +
      '<button type="button" class="se-btn" data-a="out">\u25C2 Outdent</button><button type="button" class="se-btn" data-a="in">Indent \u25B8</button></div>';
    this.pagesEl = h.querySelector(".se-pages"); this.statusEl = h.querySelector(".se-status");
    this.countEl = h.querySelector(".se-count"); this.zoomEl = h.querySelector(".se-zoom-label");
    h.addEventListener("mousedown", function (e) {            // keep the cursor in the text when a toolbar button is pressed
      if (e.target.closest(".se-tools button")) e.preventDefault();
    });
    h.addEventListener("click", function (e) {
      var b = e.target.closest("[data-a]"); if (!b || !h.contains(b)) return;
      self.action(b.getAttribute("data-a"));
    });
    document.addEventListener("fullscreenchange", function () {
      if (!document.fullscreenElement && self.realFull) { self.realFull = false; self.host.classList.remove("se-full"); }
    });
  };

  ScriptEditor.prototype.action = function (a) {
    var T = { scene: "INT. [PLACE] \u2013 DAY\n\n", action: "[Action line.]\n\n", char: "\t\t[CHARACTER]\n", dia: "\t[Dialogue goes here.]\n\n", trans: "CUT TO:\n\n" };
    if (T[a] !== undefined) {
      var f = this.full; this.full = f + (f && !/\n$/.test(f) ? "\n\n" : "") + T[a];
      this.render({ g: this.full.length }); this.changed(); return;
    }
    if (a === "in" || a === "out") return this.indent(a === "in" ? 1 : -1);
    if (a === "zoomin") return this.setZoom(this.zoom + 0.2);
    if (a === "zoomout") return this.setZoom(this.zoom - 0.2);
    if (a === "full") return this.toggleFull();
  };

  ScriptEditor.prototype.setZoom = function (z) {
    this.zoom = Math.max(0.8, Math.min(1.6, Math.round(z * 10) / 10));
    this.host.style.setProperty("--se-w", Math.round(816 * this.zoom) + "px");
    this.zoomEl.textContent = Math.round(this.zoom * 100) + "%";
  };

  ScriptEditor.prototype.toggleFull = function () {
    var on = !this.host.classList.contains("se-full");
    this.host.classList.toggle("se-full", on);
    try {
      if (on && this.host.requestFullscreen) { var self = this; this.host.requestFullscreen().then(function () { self.realFull = true; }).catch(function () {}); }
      if (!on && document.fullscreenElement && document.exitFullscreen) { this.realFull = false; document.exitFullscreen(); }
    } catch (e) {}
  };

  // global caret position {g}; null = keep whatever has focus
  ScriptEditor.prototype.caret = function () {
    for (var i = 0; i < this.pageEls.length; i++) {
      var t = this.pageEls[i].ta;
      if (document.activeElement === t) return { g: this.starts[i] + t.selectionStart, g2: this.starts[i] + t.selectionEnd };
    }
    return this.last || null;
  };

  ScriptEditor.prototype.render = function (caret) {
    var self = this;
    this.starts = paginate(this.full);
    var pages = this.starts.map(function (s, i) { return self.full.slice(s, i + 1 < self.starts.length ? self.starts[i + 1] : self.full.length); });
    while (this.pageEls.length < pages.length) this.addPage(this.pageEls.length);
    while (this.pageEls.length > pages.length) { var p = this.pageEls.pop(); p.sheet.remove(); }
    pages.forEach(function (txt, i) { var ta = self.pageEls[i].ta; if (ta.value !== txt) ta.value = txt; });
    if (caret) {
      var g = caret.g, idx = 0;
      for (var i = 0; i < this.starts.length; i++) if (this.starts[i] <= g) idx = i;
      var ta = this.pageEls[idx].ta; ta.focus();
      var a = Math.min(ta.value.length, g - this.starts[idx]);
      ta.selectionStart = a; ta.selectionEnd = caret.g2 != null ? Math.min(ta.value.length, caret.g2 - this.starts[idx]) : a;
    }
    var words = this.full.trim() ? this.full.trim().split(/\s+/).length : 0;
    this.countEl.textContent = words + " words \u00B7 " + pages.length + (pages.length === 1 ? " page" : " pages") + " \u00B7 every page is a full script page. A new page starts when one is full.";
  };

  ScriptEditor.prototype.addPage = function (i) {
    var self = this;
    var sheet = document.createElement("div"); sheet.className = "se-sheet";
    sheet.innerHTML = '<div class="se-page"><span class="se-num"></span><textarea class="se-text" spellcheck="false"></textarea></div>';
    var ta = sheet.querySelector("textarea"), num = sheet.querySelector(".se-num");
    num.textContent = (i + 1) + "."; ta.setAttribute("aria-label", "Script page " + (i + 1));
    if (i === 0) ta.placeholder = "FADE IN:";
    ta.addEventListener("input", function (ev) {
      var idx = self.pageEls.findIndex(function (p) { return p.ta === ta; });
      var s = self.starts[idx], e = idx + 1 < self.starts.length ? self.starts[idx + 1] : self.full.length;
      var oldLen = self.full.length;
      var g = s + ta.selectionStart;
      self.full = self.full.slice(0, s) + ta.value + self.full.slice(e);
      var isEnter = (ev && ev.inputType === "insertLineBreak") || (self.full.length === oldLen + 1 && g > 0 && self.full.charAt(g - 1) === "\n");
      if (isEnter && g > 0 && self.full.charAt(g - 1) === "\n" && self.full.charAt(g) !== "\t") {
        var prevEnd = g - 1;
        var prevStart = self.full.lastIndexOf("\n", prevEnd - 1) + 1;
        var prevLine = self.full.slice(prevStart, prevEnd);
        if (prevLine.indexOf("\t\t") === 0 && prevLine.indexOf("\t\t\t") !== 0) {
          self.full = self.full.slice(0, g) + "\t" + self.full.slice(g);
          g += 1;
        }
      }
      var formatted = self.applyKeywordsAtCaret(g);
      self.render({ g: formatted.g }); self.changed();
    });
    ta.addEventListener("keydown", function (ev) { self.keydown(ev, ta); });
    ["keyup", "click", "select", "focus"].forEach(function (name) {
      ta.addEventListener(name, function () {
        var idx = self.pageEls.findIndex(function (p) { return p.ta === ta; });
        if (idx >= 0) self.last = { g: self.starts[idx] + ta.selectionStart, g2: self.starts[idx] + ta.selectionEnd };
      });
    });
    this.pagesEl.appendChild(sheet);
    this.pageEls.push({ sheet: sheet, ta: ta });
  };

  ScriptEditor.prototype.applyKeywordsAtCaret = function (g) {
    var ls = this.full.lastIndexOf("\n", g - 1) + 1;
    var le = this.full.indexOf("\n", g);
    if (le < 0) le = this.full.length;
    var line = this.full.slice(ls, le);
    var trimmed = line.replace(/^\t+/, "");

    var scenePrefixRe = /^(INT\.|EXT\.|I\/E\.|INT\/EXT\.|EST\.|PROLOGUE|TEASER|COLD OPEN|MONTAGE|SERIES OF SHOTS|FLASHBACK|DREAM SEQUENCE|DAYDREAM|SUPER|TITLE CARD)/i;
    var transPrefixRe = /^(CUT TO:|FADE TO:|DISSOLVE TO:|SMASH CUT TO:|MATCH CUT TO:|JUMP CUT TO:|WIPE TO:|TIME CUT:|FREEZE FRAME:|IRIS IN:|IRIS OUT:|FADE OUT\.|BLACK OUT\.|END OF ACT|THE END)/i;
    var shorthandRe = /\((V\.O\.|O\.S\.|O\.C\.|CONT'D)\)/gi;

    var newLine = line;
    var delta = 0;

    if (scenePrefixRe.test(trimmed)) {
      var mScene = trimmed.match(scenePrefixRe);
      var upScene = mScene[0].toUpperCase() + trimmed.slice(mScene[0].length);
      if (upScene !== line) {
        delta = upScene.length - line.length;
        newLine = upScene;
      }
    } else if (transPrefixRe.test(trimmed)) {
      var mTrans = trimmed.match(transPrefixRe);
      var upTrans = "\t\t\t" + mTrans[0].toUpperCase() + trimmed.slice(mTrans[0].length);
      if (upTrans !== line) {
        delta = upTrans.length - line.length;
        newLine = upTrans;
      }
    }

    if (shorthandRe.test(newLine)) {
      newLine = newLine.replace(shorthandRe, function (m) { return m.toUpperCase(); });
    }

    if (newLine !== line) {
      this.full = this.full.slice(0, ls) + newLine + this.full.slice(le);
      g = Math.max(ls, g + delta);
    }
    return { g: g };
  };

  ScriptEditor.prototype.keydown = function (ev, ta) {
    var idx = this.pageEls.findIndex(function (p) { return p.ta === ta; });
    var s = this.starts[idx], a = ta.selectionStart, b = ta.selectionEnd;
    if (ev.key === "Tab") { ev.preventDefault(); this.indent(ev.shiftKey ? -1 : 1); return; }
    if (ev.key === "Backspace" && a === 0 && b === 0 && idx > 0) {
      ev.preventDefault(); this.full = this.full.slice(0, s - 1) + this.full.slice(s);
      this.render({ g: s - 1 }); this.changed(); return;
    }
    if ((ev.key === "ArrowDown" || ev.key === "ArrowRight") && a === ta.value.length && b === a && idx + 1 < this.pageEls.length) {
      ev.preventDefault(); var n = this.pageEls[idx + 1].ta; n.focus(); n.selectionStart = n.selectionEnd = 0; return;
    }
    if ((ev.key === "ArrowUp" || ev.key === "ArrowLeft") && a === 0 && b === 0 && idx > 0) {
      ev.preventDefault(); var p = this.pageEls[idx - 1].ta; p.focus(); p.selectionStart = p.selectionEnd = p.value.length;
    }
  };

  ScriptEditor.prototype.indent = function (dir) {
    var c = this.caret(); var g = c ? c.g : this.full.length;
    var ls = this.full.lastIndexOf("\n", g - 1) + 1;
    var le = this.full.indexOf("\n", g);
    if (le < 0) le = this.full.length;
    var line = this.full.slice(ls, le);
    var tabs = 0;
    while (tabs < line.length && line.charAt(tabs) === "\t") tabs++;
    var content = line.slice(tabs);
    var newLine = line;
    var newG = g;

    if (dir > 0) {
      if (tabs === 0) {
        // 1st Tab: Action -> Dialogue (\t)
        newLine = "\t" + content;
        newG = g + 1;
      } else if (tabs === 1) {
        // 2nd Tab: Dialogue -> Character (\t\t + UPPERCASE)
        newLine = "\t\t" + content.toUpperCase();
        newG = g + 1;
      } else {
        // 3rd Tab (or more): Character -> Action (0 tabs)
        newLine = content;
        newG = Math.max(ls, g - tabs);
      }
    } else {
      if (tabs <= 0) return;
      newLine = "\t".repeat(tabs - 1) + content;
      newG = Math.max(ls, g - 1);
    }

    this.full = this.full.slice(0, ls) + newLine + this.full.slice(le);
    this.render({ g: newG }); this.changed();
  };

  ScriptEditor.prototype.setStatus = function (t) { this.statusEl.textContent = t; };

  ScriptEditor.prototype.changed = function () {
    var self = this, o = this.opts;
    if (o.input) o.input.value = this.full;                       // hidden form field
    if (o.onChange) o.onChange(this.full);
    this.setStatus("Saving\u2026");
    clearTimeout(this.saveTimer);
    this.saveTimer = setTimeout(function () {                      // 1) save on this device
      if (o.storageKey) { try { localStorage.setItem(o.storageKey, self.full); } catch (e) {} }
      self.setStatus(o.onSave ? "Saved on this device" : "Saved just now");
    }, 600);
    if (o.onSave) {                                                // 2) save to your server a little later
      clearTimeout(this.serverTimer);
      this.serverTimer = setTimeout(function () {
        Promise.resolve(o.onSave(self.full)).then(function () { self.setStatus("Saved just now"); })
          .catch(function () { self.setStatus("Offline. Saved on this device only."); });
      }, 2500);
    }
  };

  ScriptEditor.prototype.getText = function () { return this.full; };
  ScriptEditor.prototype.setText = function (t) { this.full = t || ""; this.render(null); if (this.opts.input) this.opts.input.value = this.full; };

  ScriptEditor.paginate = paginate; ScriptEditor.splitPages = splitPages; ScriptEditor.visualLines = visualLines;
  return ScriptEditor;
});
