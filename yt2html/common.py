"""What every part of yt2html uses: the settings, the keys of its own data,
the formatting of numbers, dates and times, text made into HTML, a file
written whole or not at all, and the text of a file of the package.

The lowest module of the package: it imports none of the others.
"""

from __future__ import annotations

import datetime as dt
import html
import os
import re
import urllib.parse
import zlib
from importlib import resources
from pathlib import Path


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

# Default folder for generated pages: the current folder, i.e. wherever the
# command is run (for example the folder with the downloaded videos).
DEFAULT_OUTPUT_DIR = "."

# File name template (yt-dlp syntax). The default matches yt-dlp's own default
# "%(title)s [%(id)s].%(ext)s", so the page sits next to the downloaded video
# under the same base name.
OUTPUT_TEMPLATE = "%(title)s [%(id)s].%(ext)s"

DATE_FORMAT = "%d.%m.%Y"            # DD.MM.YYYY
THOUSANDS_SEPARATOR = " "      # no-break space: 1 234 567

AVATAR_SIZE = 80                    # requested pixel size (displayed at 40/24 px)
IMAGE_WORKERS = 8                   # parallel image downloads
IMAGE_TIMEOUT = 20                  # seconds per image request
IMAGE_RETRIES = 3

# --page: what the page has (defaults: comments up to DEFAULT_COMMENTS,
# snapshot tile, info cards yes, comment avatars with up to AVATARS_UP_TO
# comments on the page, theme auto) and ovr. (The user, 27.12.2026: 5000
# and avatars by the count, in place of 1000 and avatars always.)
DEFAULT_COMMENTS = 5000
AVATARS_UP_TO = 500

# YouTube answers "HTTP 429 Too Many Requests" to auto-translated captions
# requested soon after the video data was fetched (about a minute in early
# November 2026; since mid-November often for good, for yt-dlp alone too).
# Original captions are not affected. So a translation is requested once,
# a random 10-30 s after fetching started (a fixed delay may look automated;
# 70-100 s until 15.12.2026, 50-70 s until 24.12.2026: a longer wait did not
# make translations come more often), and not retried: refused, it is left
# out with a note (subtitle files: the run reports a failure, and the next run
# with --video tries again).
TRANSLATION_WAIT = (10, 30)
TRANSLATION_HINT = (" YouTube refuses auto-translated captions to downloads at times "
                    "(HTTP 429); try again later.")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)

YOUTUBE = "https://www.youtube.com"
# the starts of a YouTube address copied without "https://"
YOUTUBE_HOSTS = ("www.youtube.", "youtube.", "m.youtube.", "music.youtube.", "youtu.be/")
# A language code, as options, file names and list files write it: two or
# three letters, then any number of parts after "-" ("pl", "pt-BR",
# "zh-Hant-TW"); one pattern for all of them (the user, 28.12.2026).
LANGUAGE_CODE_PATTERN = r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*"
LANGUAGE_CODE = re.compile(LANGUAGE_CODE_PATTERN)

# The endings of video files: the page's player tries each of them, and a
# file with one of them is a video file to the whole program.
VIDEO_EXTENSIONS = ("mp4", "webm", "m4v", "mkv")


# --------------------------------------------------------------------------
# Keys of yt2html's own data in the info dict (and in --json add files),
# next to yt-dlp's fields
# --------------------------------------------------------------------------

# Date of fetching, stored so that --json use keeps the original snapshot date.
ARCHIVED_KEY = "yt2html_archived"

# Key under which the timestamp lists are stored in the info dict (and in a
# --json add file). Not a yt-dlp field.
MARKERS_KEY = "yt2html_marker_lists"

# Key for extra description elements (e.g. the AI-generated video summary).
EXTRAS_KEY = "yt2html_description_extras"

# Comment count as YouTube shows it ("116", "1.2K"). yt-dlp replaces its own
# `comment_count` with the number of downloaded comments when it fetches them.
YT_COUNT_KEY = "yt2html_youtube_comment_count"

# YouTube's message in place of the comments ("Comments are turned off."),
# None when there is none.
COMMENTS_MESSAGE_KEY = "yt2html_comments_message"

# The comment limit used when fetching (--page comments:N, by default
# DEFAULT_COMMENTS; None = all).
LIMIT_KEY = "yt2html_max_comments"
# Whether that limit was given (--page comments:N) or the default: false
# for the default; absent in data from before 0.17.1, taken as given (the
# number is shown as it is). The Command row shows a default limit by the
# comments on the page (about_command(); the user, 27.12.2026).
LIMIT_GIVEN_KEY = "yt2html_max_comments_given"
# On a page's view of saved data only, never saved: the limit given for
# this build (--page comments:N), for the Command row.
BUILD_LIMIT_KEY = "_yt2html_build_limit"

# The "License" row of the video details: {title, runs: [{text, url}]}.
LICENSE_KEY = "yt2html_license"

# The caption track YouTube's transcript panel opens with: {language, kind}.
CAPTION_KEY = "yt2html_default_caption_track"

# Languages YouTube can translate captions into: {code: name}.
TRANSLATIONS_KEY = "yt2html_translation_languages"

# The language of the audio track the watch page marks as the original
# (page_original_language()): "pl"; None when none is so marked (a video in
# one language, or a page without its audio tracks). Kept apart from yt-dlp's
# formats, which can come without any audio track (YOUTUBE.local.md 15.5).
ORIGINAL_AUDIO_KEY = "yt2html_original_audio_language"

# The original language set with --olang ("en"): it wins over everything the
# program finds (transcript_language(), the video's main audio, the
# Languages table); absent when not set.
OLANG_KEY = "yt2html_original_language_set"

# The transcript: {language, name, kind, cues: [{start, text}], translations:
# {lang: {language, name, cues}} (YouTube's), own: {lang: {language, name,
# cues, own: {file, date}}} (one's own, that --json merge took from an SRT
# file)}; absent without --transcript, and when none came (then NOT_SAVED_KEY
# notes why: transcript_gap()). All versions on the page are built from the
# same cues.
TRANSCRIPT_KEY = "yt2html_transcript"

# The author's info cards: [{type, title, url, image, details, message, start}];
# absent with --page cards:no, and when the watch page cannot be read (then
# NOT_SAVED_KEY notes it: CARDS_GAP; data saved before keep None).
CARDS_KEY = "yt2html_cards"

# The channel's avatar (image URL) from the watch page's owner row; yt-dlp
# gives it only for channel pages, not for videos.
CHANNEL_AVATAR_KEY = "yt2html_channel_avatar"
# the channels of a video made together (YouTube's Collaborations; the user,
# 10.12.2026), the owner first: [{name, channel_id, handle, subscribers,
# verified, avatar}]; only for such videos (parse_collaborators())
COLLABORATORS_KEY = "yt2html_collaborators"

# How the data was downloaded, for "About this copy": {yt2html: version,
# deno, signed_in: true only when the browser's cookies signed in to YouTube
# (the user, 16.12.2026; until 0.15.9 cookies_from_browser: the browser's
# name, still in older data, read by nothing)}.
DOWNLOAD_KEY = "yt2html_download"

# The files --video took or found next to the page, in the same run as the
# data: {date, parameters, video: {file, size, date?, quality, codec,
# video_format, audio, audio_codec, audio_format}, extra_audio: [{audio,
# role, file, size, date?, audio_format?}], subtitles: [{code, kind, file,
# size, date?, source?}]}. An entry with a date was downloaded that day (now,
# or in an earlier run whose saved data describe the same file); one without
# was only found next to the page. The Video file row and the yellow marks
# come from it.
VIDEO_KEY = "yt2html_video"

# The kind of an audio track (audio_kind()) as the format's address had it.
AUDIO_KIND_KEY = "yt2html_audio_kind"

# The playlist the video was archived from: {id, title, position, count}
# (position and count on the download day); None if not from a playlist.
PLAYLIST_KEY = "yt2html_playlist"

# What the copy lacks although a command asked for it (the user, 25.11.2026:
# one map for all of it): {key: {reason, date, again}}, the key in the words
# of the options: "transcript" (none at all), "transcript pl" (a translation),
# "transcript pl.author" (subtitles of their own). `again`: the same command
# asks for it again (a refusal, a failed download), else not (YouTube does not
# have it). The state now, without history (the runs are in UPDATES_KEY): an
# entry goes when what it names comes. The page and --json show read it.
NOT_SAVED_KEY = "yt2html_not_saved"

# What each run of --json add and --json refresh did to the saved data: [{date,
# time (the computer's own, without a time zone), timestamp (the same moment in
# seconds since 1970, UTC, as yt-dlp's epoch; runs from 20.12.2026 on, the
# user's wish: neutral, for a later use), yt2html, added: [text] ("translation
# pl", "subtitles pl (translated)"), refreshed: true for --json refresh,
# comments: {new, gone, back} when the comments were refreshed, unavailable:
# true for a --json refresh that found the video no longer on YouTube,
# replaced: the day of the copy before for --page ovr --json add, which carries
# the list into the copy made again (carry_history())}]; the copy's date stays.
# The page names only the runs (Downloaded row); the rest is for the data.
UPDATES_KEY = "yt2html_updates"

# --json refresh found the video no longer on YouTube (removed or private):
# {status, reason} as YouTube gives them (the reason as yt-dlp shows it). The
# state now, without history (the runs are in UPDATES_KEY); removed when a
# later --json refresh finds the video again.
UNAVAILABLE_KEY = "yt2html_unavailable"

# In a saved comment (--json refresh): the day it was first not on YouTube,
# the times it was missing and came back ([{from, until}]) and its earlier
# texts ([{text, until}]).
MISSING_SINCE_KEY = "yt2html_missing_since"
MISSING_HISTORY_KEY = "yt2html_missing"
EDITS_KEY = "yt2html_edits"
# The day a refresh added the comment (until 0.15.7; its day is now the first
# time's): left out at the next --json refresh (the user, 15.12.2026).
FIRST_SEEN_KEY = "yt2html_first_seen"

# In every saved comment: {first: {text, date, timestamp}, seen}. `first` is
# the time as it came the first time (YouTube's text, the day it counts from,
# yt-dlp's estimate), never changed: YouTube's "3 days ago" becomes "1 year
# ago", never more exact again. `seen` is the last day the comment came.
# yt-dlp's _time_text and timestamp stay beside it as YouTube gives them now
# (the user, 15.12.2026). Saved without it (before 0.15.8): its time as it is,
# counted from the day of the comments (comment_time()).
TIME_KEY = "yt2html_time"
# On a top-level comment: the day YouTube sent its replies empty, also when
# yt-dlp asked again (watch_empty_replies(); the user, 29.12.2026). From the
# last download of the comments: a refresh sets it again or drops it.
REPLIES_MISSING_KEY = "yt2html_replies_missing"

# --json refresh: the times the comments were turned off on YouTube (or no
# longer shown) after they had been saved: [{from, until?, turned_off}]; the
# last entry without "until" means they are off now (a note on the page).
COMMENTS_CLOSED_KEY = "yt2html_comments_closed"

# --json refresh: the earlier title, description and state on YouTube
# ([{until, title}], [{until, availability}], …; STATUS_KEYS); the page shows
# the current ones, the earlier state in the On YouTube row of About this copy.
PREVIOUS_KEY = "yt2html_previous"

# What --json refresh takes anew besides the comments: the counts.
REFRESHED_KEYS = ("view_count", "like_count", "channel_follower_count", YT_COUNT_KEY)
# ... and, keeping the earlier values in PREVIOUS_KEY, these: the title and
# description, and the video's state on YouTube (STATUS_KEYS).
STATUS_KEYS = ("availability", "age_limit", "live_status")
# ... and, without the earlier ones, these of the watch page read now, which
# a refresh reads anyway (the user, 29.12.2026; before, they stayed from the
# download): the description extras and the license; also the channel's
# avatar, when found, and the info cards, when asked for (CARDS_KEY). Not the
# transcript's track and languages (PAGE_CHOICE_KEYS): they go with the saved
# transcript.
WATCH_PAGE_REFRESHED = (EXTRAS_KEY, LICENSE_KEY)

# NOT_SAVED_KEY's notes of the watch page and what comes with it
WATCH_PAGE_GAP = "watch page"   # the video page not read, or read without the player data
CARDS_GAP = "cards"             # the cards asked for, the video page not read
COMMENTS_GAP = "comments"       # comments asked for: none came, or interrupted (note_comments())
VIDEO_GAP = "video"             # the video file asked for with --video did not come

# Keys filled from the watch page; all None when the page cannot be read.
PAGE_KEYS = (MARKERS_KEY, EXTRAS_KEY, YT_COUNT_KEY, COMMENTS_MESSAGE_KEY, LICENSE_KEY, CAPTION_KEY,
             TRANSLATIONS_KEY, CHANNEL_AVATAR_KEY, ORIGINAL_AUDIO_KEY, COLLABORATORS_KEY)


# --------------------------------------------------------------------------
# Formatting helpers
# --------------------------------------------------------------------------

def log(message: str) -> None:
    print(f"[yt2html] {message}", flush=True)


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def format_int(value) -> str:
    if value is None:
        return "—"
    return f"{int(value):,}".replace(",", THOUSANDS_SEPARATOR)


def plural(n: int, word: str) -> str:
    """'1 video', '2 videos'."""
    return f"{n} {word}" + ("" if n == 1 else "s")


def format_compact(value) -> str:
    """YouTube-style short number: 987, 1.23K, 45.6K, 1.2M (truncated)."""
    if value is None:
        return "—"
    n = int(value)
    for unit, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if n >= unit:
            v = n / unit
            decimals = 2 if v < 10 else 1 if v < 100 else 0
            factor = 10 ** decimals
            text = f"{int(v * factor) / factor:.{decimals}f}"
            if "." in text:
                text = text.rstrip("0").rstrip(".")
            return text + suffix
    return str(n)


def format_duration(seconds) -> str:
    if seconds is None:
        return "—"
    seconds = int(seconds)
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def format_timestamp(ts) -> str | None:
    """Unix timestamp -> DD.MM.YYYY in the computer's local time zone."""
    if ts is None:
        return None
    return dt.datetime.fromtimestamp(ts).strftime(DATE_FORMAT)


def format_date(iso: str) -> str:
    """"2026-11-20" -> "20.11.2026"."""
    return dt.date.fromisoformat(iso).strftime(DATE_FORMAT)


def published_day(info: dict) -> dt.date | None:
    """Publication day as YouTube shows it (premiere/stream start if any), in
    the computer's local time zone when yt-dlp gives the moment."""
    for key in ("release_timestamp", "timestamp"):
        if info.get(key) is not None:
            return dt.datetime.fromtimestamp(info[key]).date()
    for key in ("release_date", "upload_date"):
        try:
            return dt.datetime.strptime(info.get(key) or "", "%Y%m%d").date()
        except ValueError:
            continue
    return None


def published_date(info: dict) -> str:
    """The Published tile: DD.MM.YYYY, or a dash."""
    day = published_day(info)
    return day.strftime(DATE_FORMAT) if day else "—"


def avatar_hue(name: str) -> int:
    return zlib.crc32(utf8(name)) % 360


def initial_of(name: str) -> str:
    """The letter on a placeholder: the first letter or digit of the name
    (not "@", "(" or an emoji); none for a name without one, and for an
    unknown author or channel (the caller passes "")."""
    return next((ch.upper() for ch in name or "" if ch.isalnum()), "")


def channel_address(channel_id: str | None) -> str | None:
    """The lasting address of a channel, by its id ("UC…"). Not by its handle
    ("@name"): the owner can change a handle, YouTube keeps the old one for 14
    days and then someone else may take it, so in an old copy a handle link
    could lead to another channel."""
    return f"{YOUTUBE}/channel/{channel_id}" if channel_id else None


def utf8(text: str) -> bytes:
    """Text as UTF-8; a lone surrogate (half of a pair, which YouTube's texts
    may carry: review C5) becomes U+FFFD instead of failing the video."""
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError:
        return text.encode("utf-16", "surrogatepass").decode("utf-16", "replace").encode("utf-8")


def write_atomically(path: Path, content: str | bytes) -> None:
    """Write to a temporary file and rename it, so an interrupted run never
    leaves a cut-off file (a page or subtitles a later run would take as
    finished, saved data that would be lost)."""
    temporary = path.with_name(path.name + ".part")
    try:
        # bytes as they are, so a page has the same line ends on every system
        temporary.write_bytes(content if isinstance(content, bytes) else utf8(content))
        os.replace(temporary, path)
    except BaseException:
        try:
            temporary.unlink(missing_ok=True)   # (also on Ctrl+C) no ".part" left behind
        except OSError:
            pass
        raise


def asset(name: str) -> str:
    """The text of a file of the package's folder assets/: the CSS and the
    scripts of the pages and the index, plain files that the modules read
    once, when they are loaded."""
    return (resources.files("yt2html") / "assets" / name).read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# Turning plain text into HTML with clickable links
# --------------------------------------------------------------------------

# Marks that close or end what holds an address in other languages' texts and
# never stand unencoded in one (review B14): „…”, «…», 「…」, the full-width
# full stop and comma.
URL_STOP = "“”„«»‹›「」『』。、，"
# A timestamp as YouTube links it in texts: M:SS, MM:SS, H:MM:SS, HH:MM:SS,
# not inside a word, a number or another time (also in the notes of an index)
TIME_PATTERN = r"(?<![\w:.])(?:\d{1,2}:)?\d{1,2}:\d{2}(?![\w:])"
TOKEN_RE = re.compile(
    r"""
    (?P<url>\bhttps?://[^\s<>"{STOP}]+|\bwww\.[^\s<>"{STOP}]+\.[^\s<>"{STOP}]+)
  | (?P<time>{TIME})
  | (?P<tag>(?<![\w&#/])\#\w+)
  | (?P<mention>(?<![\w.@/])@\w[\w.\-]{2,29})
    """.replace("{STOP}", URL_STOP).replace("{TIME}", TIME_PATTERN),
    re.VERBOSE,
)

TRAILING_PUNCTUATION = ".,;:!?'…"


def trim_url(url: str) -> tuple[str, str]:
    """Split trailing punctuation (and unbalanced brackets) off a URL."""
    tail = ""
    while url:
        last = url[-1]
        if last in TRAILING_PUNCTUATION:
            pass
        elif last == ")" and url.count("(") < url.count(")"):
            pass
        elif last == "]" and url.count("[") < url.count("]"):
            pass
        else:
            break
        tail = last + tail
        url = url[:-1]
    return url, tail


def link(href: str, text: str) -> str:
    """A link opening in a new tab; `text` is escaped."""
    return link_html(href, esc(text))


def link_html(href: str, inner_html: str) -> str:
    """Like link(), but around HTML that is already escaped."""
    return (f'<a href="{esc(href)}" target="_blank" '
            f'rel="noopener noreferrer">{inner_html}</a>')


def time_link(video_id: str, start: float, text: str | None = None) -> str:
    """A timestamp linking to the video at that second (plain text without an id).

    `class="t"` and `data-t` (seconds) let the player script play the local
    copy from there instead of opening YouTube while the player is open."""
    seconds = int(start)
    text = text or format_duration(seconds)
    if not video_id:
        return esc(text)
    return (f'<a class="t" data-t="{seconds}" '
            f'href="{esc(f"{YOUTUBE}/watch?v={video_id}&t={seconds}s")}" '
            f'target="_blank" rel="noopener noreferrer">{esc(text)}</a>')


def note_html(note: str | None) -> str:
    """The grey note after a section heading (information added by yt2html)."""
    return f' <span class="source">{esc(note)}</span>' if note else ""


# U+2028 and U+2029: a line and a paragraph end for Unicode, a space for a
# browser, also with white-space: pre-wrap (Chromium, 20.12.2026).
LINE_SEPARATORS = re.compile("[\u2028\u2029]")


def time_seconds(token: str, duration) -> int | None:
    """The second a timestamp such as 1:30 or 1:02:03 points to (minutes and
    seconds as on YouTube), or None when it is no time within the video:
    seconds or minutes of 60 or more, or past `duration` (None: unknown,
    every such time counts). Shared by the pages and the notes of the index."""
    parts = [int(part) for part in token.split(":")]
    seconds = sum(part * 60 ** i for i, part in enumerate(reversed(parts)))
    if parts[-1] >= 60 or (len(parts) == 3 and parts[-2] >= 60):
        return None
    return seconds if duration is None or seconds <= duration else None


def linkify(text: str, video_id: str | None, duration) -> str:
    """Escape text and turn URLs, timestamps, #hashtags and @handles into links.
    U+2028 and U+2029 become a new line, as the index shows them (the user's
    choice 20.12.2026; the data keep them as YouTube sent them)."""
    text = LINE_SEPARATORS.sub("\n", text or "")
    out = []
    pos = 0
    for m in TOKEN_RE.finditer(text or ""):
        out.append(esc(text[pos:m.start()]))
        pos = m.end()
        token = m.group(0)
        kind = m.lastgroup
        if kind == "url":
            url, tail = trim_url(token)
            href = url if url.startswith("http") else "https://" + url
            out.append(link(href, url) + esc(tail))
        elif kind == "time":
            seconds = time_seconds(token, duration)
            if video_id and seconds is not None:
                out.append(time_link(video_id, seconds, token))
            else:
                out.append(esc(token))
        elif kind == "tag":
            name = token[1:]
            if name.isdigit() or name.startswith("_"):
                out.append(esc(token))
            else:
                out.append(link(f"{YOUTUBE}/hashtag/{name.lower()}", token))
        elif kind == "mention":
            handle = token.rstrip(".-")
            out.append(link(f"{YOUTUBE}/{handle}", handle) + esc(token[len(handle):]))
    out.append(esc((text or "")[pos:]))
    return "".join(out)


# --------------------------------------------------------------------------
# A video's id: in an address, in the names of its files
# --------------------------------------------------------------------------

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")


def video_id_from_url(url: str) -> str | None:
    """The 11-character video id of a YouTube video URL, without any request.

    Works for watch?v=, youtu.be/, shorts/ and bare ids; None if the URL is
    not a single video (or not recognised), e.g. a playlist.
    """
    from yt_dlp.extractor.youtube import YoutubeIE
    try:
        if YoutubeIE.suitable(url):
            return YoutubeIE.extract_id(url)
    except Exception:
        pass
    # yt-dlp leaves watch URLs with &list= to its playlist extractor; the
    # video id is still the v= parameter.
    parts = urllib.parse.urlsplit(url)
    if "youtube" in parts.netloc:
        video = urllib.parse.parse_qs(parts.query).get("v", [""])[0]
        if VIDEO_ID.fullmatch(video):
            return video
    return None


def playlist_id_from_url(url: str) -> str | None:
    """The id of a YouTube playlist URL (/playlist?list=...) or of a bare
    playlist id, without any request. None for anything else; a watch URL
    with &list= is a video, as in yt-dlp."""
    from yt_dlp.extractor.youtube import YoutubePlaylistIE
    if video_id_from_url(url):
        return None
    try:
        if "/" not in url and YoutubePlaylistIE.suitable(url):
            return url
    except Exception:
        return None
    parts = urllib.parse.urlsplit(url)
    if "youtube" in parts.netloc and parts.path.rstrip("/") == "/playlist":
        return urllib.parse.parse_qs(parts.query).get("list", [None])[0]
    return None


BRACKETED = re.compile(r"\[([A-Za-z0-9_-]+)\]")


def id_in_name(text: str, playlists: bool = True) -> str | None:
    """The video id (or, with `playlists`, the playlist id) a file name carries
    in square brackets, anywhere in the name, whatever its extension: the last
    bracketed part that is a valid id ("Song [Remix] [ID] (copy).mp4" -> ID).
    Only the file name counts, not its folders."""
    name = re.split(r"[\\/]", text.strip())[-1]
    for found in reversed(BRACKETED.findall(name)):
        if VIDEO_ID.fullmatch(found) or (playlists and playlist_id_from_url(found)):
            return found
    return None


def source_video_id(source: str) -> str | None:
    """The video id of a source: from its address, or for a saved data file
    (--json add, --json refresh) from the id in its name."""
    if source.lower().endswith(".json"):
        return id_in_name(source, playlists=False)
    return video_id_from_url(source)


def source_from_page_name(text: str) -> str:
    """A file name with a video or playlist id in square brackets (a page, an
    index, a video, saved data: "Title [VIDEO_ID].html", "Title [ID].mp4",
    "Title [PLAYLIST_ID]") as the URL of that video or playlist; anything else
    unchanged. A bare id is already understood by yt-dlp."""
    found = None if "://" in text else id_in_name(text)
    if not found:
        return text
    if VIDEO_ID.fullmatch(found):
        return f"{YOUTUBE}/watch?v={found}"
    return f"{YOUTUBE}/playlist?list={found}"


def is_channel_url(url: str) -> bool:
    """True for a YouTube channel URL (@handle, /channel/..., /c/... and
    their tabs), recognised without any request."""
    from yt_dlp.extractor.youtube import YoutubeTabIE
    if video_id_from_url(url) or playlist_id_from_url(url):
        return False
    try:
        return YoutubeTabIE.suitable(url)
    except Exception:
        return False


def with_scheme(text: str) -> str:
    """A YouTube address copied without "https://" (a "/" after the host:
    "YouTube.Rewind.2018.mp4" is a file name, review C3) gets it; anything
    else stays as it is. In the command and in a list file alike (review D5)."""
    if "://" not in text and text.lower().startswith(YOUTUBE_HOSTS) and "/" in text:
        return "https://" + text
    return text


_SEVERAL_NOTED: set[tuple] = set()


def files_with_id(folder: Path, ident: str | None, extensions: tuple[str, ...]) -> list[Path]:
    """Files in `folder` (not its subfolders) whose name contains "[ident]"
    anywhere and ends with one of `extensions` (any case); the rest of the name
    does not matter. Sorted by name."""
    if not ident or not folder.is_dir():
        return []
    mark = f"[{ident}]"
    return [p for p in sorted(folder.iterdir())
            if p.is_file() and mark in p.name and p.name.lower().endswith(extensions)]


def file_with_id(folder: Path, ident: str | None, extensions: tuple[str, ...],
                 what: str) -> Path | None:
    """The first of files_with_id(); several of them get a note (once)."""
    return first_of(files_with_id(folder, ident, extensions), folder, ident, what)


def first_of(found: list[Path], folder: Path, ident: str | None, what: str) -> Path | None:
    """The first of `found` (files with "[ident]" in `folder`); several of
    them get a note, once for each folder, id and kind of file (`what`)."""
    key = (str(folder), ident, what)
    if len(found) > 1 and key not in _SEVERAL_NOTED:
        _SEVERAL_NOTED.add(key)
        log(f"Note: several {what} for [{ident}] in {folder}: "
            + ", ".join(p.name for p in found) + f"; using {found[0].name}")
    return found[0] if found else None


def file_by_suffix(folder: Path, ident: str | None, suffix: str, what: str) -> Path | None:
    """The file next to the page with the video's id and this ending, by the
    rule for all files with an id (files_with_id()): renamed files are found
    as long as both parts stay."""
    return file_with_id(folder, ident, (suffix.lower(),), what)


def existing_page(output_dir: Path, video_id: str | None) -> Path | None:
    """The page of this video in the output folder, not its subfolders: any
    ".html" file with "[id]" in its name, so pages may be renamed freely as
    long as that part stays."""
    return file_with_id(output_dir, video_id, (".html",), "pages")


def has_wildcards(text: str) -> bool:
    return "*" in text or "?" in text


# --------------------------------------------------------------------------
# A command shown to the user: its parts
# --------------------------------------------------------------------------

def command_source(video_id: str) -> str:
    """A video in a command shown to the user: its id, or its address when
    the id starts with "-" (taken for an option; PowerShell 5.1 may drop a
    "--" before it)."""
    return f"{YOUTUBE}/watch?v={video_id}" if video_id.startswith("-") else video_id


def folder_option(folder: Path) -> str:
    """` -o "FOLDER"` for a command shown to the user, when the files are
    not in the current folder."""
    return "" if folder == Path(DEFAULT_OUTPUT_DIR) else f' -o "{folder}"'


def kept_page(options: dict | None, version: str | None = None, load: bool = False) -> str:
    """The --page and --transcript that make the page again as it is, from
    its options (read_page_options(); the user, 17.12.2026: a command that
    asks again must not take the page's sections away), with `version` added
    to its versions and, with `load`, --json use:given first. For a page without
    options (or none): as before, `version` beside the original, or the
    transcript with load."""
    if options is None:
        return ((" --json use:given" if load else "")
                + (f" --transcript plain,{version}" if version else
                   " --transcript" if load else ""))
    versions = [item for item in (options.get("transcript") or "").split(",") if item]
    if version and version not in versions:
        versions = (versions or ["plain"]) + [version]
    return ((" --json use:given" if load else "")
            + (f" --page {options['page']}" if options.get("page") else "")
            + (f" --transcript {','.join(versions)}" if versions else ""))


def again_as_it_is(page: Path | None) -> str:
    """The --json use that makes a page from its data again as it is: with
    the page's own options (--json use alone; the user, 28.12 and 31.12.2026),
    else (no page) with the transcript."""
    return " --json use" if page else kept_page(None, load=True)
