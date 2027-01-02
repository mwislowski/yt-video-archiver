"""The players of yt2html: the panel that plays a video file lying next to
the page, on a video's page and on an index.

A player is three things, put into the page by render.py and into the
index by index.py: the panel (render_page_player(), render_index_player()),
its CSS (PLAYER_CSS in every page and index, INDEX_PLAYER_CSS in an index
after it) and its script (PAGE_PLAYER_JS, INDEX_PLAYER_JS). The panel is
hidden by the CSS and shown by the script, so a page without JavaScript, or
without a video file, is as without the player. The CSS and the scripts
are files of the folder assets/.

Of the program's modules it imports only common.
"""

from __future__ import annotations

import json

from yt2html import common


# --------------------------------------------------------------------------
# What both players share
# --------------------------------------------------------------------------

# 0.25×: for language learning; 1.75× and 2×: lectures and podcasts
PLAYER_SPEEDS = ("0.25", "0.5", "0.75", "1", "1.25", "1.5", "1.75", "2")


# The parts of the panel both players have. The slider with the time now and
# the length:
SEEK_ROW = ('<div class="seek"><span class="now">0:00</span>'
            '<input type="range" min="0" max="0" step="0.1" value="0" aria-label="Position">'
            '<span class="total">0:00</span></div>')

# The symbols of the buttons, as the outline of each in a box of 24 × 20,
# its middle in the middle of the box, whole pixels where it has straight
# edges. Drawn, since a font's characters (|◀ ▶ ❚❚ ↺) stand at another height
# and have another size in each of them (the user, 02.01.2027). Pairs are
# mirror images; the arrows of ↺ and ↻ point the way the video goes; a tip
# goes 1 px into the bar or the triangle it points at, so no gap shows.
SYMBOLS = {
    "play": "M7 4v12l10-6z",
    "pause": "M6 4h4v12H6zM14 4h4v12h-4z",
    "start": "M6 4h2v12H6zM18 4v12L7 10z",
    "end": "M18 4h-2v12h2zM6 4v12l11-6z",
    "previous file": "M2 4h2v12H2zM13 4v12L3 10zM22 4v12l-10-6z",
    "next file": "M22 4h-2v12h2zM11 4v12l10-6zM2 4v12l10-6z",
    "sentence again": ("M5 12.6A7.1 7.1 0 1 0 13 4.6"
                       "L13.4 1.3L7.1 4.9L12.2 10L12.7 6.7A4.9 4.9 0 1 1 7.1 12.3z"),
    "next sentence": ("M19 12.6A7.1 7.1 0 1 1 11 4.6"
                      "L10.6 1.3L16.9 4.9L11.8 10L11.3 6.7A4.9 4.9 0 1 0 16.9 12.3z"),
}


def symbol(name: str) -> str:
    """One of SYMBOLS, in the button's colour (PLAYER_CSS); its class is for
    Play, which has both of its symbols and shows one (PLAYER_CORE_JS)."""
    kind = f' class="{name}"' if name in ("play", "pause") else ""
    return f'<svg{kind} viewBox="0 0 24 20" aria-hidden="true"><path d="{SYMBOLS[name]}"/></svg>'


# The buttons of the core's actions (PLAYER_CORE_JS): the action, the title
# (with its key), the spoken name, what it shows: one of SYMBOLS or a text.
# Buttons that show symbols or codes have an aria-label: the name screen
# readers and voice control use, invisible on the page.
CORE_BUTTONS = {
    "start": ("To the start (Ctrl+←)", "To the start", "start"),
    "back": ("10 s back (←)", "10 seconds back", "−10 s"),
    "toggle": ("Play / pause (space)", "Play", "play"),
    "forward": ("10 s forward (→)", "10 seconds forward", "+10 s"),
    "end": ("To the end (Ctrl+→)", "To the end", "end"),
}


def control_buttons(*buttons: str | tuple[str, str, str, str]) -> str:
    """The buttons of the first row, in the order given: a name is one of
    CORE_BUTTONS, a tuple a player's own (action, title, spoken name, one of
    SYMBOLS or a text). Play ("toggle") is the main one, in the accent colour,
    with the symbol of Pause beside its own."""
    out = []
    for button in buttons:
        do, title, label, shows = ((button, *CORE_BUTTONS[button]) if isinstance(button, str)
                                   else button)
        main = ' class="main"' if do == "toggle" else ""
        face = symbol(shows) if shows in SYMBOLS else common.esc(shows)
        if do == "toggle":
            face += symbol("pause")
        out.append(f'<button type="button" data-do="{do}"{main} title="{common.esc(title)}" '
                   f'aria-label="{common.esc(label)}">{face}</button>')
    return "".join(out)


def speed_row() -> str:
    """The row of speeds (PLAYER_SPEEDS), 1× pressed."""
    return '<div class="buttons speed">' + "".join(
        f'<button type="button" data-speed="{v}" aria-pressed="{str(v == "1").lower()}" '
        f'aria-label="Speed {v}">{v}×</button>' for v in PLAYER_SPEEDS) + '</div>'


# The script of a player is the core, the same in both, and the player's own
# part, which adds its actions and keys to the core's and says when they may
# run (player_script() puts the two together).
PLAYER_CORE_JS = "\n" + common.asset("player_core.js")


def player_script(own: str) -> str:
    """A player's whole script: the core and the player's own part, inside one
    function, so that the page gets no names of ours."""
    return f"\n(function () {{{PLAYER_CORE_JS}{own}}})();\n"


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
    time."""
    return (
        '<aside class="player" aria-label="Local video player" '
        f'data-files="{common.esc(json.dumps(video_files or [], ensure_ascii=False))}" '
        f'data-names="{common.esc(json.dumps(video_names, ensure_ascii=False))}" '
        f'data-qualities="{common.esc(json.dumps(qualities or {}))}" '
        f'data-language="{common.esc(language or "")}" '
        f'data-extensions="{" ".join(common.VIDEO_EXTENSIONS)}">'
        '<div class="screen"><video preload="metadata"></video></div>'
        + SEEK_ROW
        + '<div class="buttons">'
        + control_buttons(
            "start", "back",
            ("repeat", "Repeat sentence (Shift+S); twice quickly: previous",
             "Repeat sentence", "sentence again"),
            "toggle",
            ("next", "Next sentence (Shift+D)", "Next sentence", "next sentence"),
            "forward", "end")
        + '</div>'
        + speed_row()
        + '<div class="buttons follow">'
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
            '<button type="button" class="original" data-audio="" '
            f'data-lang="{common.esc(language or "")}" aria-pressed="true" '
            f'aria-label="{common.esc(original_label or "Original audio")}">'
            f'{common.esc(language or "orig")}</button>'
            + "".join('<button type="button" '
                      f'data-audio="{common.esc(file)}" data-lang="{common.esc(code)}" '
                      f'data-found="{common.esc(found)}" data-suffix="{common.esc(suffix)}" '
                      'aria-pressed="false" '
                      f'aria-label="{common.esc(label)}">{common.esc(code)}</button>'
                      for code, file, label, found, suffix in audio_tracks)
            + '</div>') if audio_tracks else '')
        + '<div class="now-playing" title="Show in the transcript"><div class="chapter"></div>'
        '<div class="line prev2"></div><div class="line prev"></div>'
        '<div class="line current"></div><div class="line translation"></div>'
        '<div class="line next"></div><div class="line next2"></div></div>'
        '</aside>')


# The look of the panel, of both players: the index has the page's CSS and
# adds INDEX_PLAYER_CSS. Its place in the page's CSS: render.py, CSS.
PLAYER_CSS = common.asset("player.css")


# The script of a page (the avatar's follows it in the same <script>,
# AVATAR_JS of render.py): it adds the player when a video file with the
# page's name (or the original yt-dlp name) lies next to it, makes timestamps
# play the local copy, shows the current chapter and sentences under the video
# and marks them on the page (Follow). Without the script, or without a video
# file, the page is exactly as before.
PAGE_PLAYER_JS = player_script("\n" + common.asset("page_player.js"))


# --------------------------------------------------------------------------
# The player of an index
# --------------------------------------------------------------------------

def render_index_player() -> str:
    """The player panel: hidden without the script (the index then is a plain
    list), always shown with it."""
    return (
        '<aside class="player ix-player" aria-label="Video player">'
        '<div class="screen ix-screen"><video preload="none"></video>'
        '<div class="ix-failed" hidden><div>This file could not be played.</div>'
        '<div class="ix-failed-title"></div></div></div>'
        + SEEK_ROW
        + '<div class="buttons ix-controls">'
        + control_buttons(
            ("previous", "Previous file (Shift+P)", "Previous file", "previous file"),
            "start", "back", "toggle", "forward", "end",
            ("next", "Next file (Shift+N)", "Next file", "next file"))
        + '<button type="button" data-do="autoplay" aria-pressed="false" '
        'title="Autoplay: play the next file when this one ends" aria-label="Autoplay">A</button>'
        '</div>'
        + speed_row()
        + '<div class="ix-playing"></div>'
        '</aside>')


# Added to PLAYER_CSS in an index (the end of INDEX_CSS, index.py).
INDEX_PLAYER_CSS = common.asset("index_player.css")


# The only script of the index: the player. The thumbnails (or round
# buttons) of rows with a video file play it; the panel plays one file at a
# time. Without the script the index is a plain list.
INDEX_PLAYER_JS = player_script("\n" + common.asset("index_player.js"))
