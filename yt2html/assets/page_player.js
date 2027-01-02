(function () {
  var body = document.body, panel = document.querySelector('.player');
  if (!panel) return;
  var core = playerCore(panel), video = core.video, all = core.all, jump = core.jump;
  var actions = core.actions, frame = core.frame;
  var tile = document.querySelector('.fact.play');
  var page = decodeURIComponent(location.pathname.split('/').pop()).replace(/\.html?$/i, '');
  var names = [page].concat(JSON.parse(panel.dataset.names || '[]'));
  var candidates = JSON.parse(panel.dataset.files || '[]').map(encodeURIComponent);
  names.forEach(function (name) {
    panel.dataset.extensions.split(' ').forEach(function (ext) {
      var file = encodeURIComponent(name + '.' + ext);
      if (candidates.indexOf(file) < 0) candidates.push(file);
    });
  });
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
  });
  probe(0);
  function isOpen() { return body.classList.contains('player-open'); }
  function indexAt(times, t) {  // the last index whose time is <= t, or -1
    var low = 0, high = times.length - 1, found = -1;
    while (low <= high) {
      var mid = (low + high) >> 1;
      if (times[mid] <= t + 0.05) { found = mid; low = mid + 1; } else { high = mid - 1; }
    }
    return found;
  }
  // ↺ (the user, 29.11.2026): to the start of the current sentence; within
  // its first 0.7 s (just after a jump, or a sentence that has only begun)
  // to the previous one, so clicks in a row go back sentence by sentence.
  // The 0.7 s is the listener's, whatever the speed `rate` (the user,
  // 02.01.2027: a second was too long, half a second too short). A jump of
  // more than 20 s (a long pause, music) or no sentence yet: 5 s back.
  function repeatTarget(times, t, rate) {
    var i = indexAt(times, t);
    if (i < 0) return t - 5;
    var target = (t - times[i]) / (rate || 1) < 0.7 && i > 0 ? times[i - 1] : times[i];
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
    core.play();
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
  // In full screen (the core's: the frame around the video) the sentence
  // under the video (Subtitles) is shown on the picture.
  var boxParent = box.parentNode, boxPlace = box.nextSibling;
  document.addEventListener('fullscreenchange', function () {
    if (document.fullscreenElement === frame) frame.appendChild(box);
    else if (box.parentNode === frame) boxParent.insertBefore(box, boxPlace);
  });
  // The page's own actions, added to the core's. The keys (Shift+S the
  // sentence again, Shift+left until 29.12.2026; Shift+D the next one), as
  // every key, only while the player is open; the browser's media controls
  // also when it is closed.
  core.keys['Shift+S'] = ['repeat'];
  core.keys['Shift+D'] = ['next'];
  core.enabled = function (action, from) { return from === 'media' || isOpen(); };
  // The sentence again (repeatTarget()); without a transcript 5 s back.
  actions.repeat = function () {
    var t = video.currentTime;
    jump(source ? repeatTarget(source.times, t, video.playbackRate) : t - 5);
  };
  // The next sentence (nextTarget()); without a transcript 5 s forward.
  actions.next = function () {
    var t = video.currentTime;
    jump(source ? nextTarget(source.times, t) : t + 5);
  };
  // Follow marks the current sentence in a transcript and keeps it in view,
  // starting with the one used last; pressed again it moves on to the next
  // transcript, and after the last one it is off.
  actions.follow = function () {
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
  };
  actions.chapters = function () { setChapters(!showChapters); };
  actions.subtitles = function () { setSubtitles((subtitles + 1) % 4); };
  tile.addEventListener('click', function () {
    tile.blur();  // so that the space key then pauses the video, not the tile
    if (isOpen()) {
      video.pause();
      if (document.pictureInPictureElement) document.exitPictureInPicture();
      setOpen(false);
    } else {
      setOpen(true);
      core.play();
    }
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
  video.addEventListener('timeupdate', function () { update(false); });
  video.addEventListener('seeked', function () { update(false); });
})();
