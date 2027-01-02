// What both players do alike: the keys, the buttons of the panel, the
// speeds, the slider with the times, full screen. A player's own part calls
// playerCore(panel) once and adds to what it returns: actions (what a button
// with data-do, a key or the browser's media controls can do), keys (which
// key does which action) and enabled (whether an action may run now).
function playerCore(panel) {
  var body = document.body, video = panel.querySelector('video');
  var seek = panel.querySelector('.seek input'), toggle = panel.querySelector('[data-do=toggle]');
  function all(selector, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(selector));
  }
  function clock(s) {
    s = Math.floor(s || 0);
    var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), sec = String(s % 60);
    return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + sec.padStart(2, '0');
  }
  function jump(t) { video.currentTime = Math.max(0, Math.min(video.duration || 0, t)); }
  function play() { video.play().catch(function () {}); }  // (a browser may refuse)
  function showTime() {
    seek.value = video.currentTime || 0;
    panel.querySelector('.now').textContent = clock(video.currentTime);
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
  // A click on the picture is Play (the user, 02.01.2027): at once, not after
  // a wait for a second click; the two of a double click undo each other.
  video.addEventListener('click', function () {
    if (core.enabled('toggle', 'picture')) core.actions.toggle();
  });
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
  // (also from the browser's media controls)
  function seconds(step) { return typeof step === 'number' ? step : 10; }
  var core = {
    video: video, seek: seek, frame: frame,
    all: all, jump: jump, play: play, showTime: showTime,
    actions: {
      start: function () { video.pause(); jump(0); },  // always stopped at the start
      end: function () { jump(video.duration); },
      back: function (step) { jump(video.currentTime - seconds(step)); },
      forward: function (step) { jump(video.currentTime + seconds(step)); },
      toggle: function () { if (video.paused) play(); else video.pause(); },
      fullScreen: fullScreen
    },
    // Space play/pause, arrows 10 s, Shift+arrows 3 s, Ctrl+arrows the start
    // and the end, F full screen: [action, its step]
    keys: {' ': ['toggle'], 'ArrowLeft': ['back'], 'ArrowRight': ['forward'],
           'Shift+ArrowLeft': ['back', SHORT_STEP], 'Shift+ArrowRight': ['forward', SHORT_STEP],
           'Ctrl+ArrowLeft': ['start'], 'Ctrl+ArrowRight': ['end'], 'F': ['fullScreen']},
    // whether an action may run now; `from`: 'key', 'media' or 'picture' (a
    // button that may not be used is disabled by its player)
    enabled: function (action, from) { return true; },
    // one of the browser's own controls (its picture-in-picture window, the
    // media keys) does an action
    media: function (name, action) {
      if (!('mediaSession' in navigator)) return;
      try {
        navigator.mediaSession.setActionHandler(name, function () {
          if (core.enabled(action, 'media')) core.actions[action]();
        });
      } catch (e) { /* not supported */ }
    }
  };
  all('[data-do]', panel).forEach(function (button) {
    button.addEventListener('click', function (e) {
      var step = e.shiftKey && /^(back|forward)$/.test(button.dataset.do) ? SHORT_STEP : undefined;
      core.actions[button.dataset.do](step);
      button.blur();  // so that the space key stays the video's
    });
  });
  var speeds = all('[data-speed]', panel);
  speeds.forEach(function (button) {
    button.addEventListener('click', function () {
      // (the default too: a file loaded later keeps the speed)
      video.defaultPlaybackRate = video.playbackRate = Number(button.dataset.speed);
      speeds.forEach(function (other) { other.setAttribute('aria-pressed', String(other === button)); });
      button.blur();
    });
  });
  seek.addEventListener('input', function () { jump(Number(seek.value)); });
  video.addEventListener('loadedmetadata', function () {
    seek.max = video.duration;
    panel.querySelector('.total').textContent = clock(video.duration);
  });
  video.addEventListener('timeupdate', showTime);
  // the play button shows and says what a press would do
  function showToggle(playing) {
    toggle.classList.toggle('playing', playing);
    toggle.setAttribute('aria-label', playing ? 'Pause' : 'Play');
  }
  video.addEventListener('play', function () { showToggle(true); });
  video.addEventListener('pause', function () { showToggle(false); });
  video.addEventListener('enterpictureinpicture', function () { body.classList.add('pip'); });
  video.addEventListener('leavepictureinpicture', function () { body.classList.remove('pip'); });
  core.media('seekbackward', 'back');
  core.media('seekforward', 'forward');
  document.addEventListener('keydown', function (e) {
    if (e.altKey || e.metaKey
        || /^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(e.target.tagName)) return;
    var key = (e.ctrlKey ? 'Ctrl+' : '') + (e.shiftKey ? 'Shift+' : '')
      + (e.key.length === 1 ? e.key.toUpperCase() : e.key);
    var action = core.keys[key];
    if (action && core.enabled(action[0], 'key')) {
      e.preventDefault();
      core.actions[action[0]](action[1]);
    }
  });
  return core;
}
