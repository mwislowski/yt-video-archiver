"""The players of yt2html: the panel that plays a video file lying next to
the page, on a video's page and on an index.

A player is three things, put into the page by yt2html.py and into the index
by yt2html_index.py: the panel (render_page_player(), render_index_player()),
its CSS (PLAYER_CSS in every page and index, INDEX_PLAYER_CSS in an index
after it) and its script (PAGE_PLAYER_JS, INDEX_PLAYER_JS). The panel is
hidden by the CSS and shown by the script, so a page without JavaScript, or
without a video file, is as without the player.

This module imports nothing from the program, so both yt2html.py and
yt2html_index.py import it at the top.
"""

from __future__ import annotations

import html
import json


# --------------------------------------------------------------------------
# What both players share
# --------------------------------------------------------------------------

# 0.25×: for language learning; 1.75× and 2×: lectures and podcasts
PLAYER_SPEEDS = ("0.25", "0.5", "0.75", "1", "1.25", "1.5", "1.75", "2")
# The files a player plays: the page's player tries each of these endings,
# and a file with one of them is a video file to the whole program.
VIDEO_EXTENSIONS = ("mp4", "webm", "m4v", "mkv")


def esc(value) -> str:
    """Text for HTML, also inside an attribute (as esc() of yt2html.py)."""
    return html.escape(str(value), quote=True)


# --------------------------------------------------------------------------
# The player of a video's page
# --------------------------------------------------------------------------

PLAYER_TILE = ('<button class="fact play" type="button"><div class="value">▶ Play</div>'
               '<div class="label">Player</div></button>')


def render_page_player(video_names: list[str], video_files: list[str] | None = None,
                       qualities: dict[str, str] | None = None, language: str | None = None,
                       audio_tracks: list[tuple[str, str, str, str, str]] | None = None,
                       original_label: str = "") -> str:
    """The player panel; hidden until the script finds a video file next to
    the page: `video_files` first (files with the video's id found next to the
    page when it was built), then the page's own name and `video_names`, each
    with every video extension (for videos downloaded later). `qualities`
    ({"1920x1080": "1080p"}) and `language` (of the audio in the video) give
    the tile its label once the file's size is known. `audio_tracks`
    ([(code, file, spoken name, file found, suffix)]: the extra tracks in the
    data, each with the file --video saved, the file with the video's id and
    the track's ending found next to the page when it was built, and that
    ending, ".pl.dubbed.m4a") add a row of switches under the others: the
    script tries the file found, the page's own name with the ending, then
    the file saved, so renamed tracks play too. The original first
    (`original_label` its spoken name), then one per track, only one on at a
    time. Buttons that show symbols or codes have an aria-label: the name
    screen readers and voice control use, invisible on the page."""
    speeds = "".join(f'<button type="button" data-speed="{v}" aria-pressed="{str(v == "1").lower()}" '
                     f'aria-label="Speed {v}">{v}×</button>' for v in PLAYER_SPEEDS)
    return (
        f'<aside class="player" aria-label="Local video player" '
        f'data-files="{esc(json.dumps(video_files or [], ensure_ascii=False))}" '
        f'data-names="{esc(json.dumps(video_names, ensure_ascii=False))}" '
        f'data-qualities="{esc(json.dumps(qualities or {}))}" data-language="{esc(language or "")}" '
        f'data-extensions="{" ".join(VIDEO_EXTENSIONS)}">'
        '<div class="screen"><video preload="metadata"></video></div>'
        '<div class="seek"><span class="now">0:00</span>'
        '<input type="range" min="0" max="0" step="0.1" value="0" aria-label="Position">'
        '<span class="total">0:00</span></div>'
        '<div class="buttons">'
        '<button type="button" data-do="start" title="To the start (Ctrl+←)" '
        'aria-label="To the start">|◀</button>'
        '<button type="button" data-do="back" title="10 s back (←)" '
        'aria-label="10 seconds back">−10 s</button>'
        '<button type="button" data-do="repeat" title="Repeat sentence (Shift+S); '
        'twice quickly: previous" aria-label="Repeat sentence">↺</button>'
        '<button type="button" data-do="toggle" class="main" title="Play / pause (space)" '
        'aria-label="Play">▶</button>'
        '<button type="button" data-do="next" title="Next sentence (Shift+D)" '
        'aria-label="Next sentence">↻</button>'
        '<button type="button" data-do="forward" title="10 s forward (→)" '
        'aria-label="10 seconds forward">+10 s</button>'
        '<button type="button" data-do="end" title="To the end (Ctrl+→)" '
        'aria-label="To the end">▶|</button>'
        '</div>'
        f'<div class="buttons speed">{speeds}</div>'
        '<div class="buttons follow">'
        '<button type="button" data-do="follow" aria-pressed="false" '
        'title="Mark the current sentence in the transcript and keep it in view; again: '
        'the next transcript, after the last one off">Follow</button>'
        '<button type="button" data-do="chapters" aria-pressed="false" '
        'title="Show the current chapter under the video">Chapters</button>'
        '<button type="button" data-do="subtitles" aria-pressed="false" '
        'title="Show the current sentence under the video; again: with one line before '
        'and after, with two, off">Subtitles<span class="dots"></span></button>'
        '<span class="langs"></span></div>'
        # the buttons' rows stay put (the user, 29.11.2026): the extra audio
        # tracks' row comes before the sentences, which show under the last row
        + (('<div class="buttons audio">'
            f'<button type="button" class="original" data-audio="" data-lang="{esc(language or "")}" '
            'aria-pressed="true" '
            f'aria-label="{esc(original_label or "Original audio")}">{esc(language or "orig")}</button>'
            + "".join(f'<button type="button" data-audio="{esc(file)}" data-lang="{esc(code)}" '
                      f'data-found="{esc(found)}" '
                      f'data-suffix="{esc(suffix)}" aria-pressed="false" '
                      f'aria-label="{esc(label)}">{esc(code)}</button>'
                      for code, file, label, found, suffix in audio_tracks)
            + '</div>') if audio_tracks else '')
        + '<div class="now-playing" title="Show in the transcript"><div class="chapter"></div>'
        '<div class="line prev2"></div><div class="line prev"></div><div class="line current"></div>'
        '<div class="line translation"></div><div class="line next"></div>'
        '<div class="line next2"></div></div>'
        '</aside>')


# The look of the panel, of both players: the index has the page's CSS and
# adds INDEX_PLAYER_CSS. Its place in the page's CSS: yt2html.py, CSS.
PLAYER_CSS = """/* Local video player (shown by the script only when a video file is next to
   the page): turquoise Player tile, player pinned on the left, page on the right */
.fact.play{display:none;border:0;cursor:pointer;text-align:left;font:inherit;
  background:var(--accent);color:var(--on-accent)}
.has-video .fact.play{display:block}
.fact.play .value,.fact.play .label{color:var(--on-accent)}
.fact.play .label{opacity:.85}
.fact.play:hover{filter:var(--hover)}
.fact.play:focus-visible{outline:2px solid var(--text);outline-offset:2px}
.player{display:none}
.player-open .player{display:flex;flex-direction:column;gap:12px;position:fixed;top:0;left:0;
  width:var(--player-w);height:100vh;padding:24px;background:var(--bg);
  border-right:1px solid var(--line);overflow-y:auto;z-index:10}
.player video{display:block;width:100%;aspect-ratio:16/9;background:var(--media-bg);
  border-radius:12px}
/* Full screen (F, a double click; both players): the frame around the video,
   the picture fitted on black; the sentence of Subtitles on it, as subtitles */
.player .screen{position:relative}
.player .screen:fullscreen{display:flex;align-items:center;justify-content:center;background:#000}
.player .screen:fullscreen video{width:100%;height:100%;aspect-ratio:auto;border-radius:0;
  background:#000;object-fit:contain}
.player .screen.still{cursor:none}
.player .screen .now-playing{position:absolute;left:0;right:0;bottom:6%;margin:0;padding:0 8%;
  text-align:center;pointer-events:none}
.player .screen .now-playing > :not(.current):not(.translation){display:none}
.player .screen .now-playing .line{color:#fff;font-size:clamp(20px,2.6vw,40px);line-height:1.3;
  text-shadow:0 0 4px #000,0 2px 8px #000}
/* the translation in a touch of the accent, as under the buttons */
.player .screen .now-playing .translation{color:color-mix(in srgb,#3cc8b4 25%,#fff)}
.player .seek{display:flex;align-items:center;gap:10px;color:var(--muted);font-size:12px;
  font-variant-numeric:tabular-nums}
.player .seek input{flex:1;accent-color:var(--accent)}
.player .buttons{display:flex;flex-wrap:wrap;gap:8px}
/* One width for the buttons, as in the index's player: 50 px; Play takes two
   of them and the gap between, so the rows stand in the same columns (the user,
   29.12.2026; until then 60 px, Play 72 px, speeds 48 px, audio 52 and 72 px) */
.player button{width:50px;padding:7px 0;border:0;border-radius:18px;background:var(--chip);
  color:var(--text);font:inherit;font-weight:600;cursor:pointer}
.player button:hover{filter:var(--hover)}
/* the sentence arrows are small glyphs: larger, the buttons keep their height */
.player button[data-do=repeat],.player button[data-do=next]{font-size:19px}
.player button.main{width:108px;background:var(--accent);color:var(--on-accent)}
.player .speed button{width:50px;padding:4px 0;font-size:12px}
.player .speed button[aria-pressed=true]{background:var(--accent);color:var(--on-accent)}
/* Follow row: as high as the speeds; Follow, Chapters and Subtitles as wide as
   Play (two buttons), the languages as one, so with two languages the row ends
   with the others, every button in their columns (the user, 29.12.2026; until
   then 116 and 40 px) */
.player .buttons.follow button{width:108px;padding:4px 0;font-size:12px}
.player .buttons.follow .langs{display:contents}
.player .buttons.follow button.lang{width:50px;user-select:none;-webkit-user-select:none;
  -webkit-touch-callout:none}
.player .buttons.follow button.lang sub{font-size:.7em;line-height:0}
.player button:disabled{opacity:.45;cursor:default;filter:none}
.player .buttons.follow button[aria-pressed=true]{background:var(--accent);color:var(--on-accent)}
.player .buttons.audio button{width:50px;padding:4px 0;font-size:12px}
.player .buttons.audio button[aria-pressed=true]{background:var(--audio);color:var(--on-accent)}
.player .now-playing{margin-top:4px;cursor:pointer}
/* the chapter in a softened accent colour, one line (cut with an ellipsis);
   its line stays reserved while chapters are off, so the sentences never move */
.player .now-playing .chapter{color:var(--accent-text);opacity:.75;font-size:12px;line-height:18px;
  font-weight:600;margin-bottom:7px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.player .now-playing .chapter.off{visibility:hidden}
.player .now-playing .line{color:var(--muted);font-size:18px;line-height:26px;overflow-wrap:anywhere}
.player .now-playing .current{color:var(--text);font-weight:600}
/* the translation: grey with a faint touch of the accent (weaker than the chapter),
   so the eye tells it from the original lines; older browsers keep the grey */
.player .now-playing .translation{font-weight:600;
  color:color-mix(in srgb,var(--accent-text) 30%,var(--muted))}
.player .now-playing .line:empty{display:none}
.player .now-playing .chapter:empty{display:none}
/* Subtitles: the mode as small dots, hollow (sentence only) or filled (context lines) */
.player .dots{display:inline-flex;gap:3px;margin-left:5px;vertical-align:1px}
.player .dots i{width:6px;height:6px;border-radius:50%;border:1.5px solid currentColor;
  box-sizing:border-box}
.player .dots i.full{background:currentColor}
/* While the player is open: timestamps play the local copy, current places marked */
.player-open a.t{color:var(--accent-text)}
.player-open .transcript p span[data-c]{cursor:pointer}
.player-open #chapters li.now,.transcript .cue.now,.transcript .bi-row.now,
.transcript .cue.found,.transcript .bi-row.found{margin:0 -6px;padding-left:6px;padding-right:6px;
  border-radius:6px;background:var(--accent-soft)}
.transcript p span.now,.transcript p span.found{border-radius:4px;background:var(--accent-soft)}
.player-open .page{max-width:none;margin:0 0 0 var(--player-w)}
.player-open .page > .thumbnail{display:none}
.player-open.pip .player{display:none}
.player-open.pip .page{max-width:1280px;margin:0 auto}
.player-open.pip .page > .thumbnail{display:block}
@media (max-width:900px){
  .player-open .player{position:sticky;width:auto;height:auto;padding:12px;border-right:0;
    border-bottom:1px solid var(--line)}
  .player-open .page{margin:0}
  /* a section reached from the table of contents starts below the player */
  .player-open .transcript{scroll-margin-top:var(--player-h,0px)}
}
"""


# The script of a page (the avatar's follows it in the same <script>,
# AVATAR_JS of yt2html.py): it adds the player when a video file with the
# page's name (or the original yt-dlp name) lies next to it, makes timestamps
# play the local copy, shows the current chapter and sentences under the video
# and marks them on the page (Follow). Without the script, or without a video
# file, the page is exactly as before.
PAGE_PLAYER_JS = r"""
(function () {
  var body = document.body, panel = document.querySelector('.player');
  if (!panel) return;
  var video = panel.querySelector('video'), tile = document.querySelector('.fact.play');
  var seek = panel.querySelector('.seek input'), toggle = panel.querySelector('[data-do=toggle]');
  var page = decodeURIComponent(location.pathname.split('/').pop()).replace(/\.html?$/i, '');
  var names = [page].concat(JSON.parse(panel.dataset.names || '[]'));
  var candidates = JSON.parse(panel.dataset.files || '[]').map(encodeURIComponent);
  names.forEach(function (name) {
    panel.dataset.extensions.split(' ').forEach(function (ext) {
      var file = encodeURIComponent(name + '.' + ext);
      if (candidates.indexOf(file) < 0) candidates.push(file);
    });
  });
  function clock(s) {
    s = Math.floor(s || 0);
    var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), sec = String(s % 60);
    return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + sec.padStart(2, '0');
  }
  function probe(i) {  // the first candidate that loads becomes the video
    if (i >= candidates.length) return;
    video.onerror = function () { probe(i + 1); };
    video.src = candidates[i];
  }
  // The tile's label: the video's quality as YouTube names it (from the data
  // by the file's size, else from the size as YouTube does) and the language
  // of its audio; the full code only if "1080p · CODE" fits, so a code looks
  // the same at any quality; what still does not fit is cut off.
  var tileLabel = tile.querySelector('.label');
  var qualities = JSON.parse(panel.dataset.qualities || '{}');
  var audioLanguage = panel.dataset.language;
  var LADDER = [144, 240, 360, 480, 720, 1080, 1440, 2160, 4320];
  function qualityOf(w, h) {
    if (qualities[w + 'x' + h]) return qualities[w + 'x' + h];
    var size = Math.max(Math.min(w, h), Math.max(w, h) * 9 / 16), step = LADDER[0];
    LADDER.forEach(function (s) { if (Math.abs(s - size) < Math.abs(step - size)) step = s; });
    return step + 'p';
  }
  function labelTile() {
    var code = audioLanguage;
    if (code) {
      tileLabel.textContent = '1080p · ' + code;
      if (tileLabel.scrollWidth > tileLabel.clientWidth) code = code.split('-')[0];
    }
    tileLabel.textContent = qualityOf(video.videoWidth, video.videoHeight) + (code ? ' · ' + code : '');
  }
  video.addEventListener('loadedmetadata', function () {
    video.onerror = null;
    if (!body.classList.contains('has-video')) all('[data-audio]', panel).forEach(findTrack);
    body.classList.add('has-video');
    if (video.videoWidth) labelTile();
    seek.max = video.duration;
    panel.querySelector('.total').textContent = clock(video.duration);
  });
  probe(0);
  function isOpen() { return body.classList.contains('player-open'); }
  function jump(t) { video.currentTime = Math.max(0, Math.min(video.duration || 0, t)); }
  function all(selector, root) { return Array.prototype.slice.call((root || document).querySelectorAll(selector)); }
  function indexAt(times, t) {  // the last index whose time is <= t, or -1
    var low = 0, high = times.length - 1, found = -1;
    while (low <= high) {
      var mid = (low + high) >> 1;
      if (times[mid] <= t + 0.05) { found = mid; low = mid + 1; } else { high = mid - 1; }
    }
    return found;
  }
  // ↺ (the user, 29.11.2026): to the start of the current sentence; within
  // its first half second (just after a jump, or a sentence that has only
  // begun) to the previous one, so clicks in a row go back sentence by
  // sentence. The half second is the listener's, whatever the speed `rate`
  // (the user, 29.12.2026; until then a second of the video). A jump of more
  // than 20 s (a long pause, music) or no sentence yet: 5 s back.
  function repeatTarget(times, t, rate) {
    var i = indexAt(times, t);
    if (i < 0) return t - 5;
    var target = (t - times[i]) / (rate || 1) < 0.5 && i > 0 ? times[i - 1] : times[i];
    return t - target <= 20 ? target : t - 5;
  }
  // ↻ (the user, 29.12.2026): to the start of the sentence after the current
  // one (before the first: the first), however far (music, a pause: on to
  // the next words); after the last one 5 s forward.
  function nextTarget(times, t) {
    var i = indexAt(times, t);
    return i + 1 < times.length ? times[i + 1] : t + 5;
  }

  // Timestamps (chapters, info cards, transcripts, description, summary,
  // comments) and the sentences of the continuous transcript play the local
  // copy while the player is open; otherwise links open YouTube as usual.
  document.addEventListener('click', function (e) {
    if (!isOpen() || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    var target = e.target.closest('a.t[data-t], .transcript span[data-c]');
    if (!target) return;
    if (target.tagName === 'SPAN' && !window.getSelection().isCollapsed) return;  // selecting text
    e.preventDefault();
    jump(Number(target.dataset.t || target.dataset.c));
    video.play();
  });

  // Transcripts and chapters: each transcript version is a list of cues.
  var everyList = all('section.transcript').map(function (section) {
    var els = all('[data-c]', section);
    return {section: section, els: els, times: els.map(function (el) { return Number(el.dataset.c); })};
  }).filter(function (list) { return list.els.length; });
  // Follow goes through those on the page (a hidden one only feeds the subtitles).
  var lists = everyList.filter(function (list) { return !list.section.hidden; });
  function timed(list) {
    return list.section.classList.contains('with-timestamps') || list.section.classList.contains('bilingual');
  }
  // Under the video always the original, as the audio: its first transcript
  // with timestamps (dual included), else its continuous one, else the hidden one.
  // Each section says what its columns hold (data-columns): "original" (with
  // one's own corrections), "LANG" or "LANG+own" (a translation), "track"
  // or "youtube" (lines that are neither); the original's column feeds the
  // lines under the video, a translation's the second line (the user,
  // 13.12.2026: before pairs in dual, whose left column need not be the original).
  function columnsOf(list) { return (list.section.dataset.columns || '').split(' '); }
  var originals = everyList.filter(function (l) {
    var col = columnsOf(l).indexOf('original');
    if (col >= 0) l.col = col;   // (a dub's lines as the source: their only column)
    return col >= 0;
  });
  var source = originals.filter(timed)[0] || originals[0];
  // The sentences under the video and ↺ follow the audio that plays (the user,
  // 29.11.2026): a dub whose own speech has automatic subtitles on the page
  // (data-dub, the same language without its region: de-DE plays with de)
  // gives their sentences, and the translations, which follow the original's
  // lines, are off; any other audio keeps the original's.
  var originalSource = source;
  function base(code) { return (code || '').split('-')[0].toLowerCase(); }
  function dubList(code) {
    var found = lists.filter(function (l) {
      return l.section.hasAttribute('data-dub') && base(l.section.dataset.track) === base(code);
    });
    return found.filter(timed)[0] || found[0] || null;
  }
  // Translations by language, in page order (a dual transcript's in its second
  // column), chosen by the language buttons (none at first). A language with
  // more than one (one's own and YouTube's) gets a small index on its button
  // (pl\u2081): a click shows the one shown last, on the active one the next,
  // round, never off; another language or a hold turns it off and keeps the
  // one shown; Subtitles off goes back to the first (the user, 30.11.2026).
  var bilinguals = [], langAt = {};
  lists.forEach(function (l) {
    columnsOf(l).forEach(function (token, col) {
      var found = /^([^+]+)(\+own)?$/.exec(token);
      if (!found || ['original', 'youtube', 'track'].indexOf(token) >= 0) return;
      var lang = found[1], kind = found[2] ? 'own' : '';
      if (!(lang in langAt)) {
        langAt[lang] = bilinguals.length;
        bilinguals.push({lang: lang, variants: [], chosen: 0});
      }
      var group = bilinguals[langAt[lang]];
      if (!group.variants.some(function (v) { return v.kind === kind; })) {  // a source once
        group.variants.push({els: l.els, times: l.times, col: col, kind: kind});
      }
    });
  });
  // subtitles: 0 off, 1 the sentence only, 2 and 3 with 1 or 2 lines before and after
  var language = -1, subtitles = 0, showChapters = false;
  var chapters = all('#chapters li').filter(function (li) { return li.querySelector('a.t[data-t]'); });
  var chapterTimes = chapters.map(function (li) { return Number(li.querySelector('a.t').dataset.t); });
  function textOf(el, column) {  // without the speaker marks
    var texts = el.querySelectorAll('.text');
    var node = texts.length ? texts[column || 0] : el;
    if (!node) return '';
    var copy = node.cloneNode(true);
    all('.speaker', copy).forEach(function (mark) { mark.remove(); });
    return copy.textContent.replace(/\s+/g, ' ').trim();
  }
  var box = panel.querySelector('.now-playing');
  var boxPart = {};
  ['chapter', 'prev2', 'prev', 'current', 'translation', 'next', 'next2'].forEach(function (name) {
    boxPart[name] = box.querySelector('.' + name);
  });
  var subtitlesButton = panel.querySelector('[data-do=subtitles]');
  var langs = panel.querySelector('.langs');
  function label(button, group) {  // "pl", or "pl" with the variant's index
    button.textContent = group.lang;
    if (group.variants.length > 1) {
      var index = document.createElement('sub');
      index.textContent = String(group.chosen + 1);
      button.appendChild(index);
    }
  }
  var HOLD_MS = 500;  // a hold on a language button
  var langButtons = bilinguals.map(function (group, i) {
    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'lang';
    button.disabled = true;
    button.setAttribute('aria-pressed', 'false');
    label(button, group);
    button.title = 'Translation: ' + group.lang +
      (group.variants.length > 1 ? ' (click: next version; hold: off)' : '');
    // a hold of HOLD_MS turns it off at that moment (or leaves it off); the
    // release after it is no click
    var timer = null, held = false;
    button.addEventListener('pointerdown', function (e) {
      if (e.button !== 0) return;
      held = false;
      clearTimeout(timer);
      timer = setTimeout(function () {
        held = true;
        if (language === i) setLanguage(-1);
      }, HOLD_MS);
    });
    ['pointerup', 'pointerleave', 'pointercancel'].forEach(function (name) {
      button.addEventListener(name, function () { clearTimeout(timer); });
    });
    button.addEventListener('keydown', function () { held = false; });
    button.addEventListener('contextmenu', function (e) { e.preventDefault(); });
    button.addEventListener('click', function () {
      if (held) held = false;
      else setLanguage(i);
      button.blur();
    });
    langs.appendChild(button);
    return button;
  });
  function setLanguage(i) {
    // another language replaces it (which keeps its variant); a click on the
    // active one: the next variant, round, or with only one off; -1 off
    if (i >= 0 && i === language) {
      var group = bilinguals[i];
      if (group.variants.length > 1) group.chosen = (group.chosen + 1) % group.variants.length;
      else language = -1;
    } else {
      language = i;
    }
    langButtons.forEach(function (b, n) {
      b.setAttribute('aria-pressed', String(n === language));
      label(b, bilinguals[n]);
    });
    update(true);
  }
  var chaptersButton = panel.querySelector('[data-do=chapters]');
  function showBox() {  // the box shows when the sentences or the chapter are on
    box.hidden = !subtitles && !showChapters;
    boxPart.chapter.classList.toggle('off', !showChapters);
  }
  function setSubtitles(mode) {  // 0-3; off resets the languages
    subtitles = mode;
    subtitlesButton.setAttribute('aria-pressed', String(mode > 0));
    subtitlesButton.querySelector('.dots').innerHTML =
      ['', '<i></i>', '<i class="full"></i>', '<i class="full"></i><i class="full"></i>'][mode];
    langButtons.forEach(function (b) { b.disabled = !mode || source !== originalSource; });
    if (!mode) {
      bilinguals.forEach(function (group) { group.chosen = 0; });
      setLanguage(-1);
    }
    showBox();
    update(true);
  }
  function setChapters(on) {
    showChapters = on;
    chaptersButton.setAttribute('aria-pressed', String(on));
    showBox();
  }
  box.hidden = true;
  var shownCue = null, shownChapter = null, marked = null;
  // follow: the followed transcript (-1 = off); lastFollow: the one used last,
  // where Follow starts again after a scroll ended it (until reload); after
  // the last transcript Follow is off and starts again with the first
  var follow = -1, lastFollow = 0, followButton = panel.querySelector('[data-do=follow]');
  // Follow on while the playing dub has had it on: no more jumps to the
  // dub's transcript, so after the last one it starts with the first like on
  // the original (the user, 06.12.2026); cleared at every switch of the audio
  var dubFollowed = false;
  var autoScroll = false, autoTimer = null;
  // Scrolling by hand: when it began and last moved (0 = not scrolling); it
  // ends after 0.5 s without moving.
  var handStart = 0, handLast = 0, handTimer = null;
  function scrollToCue(el) {
    autoScroll = true;
    clearTimeout(autoTimer);
    autoTimer = setTimeout(function () { autoScroll = false; }, 1500);
    el.scrollIntoView({block: 'center', behavior: 'smooth'});
  }
  function mark(el) {  // the current cue of the followed transcript
    if (marked === el) return false;
    if (marked) marked.classList.remove('now');
    marked = el;
    if (el) el.classList.add('now');
    return true;
  }
  // While the page is scrolled by hand the mark moves on, the page does not.
  function placeFollow(force) {
    var list = lists[follow];
    var i = Math.max(0, indexAt(list.times, video.currentTime));
    if ((mark(list.els[i]) && !handStart) || force) scrollToCue(list.els[i]);
  }
  function setFollow(n) {
    handStart = 0;
    clearTimeout(handTimer);
    follow = n;
    if (n >= 0) lastFollow = n;
    if (followButton) {
      followButton.setAttribute('aria-pressed', String(n >= 0));
      followButton.textContent = n >= 0 && lists.length > 1
        ? 'Follow ' + (n + 1) + '/' + lists.length : 'Follow';
    }
    mark(null);
    if (n >= 0) placeFollow(true);
  }
  function update(force) {
    var t = video.currentTime;
    var c = isOpen() ? indexAt(chapterTimes, t) : -1;
    if (force || c !== shownChapter) {
      chapters.forEach(function (li, i) { li.classList.toggle('now', i === c); });
      boxPart.chapter.textContent = c >= 0 ? chapters[c].querySelector('.label').textContent : '';
      shownChapter = c;
    }
    if (!source) return;
    var i = indexAt(source.times, t);
    if (force || i !== shownCue) {
      shownCue = i;
      var context = Math.max(0, subtitles - 1);  // lines before and after the sentence
      function cue(k) { return k >= 0 && source.els[k] ? textOf(source.els[k], source.col) : ''; }
      boxPart.prev2.textContent = context >= 2 && i >= 0 ? cue(i - 2) : '';
      boxPart.prev.textContent = context >= 1 && i >= 0 ? cue(i - 1) : '';
      boxPart.current.textContent = subtitles ? cue(i) : '';  // Chapters alone: no sentence
      boxPart.next.textContent = context >= 1 ? cue(i + 1) : '';
      boxPart.next2.textContent = context >= 2 ? cue(i + 2) : '';
      var translation = language >= 0 && source === originalSource
        ? bilinguals[language].variants[bilinguals[language].chosen]
                                       : null;
      var j = translation ? indexAt(translation.times, t) : -1;
      boxPart.translation.textContent = j >= 0 ? textOf(translation.els[j], translation.col) : '';
    }
    if (follow >= 0) placeFollow(false);
  }
  // Clicking the lines under the video shows them in the transcript on the right.
  box.addEventListener('click', function () {
    var list = follow >= 0 ? lists[follow] : source;
    if (!list) return;
    var el = list.els[Math.max(0, indexAt(list.times, video.currentTime))];
    el.classList.add('found');
    setTimeout(function () { el.classList.remove('found'); }, 2000);
    if (follow >= 0) scrollToCue(el); else el.scrollIntoView({block: 'center', behavior: 'smooth'});
  });
  window.addEventListener('scrollend', function () {
    clearTimeout(autoTimer);
    autoTimer = setTimeout(function () { autoScroll = false; }, 100);
  });
  // Scrolling by hand (the user, 29.11.2026): a short scroll (under 1 s, its
  // pauses under 0.5 s) that leaves the marked sentence at least partly in
  // view keeps Follow, and 0.5 s after it the page goes back to the sentence;
  // a longer one, or one that takes the sentence out of view, ends Follow and
  // the page stays where it was left.
  function inView(el) {
    var r = el.getBoundingClientRect();
    return r.bottom > 0 && r.top < window.innerHeight && r.right > 0 && r.left < window.innerWidth;
  }
  function handScrollEnded() {
    var brief = handLast - handStart < 1000;
    handStart = 0;
    if (follow < 0) return;
    if (brief && marked && inView(marked)) scrollToCue(marked); else setFollow(-1);
  }
  window.addEventListener('scroll', function () {
    if (follow < 0 || autoScroll) return;
    handLast = Date.now();
    if (!handStart) handStart = handLast;
    clearTimeout(handTimer);
    handTimer = setTimeout(handScrollEnded, 500);
  }, {passive: true});
  // Only the buttons that have something to show: no transcript, no Follow and
  // Subtitles; no chapters, no Chapters; neither, no row at all.
  if (!lists.length) { followButton.remove(); subtitlesButton.remove(); langs.remove(); }
  if (!chapters.length) chaptersButton.remove();
  if (!lists.length && !chapters.length) panel.querySelector('.buttons.follow').remove();

  // On narrow screens the player stays on top: a section reached from the
  // table of contents (--transcript toc) starts below it (scroll-margin-top).
  if (window.ResizeObserver) new ResizeObserver(function () {
    body.style.setProperty('--player-h', panel.offsetHeight + 'px');
  }).observe(panel);
  function setOpen(open) {
    body.classList.toggle('player-open', open);
    tile.querySelector('.value').textContent = open ? '✕ Close' : '▶ Play';
    all('a.t[data-t]').forEach(function (a) {
      if (open) a.title = 'Play from ' + a.textContent; else a.removeAttribute('title');
    });
    if (!open) setFollow(-1);
    update(true);
  }
  // Full screen (the user, 29.12.2026): F or a double click on the picture;
  // the frame around the video goes full screen, so only the picture shows,
  // without the browser's own controls (some show them for a video itself);
  // Esc (the browser's) or F again leaves it; the keys keep working; the
  // cursor hides after 2 s without moving.
  var frame = panel.querySelector('.screen'), still = 0;
  function fullScreen() {
    if (document.fullscreenElement) document.exitFullscreen();
    else if (frame.requestFullscreen) frame.requestFullscreen().catch(function () {});
  }
  function stillLater() {
    frame.classList.remove('still');
    clearTimeout(still);
    if (document.fullscreenElement === frame) {
      still = setTimeout(function () { frame.classList.add('still'); }, 2000);
    }
  }
  video.addEventListener('dblclick', fullScreen);
  frame.addEventListener('mousemove', stillLater);
  // the sentence under the video (Subtitles) is shown on the picture there
  var boxParent = box.parentNode, boxPlace = box.nextSibling;
  document.addEventListener('fullscreenchange', function () {
    if (document.fullscreenElement === frame) frame.appendChild(box);
    else if (box.parentNode === frame) boxParent.insertBefore(box, boxPlace);
    stillLater();
  });
  // Shift held: the ±10 s buttons say and do 3 s (SHORT_STEP), as
  // Shift+arrows (the user, 29.12.2026); no buttons of their own.
  var SHORT_STEP = 3;
  var steps = all('[data-do=back],[data-do=forward]', panel).map(function (button) {
    var back = button.dataset.do === 'back';
    return {button: button, long: [button.textContent, button.title,
                                   button.getAttribute('aria-label')],
            short: [(back ? '\u2212' : '+') + SHORT_STEP + ' s',
                    SHORT_STEP + ' s ' + (back ? 'back (Shift+\u2190)' : 'forward (Shift+\u2192)'),
                    SHORT_STEP + ' seconds ' + (back ? 'back' : 'forward')]};
  });
  var shiftOn = false;
  function shiftHeld(on) {
    if (on === shiftOn) return;
    shiftOn = on;
    steps.forEach(function (step) {
      var words = on ? step.short : step.long;
      step.button.textContent = words[0];
      step.button.title = words[1];
      step.button.setAttribute('aria-label', words[2]);
    });
  }
  ['keydown', 'keyup', 'mousemove'].forEach(function (type) {   // (Shift pressed elsewhere)
    document.addEventListener(type, function (e) { shiftHeld(e.shiftKey); });
  });
  window.addEventListener('blur', function () { shiftHeld(false); });
  // a step: the seconds of a ±10 s button or key, 10 unless SHORT_STEP
  // (the browser's media controls give an object: 10)
  function seconds(step) { return typeof step === 'number' ? step : 10; }
  var actions = {
    start: function () { video.pause(); jump(0); },  // always stopped at the start
    end: function () { jump(video.duration); },
    back: function (step) { jump(video.currentTime - seconds(step)); },
    // The sentence again (repeatTarget()); without a transcript 5 s back.
    repeat: function () {
      var t = video.currentTime;
      jump(source ? repeatTarget(source.times, t, video.playbackRate) : t - 5);
    },
    // The next sentence (nextTarget()); without a transcript 5 s forward.
    next: function () {
      var t = video.currentTime;
      jump(source ? nextTarget(source.times, t) : t + 5);
    },
    forward: function (step) { jump(video.currentTime + seconds(step)); },
    toggle: function () { if (video.paused) video.play(); else video.pause(); },
    // Follow marks the current sentence in a transcript and keeps it in view,
    // starting with the one used last; pressed again it moves on to the next
    // transcript, and after the last one it is off.
    follow: function () {
      if (follow < 0 && source !== originalSource && !dubFollowed) {
        // turned on while a dub with its own sentences plays: its transcript,
        // as at a switch; the original playing again brings back the one it
        // would have started with (the user, 29.11.2026)
        if (followBefore < 0) {
          followBefore = lists[lastFollow] && !lists[lastFollow].section.hasAttribute('data-dub')
            ? lastFollow : Math.max(0, lists.indexOf(originalSource));
        }
        setFollow(lists.indexOf(source));
        dubFollowed = true;
      }
      else if (follow < 0) setFollow(lastFollow);
      else if (follow + 1 < lists.length) setFollow(follow + 1);
      else { setFollow(-1); lastFollow = 0; }
    },
    chapters: function () { setChapters(!showChapters); },
    subtitles: function () { setSubtitles((subtitles + 1) % 4); }
  };
  tile.addEventListener('click', function () {
    tile.blur();  // so that the space key then pauses the video, not the tile
    if (isOpen()) {
      video.pause();
      if (document.pictureInPictureElement) document.exitPictureInPicture();
      setOpen(false);
    } else {
      setOpen(true);
      video.play();
    }
  });
  all('[data-do]', panel).forEach(function (button) {
    button.addEventListener('click', function (e) {
      var step = e.shiftKey && /^(back|forward)$/.test(button.dataset.do) ? SHORT_STEP : undefined;
      actions[button.dataset.do](step);
      button.blur();
    });
  });
  all('[data-speed]', panel).forEach(function (button) {
    button.addEventListener('click', function () {
      video.playbackRate = Number(button.dataset.speed);
      all('[data-speed]', panel).forEach(function (other) {
        other.setAttribute('aria-pressed', String(other === button));
      });
      button.blur();
    });
  });
  // Another audio track (an m4a next to the page, downloaded with --video):
  // the video plays muted and the track follows it. Every 250 ms the gap is
  // measured and averaged over the last second (Firefox reports the time
  // coarsely); a correction (3 % faster or slower) starts above 80 ms and
  // ends below 20 ms, so the speed changes rarely (each change can click);
  // only more than 1 s off sets the track to the video's time. The file is
  // tried under the name found when the page was built, the page's own name
  // with the track's ending, then the name it was saved under (or the one
  // findTrack() found); a track none of them reads is switched off for good.
  var dub = null, gaps = [], nudging = false;
  function trackNames(button) {
    return button.dataset.file ? [button.dataset.file]
      : [button.dataset.found, page + button.dataset.suffix, button.dataset.audio]
        .filter(function (name, i, list) { return name && list.indexOf(name) === i; });
  }
  // Each track's file is looked for as soon as the video is found, under the
  // same names: the first that loads is kept (data-file); a track none of
  // them reads is greyed out at once. The switch stays in the page, so a
  // file put back works the next time the page is opened.
  function findTrack(button) {
    if (!button.dataset.audio) return;
    var names = trackNames(button);
    var test = function (i) {
      if (i >= names.length) { button.disabled = true; return; }
      var probe = new Audio();
      probe.preload = 'metadata';
      probe.onloadedmetadata = function () { probe.onerror = null; button.dataset.file = names[i]; };
      probe.onerror = function () { test(i + 1); };
      probe.src = encodeURIComponent(names[i]);
    };
    test(0);
  }
  function setAudio(button) {
    if (dub) { dub.pause(); dub = null; }
    video.muted = false;
    if (button.dataset.audio) {
      var names = trackNames(button);
      var load = function (i) {
        var track = new Audio(encodeURIComponent(names[i]));
        track.onerror = function () {
          if (dub !== track) return;   // switched to another track meanwhile
          if (i + 1 < names.length) { load(i + 1); return; }
          button.disabled = true;
          setAudio(panel.querySelector('[data-audio=""]'));
        };
        dub = track;
        track.currentTime = video.currentTime;
        track.playbackRate = video.playbackRate;
        if (!video.paused) track.play().catch(function () {});
      };
      video.muted = true;
      load(0);
    }
    all('[data-audio]', panel).forEach(function (other) {
      other.setAttribute('aria-pressed', String(other === button));
    });
    useSource(button.dataset.audio ? dubList(button.dataset.lang) : null);
  }
  // A dub's sentences, or the original's (null). Follow on at that moment goes
  // to the dub's transcript, and back to the one followed before when the
  // original plays again; in between it goes where it is pressed to.
  var followBefore = -1;
  function useSource(list) {
    var next = list || originalSource;
    if (!next || next === source) return;
    source = next;
    dubFollowed = false;
    langButtons.forEach(function (b) { b.disabled = !subtitles || source !== originalSource; });
    if (follow >= 0 && list) {
      if (followBefore < 0) followBefore = follow;
      setFollow(lists.indexOf(list));
      dubFollowed = true;
    } else if (!list) {
      if (follow >= 0 && followBefore >= 0) setFollow(followBefore);
      followBefore = -1;
    }
    update(true);
  }
  all('[data-audio]', panel).forEach(function (button) {
    button.addEventListener('click', function () { setAudio(button); button.blur(); });
  });
  ['play', 'playing'].forEach(function (event) {
    video.addEventListener(event, function () {
      if (!dub) return;
      dub.currentTime = video.currentTime;
      dub.play().catch(function () {});
    });
  });
  ['pause', 'waiting', 'ended'].forEach(function (event) {
    video.addEventListener(event, function () { if (dub) dub.pause(); });
  });
  video.addEventListener('seeking', function () { if (dub) dub.currentTime = video.currentTime; });
  video.addEventListener('ratechange', function () { if (dub) dub.playbackRate = video.playbackRate; });
  setInterval(function () {
    if (!dub || video.paused) { gaps = []; return; }
    gaps = gaps.concat(dub.currentTime - video.currentTime).slice(-4);
    var off = gaps.reduce(function (a, b) { return a + b; }, 0) / gaps.length;
    if (Math.abs(off) > 1) { dub.currentTime = video.currentTime; gaps = []; return; }
    if (Math.abs(off) > 0.08) nudging = true;
    else if (Math.abs(off) < 0.02) nudging = false;
    // never below 0.25×: Firefox mutes slower sound, so at 0.25× only faster
    var rate = Math.max(0.25, video.playbackRate * (nudging ? (off > 0 ? 0.97 : 1.03) : 1));
    if (dub.playbackRate !== rate) dub.playbackRate = rate;
  }, 250);
  seek.addEventListener('input', function () { jump(Number(seek.value)); });
  video.addEventListener('timeupdate', function () {
    seek.value = video.currentTime;
    panel.querySelector('.now').textContent = clock(video.currentTime);
    update(false);
  });
  video.addEventListener('seeked', function () { update(false); });
  video.addEventListener('play', function () {
    toggle.textContent = '❚❚'; toggle.setAttribute('aria-label', 'Pause');
  });
  video.addEventListener('pause', function () {
    toggle.textContent = '▶'; toggle.setAttribute('aria-label', 'Play');
  });
  video.addEventListener('enterpictureinpicture', function () { body.classList.add('pip'); });
  video.addEventListener('leavepictureinpicture', function () { body.classList.remove('pip'); });
  if ('mediaSession' in navigator) {  // ±10 s in the browser's own picture-in-picture window
    try {
      navigator.mediaSession.setActionHandler('seekbackward', actions.back);
      navigator.mediaSession.setActionHandler('seekforward', actions.forward);
    } catch (e) { /* not supported */ }
  }
  document.addEventListener('keydown', function (e) {
    if (!isOpen() || e.altKey || e.metaKey
        || /^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(e.target.tagName)) return;
    // Space play/pause, arrows 10 s, Shift+arrows 3 s, Shift+S the sentence
    // again (Shift+left until 29.12.2026), Shift+D the next one, F full
    // screen, Ctrl+arrows the start and the end.
    var key = (e.ctrlKey ? 'Ctrl+' : '') + (e.shiftKey ? 'Shift+' : '')
      + (e.key.length === 1 ? e.key.toUpperCase() : e.key);
    var action = {' ': ['toggle'], 'ArrowLeft': ['back'], 'ArrowRight': ['forward'],
                  'Shift+ArrowLeft': ['back', SHORT_STEP], 'Shift+ArrowRight': ['forward', SHORT_STEP],
                  'Shift+S': ['repeat'], 'Shift+D': ['next'], 'F': ['fullScreen'],
                  'Ctrl+ArrowLeft': ['start'],
                  'Ctrl+ArrowRight': ['end']}[key];
    if (action) {
      e.preventDefault();
      if (action[0] === 'fullScreen') fullScreen(); else actions[action[0]](action[1]);
    }
  });
})();
"""


# --------------------------------------------------------------------------
# The player of an index
# --------------------------------------------------------------------------

def render_index_player() -> str:
    """The player panel: hidden without the script (the index then is a plain
    list), always shown with it. Buttons that show symbols have an
    aria-label: the name screen readers and voice control use."""
    speeds = "".join(f'<button type="button" data-speed="{v}" aria-pressed="{str(v == "1").lower()}" '
                     f'aria-label="Speed {v}">{v}×</button>' for v in PLAYER_SPEEDS)
    buttons = [
        ("previous", "Previous file (Shift+P)", "Previous file", "|◀◀"),
        ("start", "To the start (Ctrl+←)", "To the start", "|◀"),
        ("back", "10 s back (←)", "10 seconds back", "−10 s"),
        ("toggle", "Play / pause (space)", "Play", "▶"),
        ("forward", "10 s forward (→)", "10 seconds forward", "+10 s"),
        ("end", "To the end (Ctrl+→)", "To the end", "▶|"),
        ("next", "Next file (Shift+N)", "Next file", "▶▶|"),
    ]
    main = ' class="main"'   # Play in the accent colour, as on a video's page
    return (
        '<aside class="player ix-player" aria-label="Video player">'
        '<div class="screen ix-screen"><video preload="none"></video>'
        '<div class="ix-failed" hidden><div>This file could not be played.</div>'
        '<div class="ix-failed-title"></div></div></div>'
        '<div class="seek"><span class="now">0:00</span>'
        '<input type="range" min="0" max="0" step="0.1" value="0" aria-label="Position">'
        '<span class="total">0:00</span></div>'
        '<div class="buttons ix-controls">'
        + "".join(f'<button type="button" data-do="{do}"{main if do == "toggle" else ""} '
                  f'title="{esc(title)}" aria-label="{label}">{esc(text)}</button>'
                  for do, title, label, text in buttons)
        + '<button type="button" data-do="autoplay" aria-pressed="false" '
        'title="Autoplay: play the next file when this one ends" aria-label="Autoplay">A</button>'
        '</div>'
        f'<div class="buttons speed">{speeds}</div>'
        '<div class="ix-playing"></div>'
        '</aside>')


# Added to PLAYER_CSS in an index (the end of INDEX_CSS, yt2html_index.py).
INDEX_PLAYER_CSS = """/* The player on the left (the page player's look, shown by the script):
   one row of eight equal buttons that wraps in a narrow panel, the speeds
   lower but as wide, each under a button (the user, 24.12.2026), the title
   of the file playing; greyed until the first play */
.player.ix-player .ix-controls button.main{width:50px}   /* (on a video's page two buttons wide) */
.player.ix-player button[data-do=autoplay][aria-pressed=true]{background:var(--accent);
  color:var(--on-accent)}
.ix-player .seek input:disabled{opacity:.45}
.ix-player .ix-screen{position:relative}
.ix-player .ix-failed{position:absolute;inset:0;display:flex;flex-direction:column;gap:4px;
  align-items:center;justify-content:center;padding:16px;color:var(--muted);text-align:center;
  overflow-wrap:anywhere}
.ix-player .ix-failed[hidden]{display:none}
.ix-player .ix-playing{font-size:16px;line-height:22px;font-weight:600;overflow-wrap:anywhere}
.player-open .index [data-file]{cursor:pointer}
.player-open .index [data-file]:hover{filter:var(--hover)}
.index .row.now .name{color:var(--accent-text)}
.index .row.now .thumb{box-shadow:0 0 0 2px var(--accent)}
.index .row.now .play{background:var(--accent);color:var(--on-accent)}
.index .row.failed .thumb,.index .row.failed .play{opacity:.45}
.player-open .index .row.failed [data-file]{cursor:default;filter:none}
"""


# The only script of the index: the player. The thumbnails (or round
# buttons) of rows with a video file play it; the panel plays one file at a
# time. Without the script the index is a plain list.
INDEX_PLAYER_JS = r"""
(function () {
  var body = document.body, panel = document.querySelector('.ix-player');
  if (!panel) return;
  function all(selector, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(selector));
  }
  var video = panel.querySelector('video'), seek = panel.querySelector('.seek input');
  var failedBox = panel.querySelector('.ix-failed'), playing = panel.querySelector('.ix-playing');
  var buttons = {};
  all('[data-do]', panel).forEach(function (b) { buttons[b.dataset.do] = b; });
  var speeds = all('[data-speed]', panel);
  // The files, in the order of the list; current: the one in the player
  // (-1 before the first play); failed: files that could not be played,
  // skipped until the page is loaded again (a file put right gets a new chance).
  var items = all('.index [data-file]'), current = -1, failed = [];
  // What previous / next carry over (user's decision 19.11.2026): playing
  // goes on playing, stopped (paused, at the start, at the end) waits at the
  // start of the other file. A file that failed has no state of its own: the
  // one from before it stays. A thumbnail and Autoplay always play.
  var playOn = true;
  // A time clicked in a note of a file not yet loaded: where to go once the
  // file says its duration (before that the browser ignores a new position).
  var startAt = null;
  function clock(s) {
    s = Math.floor(s || 0);
    var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), sec = String(s % 60);
    return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + sec.padStart(2, '0');
  }
  function rowOf(i) { return items[i].closest('.row'); }
  function titleOf(i) {
    var name = rowOf(i).querySelector('.name');
    return name ? name.textContent : '';
  }
  function isFailed(i) { return failed.indexOf(i) >= 0; }
  function playableFrom(i, step) {  // the next file to play before or after i, or -1
    for (i += step; i >= 0 && i < items.length; i += step) if (!isFailed(i)) return i;
    return -1;
  }
  function setState() {  // greyed: everything before the first play, the controls of a failed file
    var started = current >= 0, usable = started && !isFailed(current);
    ['start', 'back', 'toggle', 'forward', 'end'].forEach(function (k) {
      buttons[k].disabled = !usable;
    });
    seek.disabled = !usable;
    buttons.previous.disabled = !started || playableFrom(current, -1) < 0;
    buttons.next.disabled = !started || playableFrom(current, 1) < 0;
    buttons.autoplay.disabled = !started;
    speeds.forEach(function (b) { b.disabled = !started; });
  }
  function showTime() {
    seek.value = video.currentTime || 0;
    panel.querySelector('.now').textContent = clock(video.currentTime);
  }
  function load(i, play) {
    if (current >= 0) rowOf(current).classList.remove('now');
    playOn = play;
    startAt = null;
    current = i;
    rowOf(i).classList.add('now');
    playing.textContent = titleOf(i);
    failedBox.hidden = true;
    seek.max = 0;
    panel.querySelector('.total').textContent = clock(0);
    video.preload = 'metadata';          // waiting: the duration and the first frame
    video.src = items[i].dataset.file;   // keeps the speed (defaultPlaybackRate)
    showTime();
    setState();
    if (play) video.play().catch(function () {});
  }
  function fail(i) {
    failed.push(i);
    rowOf(i).classList.add('failed');
    failedBox.querySelector('.ix-failed-title').textContent = titleOf(i);
    failedBox.hidden = false;
    setState();
  }
  video.addEventListener('error', function () {
    if (current >= 0 && video.getAttribute('src')) fail(current);
  });
  // The visible part of the window: below the panel when it stands above
  // the list (narrow windows).
  function edges() {
    var top = getComputedStyle(panel).position === 'sticky'
      ? Math.max(0, panel.getBoundingClientRect().bottom) : 0;
    return {top: top, bottom: window.innerHeight};
  }
  function visible(row) {
    var r = row.getBoundingClientRect(), e = edges();
    return r.bottom > e.top && r.top < e.bottom;
  }
  // A row that would be out of sight comes into view, with a margin, by the
  // shortest scroll (at the ends of the list the margin goes).
  function reveal(row) {
    var r = row.getBoundingClientRect(), e = edges(), by = 0, MARGIN = 48;
    if (r.top < e.top) by = r.top - e.top - MARGIN;
    else if (r.bottom > e.bottom) by = r.bottom - e.bottom + MARGIN;
    if (!by) return;
    var still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.scrollBy({top: by, behavior: still ? 'auto' : 'smooth'});
  }
  function go(step) {
    var i = playableFrom(current, step);
    if (i < 0) return;
    load(i, isFailed(current) ? playOn : !video.paused);
    reveal(rowOf(i));
  }
  // Autoplay: the next file that is not known to fail; scrolls only if the
  // row that ended was in sight (it never pulls the reader away from the list).
  video.addEventListener('ended', function () {
    if (buttons.autoplay.getAttribute('aria-pressed') !== 'true') return;
    var i = playableFrom(current, 1);
    if (i < 0) return;
    var follow = visible(rowOf(current));
    load(i, true);
    if (follow) reveal(rowOf(i));
  });
  function jump(t) { video.currentTime = Math.max(0, Math.min(video.duration || 0, t)); }
  // Full screen (the user, 29.12.2026): F or a double click on the picture;
  // the frame around the video goes full screen, so only the picture shows,
  // without the browser's own controls (some show them for a video itself);
  // Esc (the browser's) or F again leaves it; the keys keep working; the
  // cursor hides after 2 s without moving.
  var frame = panel.querySelector('.screen'), still = 0;
  function fullScreen() {
    if (document.fullscreenElement) document.exitFullscreen();
    else if (frame.requestFullscreen) frame.requestFullscreen().catch(function () {});
  }
  function stillLater() {
    frame.classList.remove('still');
    clearTimeout(still);
    if (document.fullscreenElement === frame) {
      still = setTimeout(function () { frame.classList.add('still'); }, 2000);
    }
  }
  video.addEventListener('dblclick', fullScreen);
  frame.addEventListener('mousemove', stillLater);
  document.addEventListener('fullscreenchange', stillLater);
  // Shift held: the ±10 s buttons say and do 3 s (SHORT_STEP), as
  // Shift+arrows (the user, 29.12.2026); no buttons of their own.
  var SHORT_STEP = 3;
  var steps = all('[data-do=back],[data-do=forward]', panel).map(function (button) {
    var back = button.dataset.do === 'back';
    return {button: button, long: [button.textContent, button.title,
                                   button.getAttribute('aria-label')],
            short: [(back ? '\u2212' : '+') + SHORT_STEP + ' s',
                    SHORT_STEP + ' s ' + (back ? 'back (Shift+\u2190)' : 'forward (Shift+\u2192)'),
                    SHORT_STEP + ' seconds ' + (back ? 'back' : 'forward')]};
  });
  var shiftOn = false;
  function shiftHeld(on) {
    if (on === shiftOn) return;
    shiftOn = on;
    steps.forEach(function (step) {
      var words = on ? step.short : step.long;
      step.button.textContent = words[0];
      step.button.title = words[1];
      step.button.setAttribute('aria-label', words[2]);
    });
  }
  ['keydown', 'keyup', 'mousemove'].forEach(function (type) {   // (Shift pressed elsewhere)
    document.addEventListener(type, function (e) { shiftHeld(e.shiftKey); });
  });
  window.addEventListener('blur', function () { shiftHeld(false); });
  // a step: the seconds of a ±10 s button or key, 10 unless SHORT_STEP
  // (the browser's media controls give an object: 10)
  function seconds(step) { return typeof step === 'number' ? step : 10; }
  var actions = {
    previous: function () { go(-1); },
    start: function () { video.pause(); jump(0); },  // always stopped at the start
    back: function (step) { jump(video.currentTime - seconds(step)); },
    toggle: function () { if (video.paused) video.play(); else video.pause(); },
    forward: function (step) { jump(video.currentTime + seconds(step)); },
    end: function () { jump(video.duration); },
    next: function () { go(1); },
    autoplay: function () {
      var on = buttons.autoplay.getAttribute('aria-pressed') !== 'true';
      buttons.autoplay.setAttribute('aria-pressed', String(on));
    }
  };
  all('[data-do]', panel).forEach(function (button) {
    button.addEventListener('click', function (e) {
      var step = e.shiftKey && /^(back|forward)$/.test(button.dataset.do) ? SHORT_STEP : undefined;
      actions[button.dataset.do](step);
      button.blur();
    });
  });
  speeds.forEach(function (button) {
    button.addEventListener('click', function () {
      video.defaultPlaybackRate = video.playbackRate = Number(button.dataset.speed);
      speeds.forEach(function (other) { other.setAttribute('aria-pressed', String(other === button)); });
      button.blur();
    });
  });
  // A thumbnail plays its file; the file in the player, or one that failed,
  // does nothing (the panel controls it).
  items.forEach(function (item, i) {
    item.setAttribute('role', 'button');
    item.tabIndex = 0;
    item.setAttribute('aria-label', 'Play: ' + titleOf(i));
    function choose() { if (i !== current && !isFailed(i)) load(i, true); }
    item.addEventListener('click', choose);
    item.addEventListener('keydown', function (e) {  // other keys work as anywhere else
      if (e.key !== 'Enter' && e.key !== ' ') return;
      e.preventDefault();
      e.stopPropagation();
      choose();
    });
  });
  // A time in a video's note (the user, 23.12.2026) plays its file from that
  // moment, as its thumbnail would from the start. Ctrl, Shift, the middle
  // button, a row without a file and a file that could not be played follow
  // the link: YouTube at that second, or one's own file itself.
  document.addEventListener('click', function (e) {
    if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    var link = e.target.closest('.index .note a.t[data-t]');
    if (!link) return;
    var i = items.indexOf(link.closest('.row').querySelector('[data-file]'));
    if (i < 0 || isFailed(i)) return;
    e.preventDefault();
    var t = Number(link.dataset.t);
    if (i !== current) load(i, true);
    if (video.readyState >= 1) jump(t); else startAt = t;
    video.play().catch(function () {});
  });
  video.addEventListener('loadedmetadata', function () {
    if (startAt !== null) jump(startAt);
    startAt = null;
  });
  seek.addEventListener('input', function () { jump(Number(seek.value)); });
  video.addEventListener('loadedmetadata', function () {
    seek.max = video.duration;
    panel.querySelector('.total').textContent = clock(video.duration);
  });
  video.addEventListener('timeupdate', showTime);
  video.addEventListener('play', function () {
    buttons.toggle.textContent = '❚❚'; buttons.toggle.setAttribute('aria-label', 'Pause');
  });
  video.addEventListener('pause', function () {
    buttons.toggle.textContent = '▶'; buttons.toggle.setAttribute('aria-label', 'Play');
  });
  video.addEventListener('enterpictureinpicture', function () { body.classList.add('pip'); });
  video.addEventListener('leavepictureinpicture', function () { body.classList.remove('pip'); });
  if ('mediaSession' in navigator) {  // the browser's own controls (picture-in-picture, media keys)
    [['seekbackward', 'back'], ['seekforward', 'forward'],
     ['previoustrack', 'previous'], ['nexttrack', 'next']].forEach(function (pair) {
      try {
        navigator.mediaSession.setActionHandler(pair[0], function () {
          if (!buttons[pair[1]].disabled) actions[pair[1]]();
        });
      } catch (e) { /* not supported */ }
    });
  }
  // Keys as on a video's page (space, arrows, Ctrl+arrows), Shift+P and
  // Shift+N the previous and next file; a greyed button's key does nothing.
  document.addEventListener('keydown', function (e) {
    if (e.altKey || e.metaKey
        || /^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(e.target.tagName)) return;
    var key = (e.ctrlKey ? 'Ctrl+' : '') + (e.shiftKey ? 'Shift+' : '')
      + (e.key.length === 1 ? e.key.toUpperCase() : e.key);
    var action = {' ': ['toggle'], 'ArrowLeft': ['back'], 'ArrowRight': ['forward'],
                  'Shift+ArrowLeft': ['back', SHORT_STEP], 'Shift+ArrowRight': ['forward', SHORT_STEP],
                  'Ctrl+ArrowLeft': ['start'], 'Ctrl+ArrowRight': ['end'],
                  'Shift+P': ['previous'], 'Shift+N': ['next'], 'F': ['fullScreen']}[key];
    // (full screen has no button: it waits for the first play as Play does)
    if (action && !(buttons[action[0]] || buttons.toggle).disabled) {
      e.preventDefault();
      if (action[0] === 'fullScreen') fullScreen(); else actions[action[0]](action[1]);
    }
  });
  body.classList.add('player-open');
  setState();
})();
"""
