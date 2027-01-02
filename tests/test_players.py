"""The players in a real browser (Chromium, clicked with Playwright): what the
player of a video's page and the player of an index do alike, each test run
on both, and what only the page's player does around it (its tile, the times
on the page, finding the video and the extra audio).

Run with: uv run --group browser pytest --browser. The video is a real 1.5 s
WebM; for steps longer than that the video's time is replaced (spy()).
"""

import datetime as dt
import shutil
from pathlib import Path

import pytest

from yt2html import common, index, render, videofile

pytestmark = pytest.mark.browser

VIDEO = Path(__file__).parent / "data" / "short.webm"
DAY = dt.date(2026, 12, 30)
NAME = "Title [TESTVIDEO01]"
VIEW = {"width": 1280, "height": 800}

PLAYING = ("() => { const v = document.querySelector('video');"
           " return !v.paused && v.currentTime > 0; }")
PAUSED = "() => document.querySelector('video').paused"
READY = "() => document.querySelector('video').readyState >= 1"
FOCUS = "document.activeElement.tagName"
# what the play button says, and the symbol it shows of the two it has
SAYS = ("word => document.querySelector('.player [data-do=toggle]')"
        ".getAttribute('aria-label') === word")
SYMBOL = """() => Array.from(document.querySelectorAll('.player [data-do=toggle] svg'))
    .filter(e => getComputedStyle(e).display !== 'none').map(e => e.getAttribute('class')).join()"""
FULL = "document.fullscreenElement && document.fullscreenElement.className"

# the handlers a player gives the browser's media controls, kept to be called
MEDIA_HANDLERS = """
window.handlers = {};
if (navigator.mediaSession) navigator.mediaSession.setActionHandler = function (name, f) {
  window.handlers[name] = f;
};
"""

SPY = """([now, total]) => {
  const v = document.querySelector('video');
  v.pause();
  window.jumps = [];
  Object.defineProperty(v, 'currentTime', {get: () => now, set: t => window.jumps.push(t),
                                           configurable: true});
  Object.defineProperty(v, 'duration', {get: () => total, configurable: true});
}"""


def spy(page, now=50, total=100, blur=True):
    """The video paused at `now` s of `total`, every jump noted in
    window.jumps instead of made (the test video is 1.5 s)."""
    page.evaluate(SPY, [now, total])
    if blur:
        page.evaluate("document.activeElement.blur()")


def jumps(page) -> list:
    """The jumps since the last call."""
    return page.evaluate("() => window.jumps.splice(0)")


def page_html(info, spec=(("timed", None),), **more) -> str:
    return render.render_page(info, None, {}, DAY, transcript_spec=list(spec), **more)


def open_page(chromium, tmp_path, html, video=NAME + ".webm", name=NAME, viewport=None):
    """A video's page opened from the disk, its player still closed; `video`:
    the name of the video file next to it (None: no file)."""
    path = tmp_path / f"{name}.html"
    path.write_text(html, encoding="utf-8")
    if video:
        shutil.copy(VIDEO, tmp_path / video)
    page = chromium.new_page(viewport=viewport or VIEW)
    page.add_init_script(MEDIA_HANDLERS)
    page.goto(path.as_uri())
    return page


def open_player(chromium, tmp_path, html, viewport=None):
    """The page with its player open and the video's duration read."""
    page = open_page(chromium, tmp_path, html, viewport=viewport)
    page.click(".fact.play")
    page.wait_for_function(READY)
    return page


@pytest.fixture(params=["page", "index"])
def kind(request) -> str:
    return request.param


@pytest.fixture
def player(kind, chromium, tmp_path, info):
    """The player of a video's page or of an index with the test video in it:
    stopped at 0:00 and playing round (it never ends), no button in focus."""
    if kind == "page":
        page = open_player(chromium, tmp_path, page_html(info))
    else:
        shutil.copy(VIDEO, tmp_path / "a.webm")
        listing = tmp_path / "series.txt"
        listing.write_text("# Series\na.webm\n", encoding="utf-8")
        html, _ = index.render_index(index.read_list_file(str(listing)), {}, tmp_path)
        (tmp_path / "series.html").write_text(html, encoding="utf-8")
        page = chromium.new_page(viewport=VIEW)
        page.add_init_script(MEDIA_HANDLERS)
        page.goto((tmp_path / "series.html").as_uri())
        page.click(".index .row .thumb")
        page.wait_for_function(READY)
    page.evaluate("""() => { const v = document.querySelector('video');
        v.loop = true; v.pause(); v.currentTime = 0; document.activeElement.blur(); }""")
    page.wait_for_function(SAYS, arg="Play")
    yield page
    page.close()


# What both players do alike ---------------------------------------------------------

def test_space_and_the_play_button_play_and_pause(player):
    """The button shows and says what a press would do; a click leaves the
    focus on no button, so the space key stays the video's."""
    toggle = player.locator(".player [data-do=toggle]")
    assert player.evaluate(SYMBOL) == "play" and player.evaluate(PAUSED)
    player.keyboard.press(" ")
    player.wait_for_function(PLAYING)
    player.wait_for_function(SAYS, arg="Pause")
    assert player.evaluate(SYMBOL) == "pause"
    toggle.click()
    player.wait_for_function(PAUSED)
    player.wait_for_function(SAYS, arg="Play")
    assert player.evaluate(SYMBOL) == "play" and player.evaluate(FOCUS) == "BODY"
    toggle.click()
    player.wait_for_function(PLAYING)
    player.keyboard.press(" ")
    player.wait_for_function(PAUSED)


def test_a_click_on_the_picture_plays_and_pauses(player):
    """A click anywhere on the picture (the user, 02.01.2027) does at once
    what the play button does; the two clicks of a double click undo each
    other, so full screen leaves the video playing or stopped as it was."""
    picture = player.locator(".player video")
    picture.click(position={"x": 30, "y": 30})
    player.wait_for_function(PLAYING)
    picture.click()
    player.wait_for_function(PAUSED)
    picture.dblclick()
    player.wait_for_function(f"({FULL} || '').split(' ')[0] === 'screen'")
    assert player.evaluate(PAUSED)
    picture.click()                                   # on the full screen too
    player.wait_for_function(PLAYING)
    picture.dblclick()
    player.wait_for_function(f"!({FULL})")
    player.wait_for_function(PLAYING)


# each symbol of the first row: its size, how far its middle is from the button's, its
# outline, and whether it is one piece along its middle line
SYMBOLS = """() => Object.fromEntries(Array.from(document.querySelectorAll(
    '.player .buttons:not(.speed):not(.follow) [data-do]')).flatMap(button => {
  const svg = Array.from(button.querySelectorAll('svg'))
    .find(e => getComputedStyle(e).display !== 'none');
  if (!svg) return [];
  const path = svg.querySelector('path'), box = path.getBBox();
  const s = path.getBoundingClientRect(), b = button.getBoundingClientRect();
  let whole = true;
  for (let x = box.x + 0.25; x < box.x + box.width; x += 0.5)
    whole = whole && path.isPointInFill(new DOMPoint(x, 10));
  return [[button.dataset.do, [s.width, s.height, (s.left + s.right - b.left - b.right) / 2,
                               (s.top + s.bottom - b.top - b.bottom) / 2,
                               path.getAttribute('d'), whole]]];
}))"""


def test_the_symbols_stand_in_the_middle_and_match_in_pairs(player, kind):
    """The symbols are drawn, not characters of a font (the user, 02.01.2027:
    the index's next file was larger than the previous one, the sentence
    arrows stood low): each in the middle of its button, each pair alike, the
    bar and the triangles of the start, the end and the files in one piece."""
    symbols = player.evaluate(SYMBOLS)
    pairs = [("start", "end"), ("repeat", "next") if kind == "page" else ("previous", "next")]
    assert set(symbols) == {"toggle"}.union(*pairs)
    for width, height, aside, down, _, _ in symbols.values():
        assert width >= 10 and height >= 12 and abs(aside) < 0.5 and abs(down) < 0.5
    for one, other in pairs:
        assert symbols[one][:2] == pytest.approx(symbols[other][:2], abs=0.1)
        assert symbols[one][4] != symbols[other][4]   # (each points its own way)
    for name in {"start", "end"} | (set() if kind == "page" else {"previous", "next"}):
        assert symbols[name][5]
    heights = player.evaluate("""() => Array.from(document.querySelectorAll(
        '.player .buttons:not(.speed):not(.follow) button')).map(b => b.offsetHeight)""")
    assert set(heights) == {34}


def test_subtitles_keeps_its_word_and_dots_in_the_middle(chromium, tmp_path, info):
    """The word Subtitles with its dots, if any, stands in the middle of the
    button in each of its modes."""
    page = open_player(chromium, tmp_path, page_html(info))
    aside = """() => {
      const b = document.querySelector('.player [data-do=subtitles]'), word = new Range();
      word.selectNodeContents(b.firstChild);
      const r = [word, ...b.querySelectorAll('.dots i')].map(e => e.getBoundingClientRect());
      const q = b.getBoundingClientRect();
      return [r.length - 1, (r[0].left + r[r.length - 1].right - q.left - q.right) / 2];
    }"""
    for dots in (0, 1, 1, 2):
        found, off = page.evaluate(aside)
        assert found == dots and abs(off) < 0.5
        page.click(".player [data-do=subtitles]")
    page.close()


LABELS = """() => ['back', 'forward'].map(d => {
  const b = document.querySelector('.player [data-do=' + d + ']');
  return [b.textContent, b.title, b.getAttribute('aria-label')];
})"""
LONG = [["−10 s", "10 s back (←)", "10 seconds back"],
        ["+10 s", "10 s forward (→)", "10 seconds forward"]]
SHORT_WORDS = [["−3 s", "3 s back (Shift+←)", "3 seconds back"],
               ["+3 s", "3 s forward (Shift+→)", "3 seconds forward"]]


def test_the_arrows_and_their_buttons_step_ten_seconds_and_three_with_shift(player):
    """The arrows and the ±10 s buttons; with Shift 3 s, and the buttons say
    so while it is held (the user, 29.12.2026); the browser's own media
    controls 10 s, whatever they pass."""
    spy(player)
    for key in ("ArrowLeft", "ArrowRight", "Shift+ArrowLeft", "Shift+ArrowRight"):
        player.keyboard.press(key)
    assert jumps(player) == [40, 60, 47, 53]
    player.click(".player [data-do=back]")
    assert player.evaluate(FOCUS) == "BODY"
    player.click("h1")                                # a caret in the text, then Shift+click
    player.click(".player [data-do=back]", modifiers=["Shift"])
    assert player.evaluate("window.getSelection().isCollapsed")   # selects no text (Chromium)
    player.click(".player [data-do=forward]", modifiers=["Shift"])
    player.click(".player [data-do=forward]")
    assert jumps(player) == [40, 47, 53, 60]
    assert player.evaluate(LABELS) == LONG
    player.keyboard.down("Shift")
    assert player.evaluate(LABELS) == SHORT_WORDS
    player.keyboard.up("Shift")
    assert player.evaluate(LABELS) == LONG
    # Shift pressed in another window: the first move shows it; leaving the window ends it
    player.evaluate("document.dispatchEvent(new MouseEvent('mousemove', {shiftKey: true}))")
    assert player.evaluate(LABELS) == SHORT_WORDS
    player.evaluate("window.dispatchEvent(new Event('blur'))")
    assert player.evaluate(LABELS) == LONG
    player.evaluate("window.handlers.seekbackward({action: 'seekbackward'}); "
                    "window.handlers.seekforward({action: 'seekforward'})")
    assert jumps(player) == [40, 60]


def test_ctrl_arrows_and_their_buttons_go_to_the_start_and_the_end(player):
    """To the start always stops there; no step leaves the video."""
    player.keyboard.press(" ")
    player.wait_for_function(PLAYING)
    player.keyboard.press("Control+ArrowLeft")
    player.wait_for_function("() => { const v = document.querySelector('video');"
                             " return v.paused && v.currentTime === 0; }")
    player.keyboard.press(" ")
    player.wait_for_function(PLAYING)
    player.click(".player [data-do=start]")
    player.wait_for_function("() => { const v = document.querySelector('video');"
                             " return v.paused && v.currentTime === 0; }")
    spy(player, now=37, total=90)
    player.keyboard.press("Control+ArrowRight")
    player.click(".player [data-do=end]")
    player.keyboard.press("Control+ArrowLeft")
    assert jumps(player) == [90, 90, 0]
    spy(player, now=4, total=90)                      # 4 s in: 10 s back is the start
    player.keyboard.press("ArrowLeft")
    spy(player, now=85, total=90)                     # 5 s before the end: forward is the end
    player.keyboard.press("ArrowRight")
    assert jumps(player) == [90]
    spy(player, now=4, total=90)
    player.keyboard.press("ArrowLeft")
    assert jumps(player) == [0]


def test_a_speed_button_sets_the_speed_and_stays_pressed(player):
    pressed = """() => [...document.querySelectorAll('.player [data-speed]')]
        .filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.speed)"""
    rate = "document.querySelector('video').playbackRate"
    assert player.evaluate(pressed) == ["1"] and player.evaluate(rate) == 1
    for speed in ("0.25", "1.75"):
        player.click(f'.player [data-speed="{speed}"]')
        assert player.evaluate(rate) == float(speed)
        assert player.evaluate(pressed) == [speed]
        assert player.evaluate(FOCUS) == "BODY"


def test_the_slider_and_the_times_follow_the_video(player):
    shown = """() => { const p = document.querySelector('.player'),
        s = p.querySelector('.seek input');
        return [s.max, s.value, p.querySelector('.now').textContent,
                p.querySelector('.total').textContent]; }"""
    assert player.evaluate(shown) == ["1.5", "0", "0:00", "0:01"]
    # the slider moved by hand: the video goes there
    player.evaluate("""() => { const s = document.querySelector('.player .seek input');
        s.value = 0.9; s.dispatchEvent(new Event('input', {bubbles: true})); }""")
    assert player.evaluate("document.querySelector('video').currentTime") == pytest.approx(0.9)
    # the video moved: the slider and the time follow
    player.evaluate("document.querySelector('video').currentTime = 1.2")
    player.wait_for_function("() => document.querySelector('.player .seek input').value === '1.2'")
    assert player.evaluate(shown)[2] == "0:01"
    # minutes and hours: 12:34 of 1:02:05
    player.evaluate("""() => { const v = document.querySelector('video');
        Object.defineProperty(v, 'currentTime', {get: () => 754, configurable: true});
        Object.defineProperty(v, 'duration', {get: () => 3725, configurable: true});
        v.dispatchEvent(new Event('loadedmetadata')); v.dispatchEvent(new Event('timeupdate')); }""")
    assert player.evaluate(shown) == ["3725", "754", "12:34", "1:02:05"]


def test_f_and_a_double_click_fill_the_screen_with_the_picture(player):
    """Full screen (the user, 29.12.2026): the frame around the video, not
    the video (browsers show their own controls for a video), the keys still
    working, the cursor gone after 2 s without a move; F again leaves it."""
    player.keyboard.press("f")
    player.wait_for_function(f"({FULL} || '').split(' ')[0] === 'screen'")
    spy(player, blur=False)
    player.keyboard.press("ArrowLeft")                # the keys keep working
    assert jumps(player) == [40]
    player.wait_for_function("document.querySelector('.screen').classList.contains('still')",
                             timeout=4000)
    player.mouse.move(200, 200)
    player.mouse.move(210, 210)
    assert not player.evaluate("document.querySelector('.screen').classList.contains('still')")
    player.wait_for_function("document.querySelector('.screen').classList.contains('still')",
                             timeout=4000)            # and after the move again
    player.keyboard.press("F")
    player.wait_for_function(f"!({FULL})")
    player.wait_for_function("!document.querySelector('.screen').classList.contains('still')")
    player.dblclick(".player video")
    player.wait_for_function(f"({FULL} || '').split(' ')[0] === 'screen'")
    player.keyboard.press("Control+f")                # Ctrl+F stays the browser's find
    assert player.evaluate(f"({FULL} || '').split(' ')[0]") == "screen"


def test_keys_pressed_in_a_button_or_with_alt_are_not_the_player_s(player):
    """A key the player takes does nothing else (the page does not scroll);
    any other key, and every key while a button or a field has the focus or
    Alt is held, is left alone."""
    spy(player)
    press = """([key, more, from]) => !(from ? document.querySelector(from) : document.body)
        .dispatchEvent(new KeyboardEvent('keydown', Object.assign(
            {key: key, bubbles: true, cancelable: true}, more)))"""   # true: the player took it
    assert player.evaluate(press, ["ArrowLeft", {}, None]) is True
    assert player.evaluate(press, ["x", {}, None]) is False
    assert player.evaluate(press, ["ArrowLeft", {"altKey": True}, None]) is False
    assert player.evaluate(press, ["ArrowLeft", {"metaKey": True}, None]) is False
    assert player.evaluate(press, ["ArrowLeft", {}, ".player [data-speed='2']"]) is False
    assert player.evaluate(press, ["ArrowLeft", {}, ".player .seek input"]) is False
    assert player.evaluate(press, ["ArrowRight", {}, None]) is True
    assert jumps(player) == [40, 60]


def test_in_the_browser_s_picture_in_picture_the_panel_gives_way(player):
    """The browser's own picture-in-picture window (there is no button for
    it): the panel is gone while the video is there."""
    marked = "document.body.classList.contains('pip')"
    assert not player.evaluate(marked) and player.locator(".player").is_visible()
    player.evaluate("document.querySelector('video')"
                    ".dispatchEvent(new Event('enterpictureinpicture'))")
    assert player.evaluate(marked) and player.locator(".player").is_hidden()
    player.evaluate("document.querySelector('video')"
                    ".dispatchEvent(new Event('leavepictureinpicture'))")
    assert not player.evaluate(marked) and player.locator(".player").is_visible()


# Only the page's player: its tile ---------------------------------------------------

def test_the_tile_opens_and_closes_the_player(chromium, tmp_path, info):
    """The tile shows once the video is found, named by its quality; it opens
    the panel and plays, and closes it and stops; closed, the keys and the
    times on the page are the page's again."""
    page = open_page(chromium, tmp_path, page_html(info))
    tile = page.locator(".fact.play")
    tile.wait_for()
    opened = "document.body.classList.contains('player-open')"
    assert not page.evaluate(opened) and page.locator(".player").is_hidden()
    assert tile.locator(".value").text_content() == "▶ Play"
    assert tile.locator(".label").text_content() == "144p"      # the test video: 32 × 18
    assert page.locator("a.t[title]").count() == 0
    tile.click()
    page.wait_for_function(PLAYING)
    assert page.evaluate(opened) and page.locator(".player").is_visible()
    assert tile.locator(".value").text_content() == "✕ Close"
    assert page.locator("a.t[data-t='83']").get_attribute("title") == "Play from 1:23"
    assert page.evaluate(FOCUS) == "BODY"
    page.evaluate("document.querySelector('video').currentTime = 0.7")
    tile.click()
    page.wait_for_function(PAUSED)
    assert not page.evaluate(opened) and page.locator(".player").is_hidden()
    assert tile.locator(".value").text_content() == "▶ Play"
    assert page.locator("a.t[title]").count() == 0
    at = page.evaluate("document.querySelector('video').currentTime")
    assert at >= 0.7                                  # the place is kept
    page.keyboard.press(" ")                          # closed: not the player's key
    page.keyboard.press("Control+ArrowLeft")
    page.wait_for_timeout(300)
    assert page.evaluate(PAUSED)
    assert page.evaluate("document.querySelector('video').currentTime") == at
    tile.click()                                      # and it plays on from there
    page.wait_for_function(PLAYING)
    assert page.evaluate("document.querySelector('video').currentTime") >= at
    tile.click()
    page.wait_for_function(PAUSED)
    spy(page)             # closed: no key, but the browser's own media controls still step
    page.keyboard.press("ArrowRight")
    page.evaluate("window.handlers.seekforward({action: 'seekforward'})")
    assert jumps(page) == [60]
    page.close()


# what became of a click: whether the player kept it from following its link
CLICKS = """() => { window.kept = [];
  document.addEventListener('click', e => { window.kept.push(e.defaultPrevented);
                                            e.preventDefault(); }); }"""


def test_the_times_on_the_page_play_the_local_copy_while_the_player_is_open(chromium, tmp_path,
                                                                           info):
    """Every time on the page and every sentence of the continuous transcript
    plays the copy from there while the player is open; closed, with Ctrl or
    while text is selected the click is the page's (the link to YouTube)."""
    page = open_page(chromium, tmp_path, page_html(info, (("timed", None), ("plain", None))))
    page.locator(".fact.play").wait_for()
    page.evaluate(CLICKS)                             # (after the player's own listener)
    kept = lambda: page.evaluate("() => window.kept.splice(0)")
    in_description = page.locator("a.t[data-t='83']").first
    in_description.click()                            # closed: the link's own
    assert kept() == [False]
    page.click(".fact.play")
    page.wait_for_function(READY)
    kept()
    spy(page, total=600)
    in_description.click()
    assert kept() == [True] and jumps(page) == [83]
    page.wait_for_function("() => !document.querySelector('video').paused")   # and it plays
    page.locator("#chapters a.t[data-t='264']").click()
    assert kept() == [True] and jumps(page) == [264]
    in_description.click(modifiers=["Control"])       # a new tab would open: the link's own
    assert kept() == [False] and jumps(page) == []
    sentence = page.locator("section.transcript:not(.with-timestamps) span[data-c='6']")
    sentence.click()
    assert kept() == [True] and jumps(page) == [6]
    page.evaluate("""() => { const s = document.querySelector(
        "section.transcript:not(.with-timestamps) span[data-c='6']");
        window.getSelection().selectAllChildren(s); }""")
    page.evaluate("""() => document.querySelector(
        "section.transcript:not(.with-timestamps) span[data-c='6']")
        .dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true}))""")
    assert kept() == [False] and jumps(page) == []    # selecting text: no jump
    page.close()


# Only the page's player: finding the files ------------------------------------------

@pytest.mark.parametrize("page_name, video, listed", [
    (NAME, NAME + ".webm", []),                               # as the page
    ("My name", "{yt-dlp}.mkv", []),                          # the page renamed: yt-dlp's name
    ("My name", "042 renamed [TESTVIDEO01].webm", ["042 renamed [TESTVIDEO01].webm"]),
    ("My #1 page ż", "My #1 page ż.m4v", []),                 # marks of an address, letters
])
def test_the_video_next_to_the_page_is_found(chromium, tmp_path, info, page_name, video, listed):
    """A browser cannot list a folder: the page tries the files found when it
    was made, its own name and yt-dlp's name, each with every extension."""
    video = video.replace("{yt-dlp}", videofile.video_names(info)[0])
    page = open_page(chromium, tmp_path, page_html(info, video_files=listed), video=video,
                     name=page_name)
    page.locator(".fact.play").wait_for()
    assert page.evaluate("decodeURIComponent(document.querySelector('video').src"
                         ".split('/').pop())") == video
    page.close()


def test_without_a_video_the_page_is_as_without_the_player(chromium, tmp_path, info):
    errors = []
    page = open_page(chromium, tmp_path, page_html(info, video_files=["gone [TESTVIDEO01].mp4"]),
                     video=None)
    page.on("pageerror", lambda error: errors.append(error))
    page.wait_for_function("""() => { const v = document.querySelector('video');
        return v.error && decodeURIComponent(v.src).endsWith('.mkv'); }""")   # the last name tried
    page.wait_for_timeout(200)
    assert page.locator(".fact.play").is_hidden() and page.locator(".player").is_hidden()
    assert not page.evaluate("document.body.classList.contains('has-video')")
    page.keyboard.press(" ")
    assert errors == []
    page.close()


# every Audio the page makes, kept to be looked at; playing round, as the test
# video does (the files are 1.5 s: a track that ended would count as stopped)
AUDIOS = """
window.audios = [];
const RealAudio = window.Audio;
window.Audio = function (src) { const a = new RealAudio(); window.audios.push(a);
                                a.loop = true; if (src) a.src = src; return a; };
"""


def test_another_audio_track_plays_instead_of_the_video_s_sound(chromium, tmp_path, info):
    """The tracks in the data (the user's files made by --video): each file is
    looked for as soon as the video is found, under the name found when the
    page was made, the page's name with the track's ending, the name saved; a
    track without a file is greyed at once. A track on: the video muted, the
    track at the video's time and speed, stopping and playing with it."""
    info[common.VIDEO_KEY] = {"extra_audio": [
        {"audio": "pl", "file": "Saved [TESTVIDEO01].pl.dubbed.m4a", "role": "dubbed", "size": 9},
        {"audio": "de", "file": "Saved [TESTVIDEO01].de.dubbed.m4a", "role": "dubbed", "size": 9},
        {"audio": "fr", "file": "Saved [TESTVIDEO01].fr.dubbed.m4a", "role": "dubbed", "size": 9}]}
    shutil.copy(VIDEO, tmp_path / "Saved [TESTVIDEO01].pl.dubbed.m4a")   # under the name saved
    shutil.copy(VIDEO, tmp_path / f"{NAME}.de.dubbed.m4a")               # renamed with the page
    path = tmp_path / f"{NAME}.html"
    path.write_text(page_html(info), encoding="utf-8")
    shutil.copy(VIDEO, tmp_path / f"{NAME}.webm")
    page = chromium.new_page(viewport=VIEW)
    page.add_init_script(AUDIOS)
    page.goto(path.as_uri())
    page.locator(".fact.play").wait_for()
    track = lambda code: page.locator(f'.player [data-audio][data-lang="{code}"]')
    page.wait_for_function("""() => document.querySelector('[data-lang=pl]').dataset.file
        && document.querySelector('[data-lang=de]').dataset.file
        && document.querySelector('[data-lang=fr]').disabled""")
    assert track("pl").get_attribute("data-file") == "Saved [TESTVIDEO01].pl.dubbed.m4a"
    assert track("de").get_attribute("data-file") == f"{NAME}.de.dubbed.m4a"
    page.click(".fact.play")
    page.wait_for_function(PLAYING)
    page.evaluate("document.querySelector('video').loop = true")
    page.click('.player [data-speed="0.5"]')
    page.evaluate("window.audios.length = 0")
    track("de").click()
    state = """() => { const v = document.querySelector('video'), a = window.audios.at(-1);
        return {muted: v.muted, playing: !a.paused, rate: a.playbackRate,
                file: decodeURIComponent(a.src.split('/').pop()), count: window.audios.length,
                pressed: [...document.querySelectorAll('.player [data-audio]')]
                    .filter(b => b.getAttribute('aria-pressed') === 'true')
                    .map(b => b.dataset.audio ? b.dataset.lang : 'original')}; }"""
    page.wait_for_function("() => window.audios.length && !window.audios.at(-1).paused")
    assert page.evaluate(state) == {"muted": True, "playing": True, "rate": 0.5, "count": 1,
                                    "file": f"{NAME}.de.dubbed.m4a", "pressed": ["de"]}
    page.keyboard.press(" ")                          # the track stops and plays with the video
    page.wait_for_function("() => window.audios.at(-1).paused")
    page.keyboard.press(" ")
    page.wait_for_function("() => !window.audios.at(-1).paused")
    page.click('.player [data-speed="1.5"]')
    page.wait_for_function("() => window.audios.at(-1).playbackRate === 1.5")
    page.click('.player [data-audio=""]')             # the original again: the video's sound
    page.wait_for_function("() => window.audios.at(-1).paused")
    assert page.evaluate("document.querySelector('video').muted") is False
    assert page.evaluate(state)["pressed"] == ["original"]
    page.close()


# Only the page's player: the lines under the video ----------------------------------

def video_at(page, seconds):
    """The video at that second of ten minutes, as the player then sees it."""
    spy(page, now=seconds, total=600)
    page.evaluate("document.querySelector('video').dispatchEvent(new Event('timeupdate'))")


def test_subtitles_and_chapters_show_their_lines_under_the_video(chromium, tmp_path, info):
    """Subtitles: the sentence; again: with one line before and after, with
    two, off (the dots on the button say which). Chapters: the chapter above
    them, alone without a sentence; turned off it keeps its line, so the
    sentences never move."""
    page = open_player(chromium, tmp_path, page_html(info))
    box = page.locator(".now-playing")
    lines = """() => Object.fromEntries(['prev2', 'prev', 'current', 'next', 'next2']
        .map(n => [n, document.querySelector('.now-playing .' + n).textContent])
        .filter(pair => pair[1]))"""
    dots = "[...document.querySelectorAll('[data-do=subtitles] .dots i')].map(i => i.className)"
    pressed = lambda name: page.get_attribute(f"[data-do={name}]", "aria-pressed")

    at = lambda seconds: video_at(page, seconds)
    assert box.is_hidden() and page.evaluate(dots) == [] and pressed("subtitles") == "false"
    at(125)                                           # the last sentence, in the second chapter
    page.click("[data-do=subtitles]")
    assert box.is_visible() and pressed("subtitles") == "true"
    assert page.evaluate(lines) == {"current": "[Music]"} and page.evaluate(dots) == [""]
    page.click("[data-do=subtitles]")
    assert page.evaluate(lines) == {"prev": "first line second line", "current": "[Music]"}
    assert page.evaluate(dots) == ["full"]
    page.click("[data-do=subtitles]")
    assert page.evaluate(lines) == {"prev2": "Hello and welcome", "prev": "first line second line",
                                    "current": "[Music]"}
    assert page.evaluate(dots) == ["full", "full"]
    at(7)                                             # the sentence in the middle
    assert page.evaluate(lines) == {"prev": "Hello and welcome", "next": "[Music]",
                                    "current": "first line second line"}
    chapter = """() => { const c = document.querySelector('.now-playing .chapter');
        return [c.textContent, getComputedStyle(c).visibility, c.offsetHeight > 0]; }"""
    assert page.evaluate(chapter) == ["Intro", "hidden", True]   # off: its line stays
    page.click("[data-do=chapters]")
    assert page.evaluate(chapter) == ["Intro", "visible", True] and pressed("chapters") == "true"
    assert page.locator("#chapters li.now").count() == 1
    page.click("[data-do=subtitles]")                 # Subtitles off: the chapter alone
    assert pressed("subtitles") == "false" and page.evaluate(dots) == []
    assert box.is_visible() and page.evaluate(lines) == {}
    at(125)
    assert page.evaluate(chapter)[0] == "Second part"
    assert page.locator("#chapters li.now").inner_text().endswith("Second part")
    page.click("[data-do=chapters]")
    assert box.is_hidden() and pressed("chapters") == "false"
    page.close()


def test_the_lines_leave_out_the_marks_of_a_new_speaker(chromium, tmp_path, info):
    """The continuous transcript writes a mark where the speaker changes;
    the sentence under the video is the words alone."""
    info[common.TRANSCRIPT_KEY]["cues"][1]["text"] = "first line >> second voice"
    page = open_player(chromium, tmp_path, page_html(info, (("plain", None),)))
    assert render.PLAIN_SPEAKER_MARK in page.content()
    page.click("[data-do=subtitles]")
    video_at(page, 7)
    assert page.inner_text(".now-playing .current") == "first line second voice"
    page.close()


@pytest.mark.parametrize("transcript, chapters, buttons", [
    (True, True, ["follow", "chapters", "subtitles"]),
    (True, False, ["follow", "subtitles"]),
    (False, True, ["chapters"]),
    (False, False, []),
])
def test_only_the_buttons_that_have_something_to_show(chromium, tmp_path, info, transcript,
                                                      chapters, buttons):
    if not transcript:
        info[common.TRANSCRIPT_KEY] = None
    if not chapters:
        info[common.MARKERS_KEY] = []
    page = open_player(chromium, tmp_path, page_html(info))
    assert page.evaluate("[...document.querySelectorAll('.player .buttons.follow [data-do]')]"
                         ".map(b => b.dataset.do)") == buttons
    assert page.locator(".player .buttons.follow").count() == (1 if buttons else 0)
    assert page.locator(".player .langs").count() == (1 if transcript else 0)
    page.close()


@pytest.mark.parametrize("language, noted, label", [
    ("en-US", None, "144p · en-US"),        # the size as YouTube names it, the audio's language
    ("en-US", "240p", "240p · en-US"),      # the name the data give this size
    ("zh-Hant-TW", None, "144p · zh"),      # a code too long for the tile: the language alone
    (None, None, "144p"),
])
def test_the_tile_names_the_quality_and_the_language(chromium, tmp_path, info, language, noted,
                                                     label):
    info["formats"] = [
        {"format_id": "137", "vcodec": "avc1.640028", "acodec": "none", "width": 32,
         "height": 18, "format_note": noted, "filesize": 9},
        {"format_id": "140", "vcodec": "none", "acodec": "mp4a.40.2", "language": language,
         "language_preference": 10, "filesize": 3}]
    page = open_page(chromium, tmp_path, page_html(info))
    tile = page.locator(".fact.play")
    tile.wait_for()
    assert tile.locator(".label").text_content() == label
    box = tile.bounding_box()
    assert (box["width"], box["height"]) == (120, 60)   # never wider than the other tiles
    page.close()
