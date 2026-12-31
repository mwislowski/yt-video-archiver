(function () {
  var body = document.body, panel = document.querySelector('.ix-player');
  if (!panel) return;
  var core = playerCore(panel), video = core.video, seek = core.seek, all = core.all;
  var jump = core.jump, actions = core.actions;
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
  function load(i, play) {
    if (current >= 0) rowOf(current).classList.remove('now');
    playOn = play;
    startAt = null;
    current = i;
    rowOf(i).classList.add('now');
    playing.textContent = titleOf(i);
    failedBox.hidden = true;
    seek.max = 0;
    panel.querySelector('.total').textContent = '0:00';
    video.preload = 'metadata';          // waiting: the duration and the first frame
    video.src = items[i].dataset.file;   // keeps the speed (defaultPlaybackRate)
    core.showTime();
    setState();
    if (play) core.play();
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
  // The index's own actions, added to the core's, with their keys (Shift+P
  // and Shift+N the previous and next file). An action whose button is greyed
  // does nothing, also from a key or the browser's media controls (full
  // screen has no button: it waits for the first play as Play does).
  actions.previous = function () { go(-1); };
  actions.next = function () { go(1); };
  actions.autoplay = function () {
    var on = buttons.autoplay.getAttribute('aria-pressed') !== 'true';
    buttons.autoplay.setAttribute('aria-pressed', String(on));
  };
  core.keys['Shift+P'] = ['previous'];
  core.keys['Shift+N'] = ['next'];
  core.enabled = function (action) { return !(buttons[action] || buttons.toggle).disabled; };
  core.media('previoustrack', 'previous');
  core.media('nexttrack', 'next');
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
    core.play();
  });
  video.addEventListener('loadedmetadata', function () {
    if (startAt !== null) jump(startAt);
    startAt = null;
  });
  body.classList.add('player-open');
  setState();
})();
