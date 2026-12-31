"""What yt2html gets from YouTube, and how: yt-dlp's options and what it
says back, the watch page (for what yt-dlp does not return), the images, the
list of a playlist; the connection and a failure put in words; the notes of
what did not come.

A video's whole data is put together above this module (cli.fetch_info()):
that takes the transcript too. Of the program's modules it imports only
common.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import html
import json
import re
import shutil
import socket
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import yt_dlp
from yt_dlp.cookies import SUPPORTED_BROWSERS, SUPPORTED_KEYRINGS

import yt2html
from yt2html import common


# --------------------------------------------------------------------------
# yt-dlp: what a run tells it and what it says back
# --------------------------------------------------------------------------

# The format yt-dlp is told to "choose" when nothing is downloaded: a single
# format, so it does not plan to merge image and sound and warn about a missing
# ffmpeg (needed only to download a video).
NO_MERGE_FORMAT = "bv*/b/ba"


# BROWSER[+KEYRING][:PROFILE][::CONTAINER], as yt-dlp's own command line reads it
COOKIES_SPEC_RE = re.compile(r"""(?x)
    (?P<name>[^+:]+)
    (?:\s*\+\s*(?P<keyring>[^:]+))?
    (?:\s*:\s*(?!:)(?P<profile>.+?))?
    (?:\s*::\s*(?P<container>.+))?""")


def cookies_spec(spec: str) -> tuple:
    """'firefox:fTW1hk7Y.Profile 1' -> ('firefox', 'fTW1hk7Y.Profile 1', None, None):
    the tuple yt-dlp's library wants (browser, profile, keyring, container).
    The library takes no text; given one, it reads all of it as the browser."""
    match = COOKIES_SPEC_RE.fullmatch(spec.strip())
    if not match:
        raise ValueError(f"not a browser: {spec!r}")
    name, keyring, profile, container = match.group("name", "keyring", "profile", "container")
    name = name.strip().lower()
    if name not in SUPPORTED_BROWSERS:
        raise ValueError(f"unsupported browser {name!r}; use one of: "
                         + ", ".join(sorted(SUPPORTED_BROWSERS)))
    if keyring is not None:
        keyring = keyring.strip().upper()
        if keyring not in SUPPORTED_KEYRINGS:
            raise ValueError(f"unsupported keyring {keyring!r}; use one of: "
                             + ", ".join(sorted(SUPPORTED_KEYRINGS)))
    return name, profile, keyring, container


# "Sign in to confirm you're not a bot": YouTube's reason when it sends no
# formats, which yt-dlp passes on as a warning (raise_no_formats(), as the
# program sets ignore_no_formats_error); "Sign in to confirm your age" is not it.
BOT_CHECK_WORDS = "not a bot"
# what the run tells about it ((what happened, the advice)): in the fetched data
# only, as saved_form() keeps only the listed fields and the program's own keys
BOT_CHECK_KEY = "_bot_check"


def watch_bot_check(ydl) -> list[str]:
    """The warnings of `ydl` that say YouTube asked to confirm one is not a
    bot, as yt-dlp reports them; yt-dlp prints them as before."""
    seen = []
    report = getattr(ydl, "report_warning", None)
    if report is None:   # (the tests' stand-ins for yt-dlp)
        return seen

    def watched(message, *more, **named):
        if BOT_CHECK_WORDS in str(message).lower():
            seen.append(message)
        return report(message, *more, **named)
    ydl.report_warning = watched
    return seen


# yt-dlp's warning when YouTube sends a request for comments back without any
# (it asks again extractor_retries times, then goes on without them), and its
# note before it asks for the replies of a thread: "reply thread K (N/~T)", N
# the comments it has so far, the thread's comment the N-th (depth first;
# checked on real data, 28.12.2026).
EMPTY_REPLIES_WORDS = ("incomplete data received", "giving up")
REPLY_THREAD_NOTE = re.compile(r"Downloading comment API JSON reply thread \d+ \((\d+)/")


def watch_empty_replies(ydl) -> list[int]:
    """The reply threads YouTube sent empty while `ydl` runs, each as the
    number of its comment in yt-dlp's list (REPLY_THREAD_NOTE); yt-dlp
    prints its notes and warnings as before. Only threads its notes name:
    another request that comes back empty is not a thread's."""
    empty, thread = [], [None]
    screen = getattr(ydl, "to_screen", None)
    report = getattr(ydl, "report_warning", None)
    if screen is None or report is None:   # (the tests' stand-ins for yt-dlp)
        return empty

    def screened(message, *more, **named):
        if "API JSON" in str(message):
            found = REPLY_THREAD_NOTE.search(str(message))
            thread[0] = int(found.group(1)) if found else None
        return screen(message, *more, **named)

    def watched(message, *more, **named):
        text = str(message).lower()
        if thread[0] is not None and all(words in text for words in EMPTY_REPLIES_WORDS):
            empty.append(thread[0])
        return report(message, *more, **named)
    ydl.to_screen, ydl.report_warning = screened, watched
    return empty


def thread_of(comment: dict, by_id: dict) -> dict:
    """The top-level comment of `comment`'s thread (itself at the top)."""
    seen = set()
    while comment.get("parent") not in (None, "root") and comment.get("parent") in by_id \
            and id(comment) not in seen:
        seen.add(id(comment))
        comment = by_id[comment.get("parent")]
    return comment


def mark_empty_replies(info: dict, numbers: list[int], day: str) -> None:
    """REPLIES_MISSING_KEY on the comments whose replies came empty
    (watch_empty_replies()), with the console's note."""
    comments = info.get("comments")
    if not numbers or not isinstance(comments, list):
        return
    by_id = {c.get("id"): c for c in comments}
    marked = {}
    for number in numbers:
        if 1 <= number <= len(comments):
            comment = thread_of(comments[number - 1], by_id)   # (a reply came with it)
            comment[common.REPLIES_MISSING_KEY] = day
            marked[comment.get("id")] = comment
    if marked:
        common.log("  Note: YouTube sent the replies of "
                   f"{common.plural(len(marked), 'comment thread')} empty (also after 3 retries); "
                   "the page says where.")


# Videos refused in a row with "not a bot" that stop a run (the user,
# 28.12.2026): the next ones would be refused too.
BOT_STOP_AFTER = 2


class BotStop(Exception):
    """BOT_STOP_AFTER videos in a row refused because YouTube asked to
    confirm one is not a bot: the run stops, as at a lost connection."""


def bot_refusal(error: Exception) -> bool:
    """Whether a video failed because YouTube asked to confirm one is not a
    bot (its player data refused, playability_refusal())."""
    return isinstance(error, VideoUnavailable) and BOT_CHECK_WORDS in str(error).lower()


def bot_check(seen: list[str], args: argparse.Namespace) -> tuple[str, str] | None:
    """What to say when YouTube asked to confirm one is not a bot, and what
    may help: --cookies, or, when given, only time (the user, 06.12.2026)."""
    if not seen:
        return None
    if getattr(args, "cookies", None):
        return ("YouTube asked to confirm you're not a bot even with your browser's cookies",
                "try later")
    return "YouTube asked to confirm you're not a bot", "try later or with --cookies BROWSER"


# YouTube's words when it sends no video or audio formats (e.g. "Video
# unavailable. It was blocked due to the claimed content by SME."), kept with
# the day while the data have no formats (the user, 20.12.2026): {"date",
# "message"}; no message when YouTube gave none. Gone when a --video run
# saves a list with formats; a --json refresh leaves the formats as they are.
NO_FORMATS_KEY = "yt2html_no_formats"
# what yt-dlp adds to YouTube's words: its advice (cookies, the rate limit, a
# captcha), cut off
YT_DLP_ADVICE = (". YouTube is requiring a captcha", ". Your account has been rate-limited",
                 ". The current session has been rate-limited")


def youtube_words(text: str, advice: str = "") -> str:
    """YouTube's reason as yt-dlp passes it on, without what yt-dlp adds
    (`advice`: its sign-in hint), on one line."""
    for marker in (advice, *YT_DLP_ADVICE):
        if marker and marker in text:
            text = text[:text.index(marker)]
    return " ".join(text.split())


def watch_no_formats(ydl) -> list[str]:
    """YouTube's reasons for sending no formats, as yt-dlp's YouTube
    extractor passes them to raise_no_formats() (a warning, as the program
    sets ignore_no_formats_error); yt-dlp prints them as before."""
    said = []
    try:
        extractor = ydl.get_info_extractor("Youtube")
    except Exception:   # (the tests' stand-ins for yt-dlp)
        return said
    passing = getattr(extractor, "raise_no_formats", None)
    if passing is None:
        return said

    def watched(message, *more, **named):
        try:
            advice = extractor._youtube_login_hint
        except Exception:
            advice = ""
        said.append(youtube_words(str(message), advice))
        return passing(message, *more, **named)
    extractor.raise_no_formats = watched
    return said


def no_formats_text(info: dict, console: bool = False) -> str:
    """The one wording for data without formats (the user, 20.12.2026), on
    the page, in "About this copy" and in --json show; in the console
    (`console`) without the day."""
    said = info.get(NO_FORMATS_KEY) or {}
    day = said.get("date") or info.get(common.ARCHIVED_KEY)
    text = "YouTube sent no video or audio formats" + (
        f" on {common.format_date(day)}" if day and not console else "")
    if said.get("message"):
        return f"{text} with the message: {said['message']}"
    return (f"{text} without a message. This usually passes, so "
            + ("try again later." if console else "make the page again later."))


def note_bot_check(info: dict, seen: list[str], args: argparse.Namespace) -> None:
    """Fetched data for a page: the console says it once, and the data keep it
    for the run (uncertain_warning())."""
    said = bot_check(seen, args)
    if said:
        info[BOT_CHECK_KEY] = said
        common.log(f"  Note: {said[0]}, so some of the video's data may be missing; {said[1]}")


def download_record(ydl, args: argparse.Namespace) -> dict:
    """DOWNLOAD_KEY of a download: the version, whether Deno was there (yt-dlp
    needs a JavaScript runtime, by default Deno, for YouTube's full list of
    formats: Video formats section) and, only when so, that the browser's
    cookies signed in to YouTube: yt-dlp's is_authenticated after its
    requests (a session's cookies, not rotated away by YouTube meanwhile).
    --cookies that sign in to nothing: a note, the copy as a visitor's (the
    user, 16.12.2026)."""
    record = {"yt2html": yt2html.__version__, "deno": shutil.which("deno") is not None}
    if args.cookies:
        try:
            signed = bool(ydl.get_info_extractor("Youtube").is_authenticated)
        except Exception:   # (an older yt-dlp, a fake)
            signed = False
        if signed:
            record["signed_in"] = True
        else:
            common.log("  Note: the browser's cookies have no YouTube sign-in; "
                       "downloaded as a visitor.")
    return record


def audio_kind(fmt: dict) -> str | None:
    """YouTube's kind of the audio track (acont: original, dubbed, dubbed-auto,
    descriptive) from the xtags of the format's address (a query parameter,
    or a path part in HLS addresses); None without it. Undocumented, so the
    row falls back to yt-dlp's language preference when it is missing. The
    data file keeps it without the address (AUDIO_KIND_KEY)."""
    if fmt.get(common.AUDIO_KIND_KEY):
        return fmt[common.AUDIO_KIND_KEY]
    for key in ("url", "manifest_url"):
        found = re.search(r"xtags[=/]([^&/?#]+)", str(fmt.get(key) or ""))
        if found:
            tags = dict(part.partition("=")[::2]
                        for part in urllib.parse.unquote(found.group(1)).split(":"))
            return tags.get("acont")
    return None


# A later page of a list that YouTube sends without its videos ("Incomplete
# data received", after yt-dlp's retries) is only a warning by default: the
# list then ends there, as if it were YouTube's whole list. With this, it is
# an error, so a playlist is "could not be read" (the index uses the list it
# kept) instead of a shorter one.
WHOLE_LIST = {"raise_incomplete_data": [""]}


def fetch_playlist(url: str, args: argparse.Namespace) -> dict:
    """A playlist's data (title, channel, description, playlist_count, ...)
    with its flat entries: only the list of its videos, in playlist order,
    none of them extracted (one request per ~100 videos)."""
    opts = {"skip_download": True, "extract_flat": "in_playlist", "noprogress": True,
            "extractor_args": {"youtube": WHOLE_LIST}}
    if args.cookies:
        opts["cookiesfrombrowser"] = cookies_spec(args.cookies)
    with yt_dlp.YoutubeDL(opts) as ydl:
        # process=False: the entries are read as they are, without yt-dlp's
        # "Downloading item N of M" line for each of them.
        info = ydl.extract_info(url, download=False, process=False)
        for _ in range(3):  # follow a redirect to the real playlist
            if info.get("_type") not in ("url", "url_transparent"):
                break
            info = ydl.extract_info(info["url"], download=False, process=False,
                                    ie_key=info.get("ie_key"))
        if info.get("_type") != "playlist":
            raise ValueError("this URL does not lead to a playlist")
        return {**info, "entries": list(info.get("entries") or [])}


class Run:
    """What this run learned: the playlists read (for "About this copy" of
    their videos and for the index)."""

    def __init__(self):
        self.playlists: dict[str, dict] = {}  # playlist id -> its list (read_playlist())


def entry_video_id(entry: dict) -> str | None:
    """The video id of one entry of a flat playlist, None if it is not a video
    (e.g. a nested playlist or a channel)."""
    video_id = entry.get("id") or ""
    if common.VIDEO_ID.fullmatch(video_id):
        return video_id
    return common.video_id_from_url(entry.get("url") or "")


def read_playlist(source: str, args: argparse.Namespace, run: Run) -> dict:
    """Read a playlist's list (no video) and keep it in `run`: its id,
    title, address, channel (with the link the video pages use), count as
    YouTube gives it (unavailable videos included), description and the
    videos ({"id", "url"}, in playlist order, also twice if listed twice)."""
    common.log(f"Fetching playlist {source}")
    info = fetch_playlist(source, args)
    playlist_id = common.playlist_id_from_url(source) or source
    ids = [video_id for video_id in map(entry_video_id, info["entries"]) if video_id]
    section = {"playlist_id": playlist_id, "title": info.get("title") or playlist_id,
               "url": f"{common.YOUTUBE}/playlist?list={playlist_id}",
               "channel": info.get("channel") or info.get("uploader"),
               "channel_url": info.get("channel_url") or info.get("uploader_url"),  # by id first
               "count": info.get("playlist_count"), "description": info.get("description"),
               "entries": [{"id": video_id, "url": f"{common.YOUTUBE}/watch?v={video_id}"}
                           for video_id in ids]}
    run.playlists[playlist_id] = section
    return section


class TakeReached(Exception):
    """--take: a video would ask YouTube, but the run has taken its number."""


def taking(args: argparse.Namespace, ident: str | None) -> None:
    """--take, called just before a video's first question to YouTube: the
    video (with all its files) counts once, the run's videos up to the
    limit; past it, TakeReached, before anything is asked or written.
    Videos left as they are, without YouTube, do not count."""
    taken = getattr(args, "taken", None)
    if taken is None:
        taken = args.taken = set()
    if ident in taken:
        return
    limit = getattr(args, "take_limit", None)
    if limit is not None and len(taken) >= limit:
        raise TakeReached(ident)
    taken.add(ident)


def take_exhausted(args: argparse.Namespace) -> bool:
    """Whether --take's number is taken: no other video asks YouTube now."""
    limit = getattr(args, "take_limit", None)
    return limit is not None and len(getattr(args, "taken", None) or ()) >= limit


# --------------------------------------------------------------------------
# The connection, and a failure in words
# --------------------------------------------------------------------------

class NoConnection(Exception):
    """The computer cannot reach YouTube (the name does not resolve, the
    network is unreachable; the user's run of 25.11.2026): the run stops
    before anything of the video is written, so its page and data stay as
    they were and the next run does the rest; `partly`: files of --video
    were downloaded first, and the page and data describe them (review A4)."""

    def __init__(self, reason: str = "", partly: bool = False):
        super().__init__(reason)
        self.partly = partly


# A name that does not resolve: the connection lost, or one server's name
# (server_not_found() tells them apart); the server's name when the words have it.
NOT_RESOLVED = (r"getaddrinfo failed|Failed to resolve|Name or service not known"
                r"|nodename nor servname|Temporary failure in name resolution"
                r"|No address associated with hostname|\[Errno 1100[1-4]\]")
NOT_RESOLVED_RE = re.compile(NOT_RESOLVED, re.IGNORECASE)
SERVER_NAME_RE = re.compile(r"Failed to resolve '([^']+)'|host='([^']+)'")
# What a lost connection looks like in an error, unlike a refusal (HTTP 429)
# or a passing failure: the name does not resolve or there is no network.
NO_CONNECTION_RE = re.compile(
    NOT_RESOLVED + r"|Network is unreachable|No route to host|\[WinError 100(?:51|65)\]",
    re.IGNORECASE)


def no_connection(error: BaseException | None) -> bool:
    """Whether an error (or one it came from) is a lost connection."""
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        if NO_CONNECTION_RE.search(str(error)):
            return True
        info = getattr(error, "exc_info", None)   # yt-dlp's DownloadError
        inner = info[1] if isinstance(info, tuple) and len(info) > 1 else None
        error = error.__cause__ or error.__context__ or inner
    return False


def server_not_found(error: BaseException | None) -> str | None:
    """The reason when a file server YouTube named does not exist: its name
    does not resolve while YouTube's does (the user's run of 19.12.2026:
    rr4---sn-2oh0j5-53.googlevideo.com for about a day, on two networks).
    That file fails and the run goes on; None for any other failure, and
    when www.youtube.com does not resolve either (a lost connection)."""
    seen, server, found = set(), None, False
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        text = str(error)
        if NOT_RESOLVED_RE.search(text):
            found = True
            name = SERVER_NAME_RE.search(text)
            server = server or (name and (name.group(1) or name.group(2)))
        info = getattr(error, "exc_info", None)   # yt-dlp's DownloadError
        inner = info[1] if isinstance(info, tuple) and len(info) > 1 else None
        error = error.__cause__ or error.__context__ or inner
    if not found or not connected():
        return None
    return ("YouTube's file server" + (f" {server}" if server else "")
            + " was not found (the name does not resolve; www.youtube.com does)")


def connected() -> bool:
    """Whether YouTube's name resolves now: checked before a page made with
    YouTube's data replaces the one there, so a connection lost on the way
    does not leave it with placeholders for its images."""
    try:
        socket.getaddrinfo("www.youtube.com", 443)
        return True
    except OSError:
        return False


def failure_reason(error: Exception) -> str:
    """A short reason, e.g. "Private video. Sign in ...". An error that shows
    only the tuple of a library's ("('Connection aborted.',
    ConnectionResetError(10054, '…', …))") gives the system's own words
    instead (the user's run of 14.12.2026). yt-dlp's colours and its "\r"
    after "ERROR:" are left out (they gave "ERROR: " alone, 19.12.2026)."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", str(error)).strip()   # yt-dlp's colours
    if text.startswith("("):
        text = system_words(error) or text
    text = re.sub(r"^ERROR:\s*", "", text)   # also a "\r" after it (the user's console 19.12.2026)
    text = re.sub(r"^\[download\]\s*Got error:\s*", "", text)
    text = re.sub(r"^\[[^\]]+\]\s*[\w-]+:\s*", "", text)  # "[youtube] VIDEO_ID: "
    return (text.splitlines() or ["unknown error"])[0][:300]


def system_words(error: BaseException) -> str | None:
    """The words of the system error (an OSError with its text, as
    ConnectionResetError's "An existing connection was forcibly closed by the
    remote host") in an error or those it came from (raised from it, while
    handling it, or holding it among its arguments), or None."""
    seen, waiting = set(), [error]
    while waiting:
        error = waiting.pop(0)
        if error is None or id(error) in seen:
            continue
        seen.add(id(error))
        if isinstance(error, OSError) and error.strerror:
            return str(error.strerror)
        waiting += [error.__cause__, error.__context__,
                    *(a for a in error.args if isinstance(a, BaseException))]
    return None


def error_line(error: Exception) -> str:
    """An error for a note: its first line, at most 200 characters."""
    text = (str(error) or type(error).__name__).strip().splitlines()[0]
    return text if len(text) <= 200 else text[:199] + "…"


# --------------------------------------------------------------------------
# What did not come: the notes kept in the data (NOT_SAVED_KEY)
# --------------------------------------------------------------------------

def note_gap(gaps: dict, key: str, reason: str, again: bool) -> None:
    """What did not come, into `gaps` (a NOT_SAVED_KEY map): why, the day,
    and whether the same command asks for it again. A note given again with
    the same reason keeps its first day (the user, 11.12.2026: as the notes
    of images, comments and --video; a refusal repeated changes nothing)."""
    old = gaps.get(key) or {}
    date = (old.get("date") if old.get("reason") == reason and old.get("date")
            else dt.date.today().isoformat())
    gaps[key] = {"reason": reason, "date": date, "again": again}


def set_gaps(info: dict, gaps: dict) -> None:
    """NOT_SAVED_KEY as `gaps`; none when there are none."""
    if gaps:
        info[common.NOT_SAVED_KEY] = gaps
    else:
        info.pop(common.NOT_SAVED_KEY, None)


# --------------------------------------------------------------------------
# Reading the watch page (what yt-dlp does not return)
# --------------------------------------------------------------------------

class VideoUnavailable(Exception):
    """YouTube refused the video: the watch page has no video, only a
    playability status other than OK. `status` and `reason` as YouTube gives
    them; str() is the reason."""

    def __init__(self, status: str, reason: str):
        super().__init__(reason)
        self.status, self.reason = status, reason

    @property
    def gone(self) -> bool:
        """Removed (YouTube's status ERROR, except "try again later") or
        private: --json refresh records it. Any other refusal ("not a bot",
        sign in to confirm the age, try again later) may not last."""
        if self.status == "ERROR":
            return "try again later" not in self.reason.lower()
        return self.status == "LOGIN_REQUIRED" and self.reason.startswith("Private video")


def playability_refusal(player_response: dict) -> VideoUnavailable | None:
    """The refusal in the watch page's player data, or None. yt-dlp, told to
    ignore missing formats, only warns and returns an empty shell
    ("youtube video #ID"), so the program checks it itself. The text joins
    YouTube's reason and the error screen's description as yt-dlp does
    ("Video unavailable. This video is no longer available because ...")."""
    status = player_response.get("playabilityStatus") or {}
    if status.get("status") in (None, "OK") or player_response.get("videoDetails"):
        return None
    screen = (((status.get("errorScreen") or {}).get("playerInterstitialRenderer") or {})
              .get("content") or {}).get("interstitialViewModel") or {}
    reason = status.get("reason") or (screen.get("title") or {}).get("content") or status["status"]
    detail = (screen.get("description") or {}).get("content")
    if detail and detail != reason:
        reason = f"{reason}. {detail}"
    return VideoUnavailable(status["status"], reason)


def add_watch_page_data(ydl: yt_dlp.YoutubeDL, info: dict, cards: bool = True) -> None:
    """Fill PAGE_KEYS from the watch page, fetched once more.

    yt-dlp keeps only one timestamp list, as `chapters`, without its name and
    origin, replaces YouTube's comment count with the downloaded number, and
    returns nothing of the description extras, the license link or the
    default caption track. The page is fetched with yt-dlp's cookies and
    consent; ytInitialData and ytInitialPlayerResponse are read from it.
    If it cannot be read, all PAGE_KEYS are None and the page falls back to
    yt-dlp's data where it can; NOT_SAVED_KEY notes it (WATCH_PAGE_GAP, and
    CARDS_GAP for the cards), as it notes a page read without its player
    data (watch_page_status()). Info cards are read only if `cards` is true
    (--page cards:no leaves CARDS_KEY out and does nothing for them). Raises
    VideoUnavailable when YouTube refuses the video (playability_refusal()).
    """
    url = f"{common.YOUTUBE}/watch?v={info.get('id')}&hl=en"
    gaps = info.get(common.NOT_SAVED_KEY) or {}
    set_gaps(info, {key: entry for key, entry in gaps.items()   # this reading decides them
                    if key not in (common.WATCH_PAGE_GAP, common.CARDS_GAP)})
    try:
        common.log("Downloading chapters, timestamp lists and description extras...")
        with ydl.urlopen(url) as response:
            webpage = response.read().decode("utf-8", errors="replace")
        data = initial_data_of(webpage)
    except Exception as error:
        common.log(f"  Could not read them ({error}); using yt-dlp chapters instead.")
        info.update(dict.fromkeys(common.PAGE_KEYS))
        gaps = dict(info.get(common.NOT_SAVED_KEY) or {})
        note_gap(gaps, common.WATCH_PAGE_GAP, f"could not be read ({error_line(error)})",
                 again=False)
        if cards:
            info.pop(common.CARDS_KEY, None)
            note_gap(gaps, common.CARDS_GAP, "the video page was not read", again=False)
        set_gaps(info, gaps)
        return
    refusal = None
    try:
        player_response = embedded_json(webpage, "ytInitialPlayerResponse")
        refusal = playability_refusal(player_response)
        info[common.CAPTION_KEY] = default_caption_track(player_response)
        info[common.ORIGINAL_AUDIO_KEY] = page_original_language(player_response)
        info[common.TRANSLATIONS_KEY] = translation_languages(player_response)
        if info.get("like_count") is None:
            info["like_count"] = like_count(player_response)
    except Exception as error:
        info[common.CAPTION_KEY] = info[common.TRANSLATIONS_KEY] = None
        info[common.ORIGINAL_AUDIO_KEY] = None
        gaps = dict(info.get(common.NOT_SAVED_KEY) or {})
        note_gap(gaps, common.WATCH_PAGE_GAP, f"read without the player data ({error_line(error)})",
                 again=False)
        set_gaps(info, gaps)
    if refusal:
        raise refusal
    info[common.MARKERS_KEY] = parse_marker_lists(data, info.get("description") or "",
                                                  info.get("duration"))
    info[common.EXTRAS_KEY] = parse_description_extras(data)
    # the exact number when the comment section gives it, else the panel's
    # short form ("2K"): from the same moment as the views and likes
    info[common.YT_COUNT_KEY] = comment_header_count(ydl, info.get("id"), webpage, data) \
        or parse_comment_count(data)
    info[common.COMMENTS_MESSAGE_KEY] = parse_comments_message(data)
    info[common.LICENSE_KEY] = parse_license(data)
    info[common.CHANNEL_AVATAR_KEY] = parse_channel_avatar(data)
    set_collaborators(info, parse_collaborators(data))
    if cards:
        info[common.CARDS_KEY] = parse_cards(data)
        resolve_card_links(ydl, info[common.CARDS_KEY])


def unwrap_redirect(url: str) -> str:
    """YouTube's /redirect?q=<target> links -> the target address."""
    if "youtube.com/redirect" in url or url.startswith("/redirect"):
        target = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("q")
        if target:
            return target[0]
    return urllib.parse.urljoin(common.YOUTUBE, url)


def secondary_info(data: dict) -> list[dict]:
    """The videoSecondaryInfoRenderer blocks (channel row, license) of the watch page."""
    contents = ((((data.get("contents") or {}).get("twoColumnWatchNextResults") or {})
                 .get("results") or {}).get("results") or {}).get("contents") or []
    return [c["videoSecondaryInfoRenderer"] for c in contents
            if isinstance(c.get("videoSecondaryInfoRenderer"), dict)]


def parse_channel_avatar(data: dict) -> str | None:
    """The channel's avatar from the owner row under the video (largest size;
    the download asks for a small one anyway)."""
    for secondary in secondary_info(data):
        owner = (secondary.get("owner") or {}).get("videoOwnerRenderer") or {}
        sources = [t for t in (owner.get("thumbnail") or {}).get("thumbnails") or []
                   if t.get("url")]
        if sources:
            url = max(sources, key=lambda t: t.get("width") or 0)["url"]
            return urllib.parse.urljoin("https:", url)  # sometimes "//yt3..."
    return None


def set_collaborators(info: dict, channels: list[dict] | None) -> None:
    """COLLABORATORS_KEY (none for a video of one channel), and the owner's
    avatar, count and badge from it: yt-dlp reads these wrongly for such a
    video (the count from the words for screen readers, "161 thousand
    subscribers" as 161; no badge; no avatar)."""
    if not channels:
        info.pop(common.COLLABORATORS_KEY, None)
        return
    info[common.COLLABORATORS_KEY] = channels
    owner = channels[0]
    info[common.CHANNEL_AVATAR_KEY] = info.get(common.CHANNEL_AVATAR_KEY) or owner.get("avatar")
    if owner.get("subscribers") is not None:
        info["channel_follower_count"] = owner["subscribers"]
    info["channel_is_verified"] = owner.get("verified") or None


# Invisible marks of the text's direction around the parts of a line
DIRECTION_MARKS = re.compile("[\u200e\u200f\u2066-\u2069]")
VERIFIED_ICONS = ("CHECK_CIRCLE_FILLED", "CHECK_CIRCLE_THICK", "CHECK", "OFFICIAL_ARTIST_BADGE")


def subscriber_number(text: str) -> int | None:
    """"161K subscribers" -> 161000, "1.23M subscribers" -> 1230000 (as
    YouTube rounds it; None for anything else)."""
    found = re.fullmatch(r"([\d.,]+)([KMB]?) subscribers?", text.strip())
    if not found:
        return None
    try:
        number = float(found.group(1).replace(",", ""))
    except ValueError:
        return None
    return round(number * {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[found.group(2)])


def parse_collaborators(data: dict) -> list[dict] | None:
    """The channels of a video made together, from the Collaborators window
    of the owner row (YOUTUBE.local.md 1.3): each with its name, id, handle,
    subscribers (from "@handle • 161K subscribers"), badge and avatar; None
    for a video of one channel."""
    for secondary in secondary_info(data):
        owner = (secondary.get("owner") or {}).get("videoOwnerRenderer") or {}
        runs = (owner.get("attributedTitle") or {}).get("commandRuns") or []
        items = [(((((((run.get("onTap") or {}).get("innertubeCommand") or {})
                      .get("showDialogCommand") or {}).get("panelLoadingStrategy") or {})
                    .get("inlineContent") or {}).get("dialogViewModel") or {})
                  .get("customContent") or {}).get("listViewModel", {}).get("listItems")
                 for run in runs]
        items = next((found for found in items if found), None)
        if not items:
            continue
        channels = []
        for item in items:
            view = item.get("listItemViewModel") or {}
            title = view.get("title") or {}
            browse = next((((r.get("onTap") or {}).get("innertubeCommand") or {})
                           .get("browseEndpoint") for r in title.get("commandRuns") or []
                           if (((r.get("onTap") or {}).get("innertubeCommand") or {})
                               .get("browseEndpoint"))), {})
            parts = [part.strip() for part in DIRECTION_MARKS.sub(
                "", (view.get("subtitle") or {}).get("content") or "").split(" • ")]
            handle = next((part for part in parts if part.startswith("@")), None)
            count = next((part for part in parts
                          if part.endswith(("subscriber", "subscribers"))), "")
            icons = json.dumps(title.get("attachmentRuns") or [])
            sources = [source for source in (((view.get("leadingAccessory") or {})
                                              .get("avatarViewModel") or {}).get("image") or {})
                       .get("sources") or [] if source.get("url")]
            if not title.get("content"):
                continue
            channels.append({
                "name": title["content"],
                "channel_id": browse.get("browseId"),
                "handle": handle,
                "subscribers": subscriber_number(count),
                "verified": any(f'"{icon}"' in icons for icon in VERIFIED_ICONS),
                "avatar": (urllib.parse.urljoin("https:", max(
                    sources, key=lambda t: t.get("width") or 0)["url"]) if sources else None)})
        return channels if len(channels) > 1 else None
    return None


def parse_license(data: dict) -> dict | None:
    """The "License" row (e.g. Creative Commons) from the video's metadata rows.

    It is in videoSecondaryInfoRenderer.metadataRowContainer, not in the
    expanded description's "Video details", and only on videos whose author
    chose a license other than the standard YouTube one.
    """
    for secondary in secondary_info(data):
        rows = (((secondary.get("metadataRowContainer") or {})
                 .get("metadataRowContainerRenderer") or {}).get("rows") or [])
        for row in rows:
            renderer = row.get("metadataRowRenderer") or {}
            title = text_of(renderer.get("title")).strip()
            if title.lower() != "license":
                continue
            runs = []
            for part in renderer.get("contents") or []:
                if runs:
                    runs.append({"text": ", ", "url": None})
                for run in part.get("runs") or [{"text": text_of(part)}]:
                    url = (((run.get("navigationEndpoint") or {}).get("urlEndpoint") or {})
                           .get("url"))
                    runs.append({"text": run.get("text") or "",
                                 "url": unwrap_redirect(url) if url else None})
            if any(r["text"].strip() for r in runs):
                return {"title": title, "runs": runs}
    return None


def watch_page_status(info: dict) -> str:
    """"read", "partial" (read without the player data) or "failed", by the
    note of the watch page (WATCH_PAGE_GAP): with it, "partial" when the
    description extras came, else "failed"."""
    if common.WATCH_PAGE_GAP not in (info.get(common.NOT_SAVED_KEY) or {}):
        return "read"
    return "partial" if info.get(common.EXTRAS_KEY) is not None else "failed"


def license_of(info: dict) -> dict | None:
    """License to show; falls back to yt-dlp's plain-text `license`."""
    if common.LICENSE_KEY in info and watch_page_status(info) != "failed":
        return info[common.LICENSE_KEY]
    # Watch page not read (or an older JSON file): yt-dlp's text, no link.
    text = info.get("license")
    return {"title": "License", "runs": [{"text": text, "url": None}]} if text else None


def comment_section_token(data: dict) -> str | None:
    """The continuation token of the watch page's comment section (the
    itemSectionRenderer "comment-item-section"), with which YouTube sends
    its first part, the header with the count; None without the section."""
    results = (((data.get("contents") or {}).get("twoColumnWatchNextResults") or {})
               .get("results") or {}).get("results") or {}

    def token(node):
        if isinstance(node, dict):
            command = node.get("continuationCommand")
            if isinstance(command, dict) and command.get("token"):
                return command["token"]
            node = list(node.values())
        if isinstance(node, list):
            return next((found for found in map(token, node) if found), None)
        return None

    return next((token(item["itemSectionRenderer"]) for item in results.get("contents") or []
                 if (item.get("itemSectionRenderer") or {}).get("sectionIdentifier")
                 == "comment-item-section"), None)


def header_count(response: dict) -> str | None:
    """The comment count of the comment section's header in YouTube's
    answer ("1,522,077 Comments"; commentsHeaderRenderer, as yt-dlp reads
    it): its digits ("1522077"), "0" for "No comments"; None without a
    header or for a short form ("1.5K", never seen there)."""
    items = [item for endpoint in response.get("onResponseReceivedEndpoints") or []
             if isinstance(endpoint, dict)
             for action in endpoint.values() if isinstance(action, dict)
             for item in action.get("continuationItems") or [] if isinstance(item, dict)]
    header = next((item["commentsHeaderRenderer"] for item in items
                   if isinstance(item.get("commentsHeaderRenderer"), dict)), None)
    if header is None:
        return None
    text = (text_of(header.get("countText")) or text_of(header.get("commentsCount"))).strip()
    if text.lower().startswith("no "):
        return "0"
    if re.search(r"\d\s*[KMB]\b", text, re.IGNORECASE):   # a short form
        return None
    number = re.match(r"\d[\d,.\s\u00a0\u202f]*", text)
    return re.sub(r"\D", "", number.group()) if number else None

def comment_header_count(ydl: yt_dlp.YoutubeDL, video_id: str | None, webpage: str,
                         data: dict) -> str | None:
    """YouTube's exact comment count, as the comment section's header gives
    it (the user, 18.12.2026: the panel of the watch page has only "2K"; the
    header has "1,522,077 Comments" even in millions, with the replies, and
    comes whatever --page comments says). One request, the first of the
    comment section (`next` with comment_section_token()), in yt-dlp's
    session with its headers (extract_ytcfg(), generate_api_headers());
    None without a comment section or when it fails: the panel's text then."""
    token = comment_section_token(data)
    if not token:
        return None
    try:
        extractor = ydl.get_info_extractor("Youtube")
        ytcfg = extractor.extract_ytcfg(video_id, webpage) or {}   # (no context: KeyError)
        headers = {**extractor.generate_api_headers(ytcfg=ytcfg),
                   "Content-Type": "application/json"}
        body = json.dumps({"context": ytcfg["INNERTUBE_CONTEXT"], "continuation": token})
        request = yt_dlp.networking.Request(f"{common.YOUTUBE}/youtubei/v1/next?prettyPrint=false",
                                            data=body.encode(), headers=headers)
        with ydl.urlopen(request) as response:
            return header_count(json.loads(response.read().decode("utf-8", errors="replace")))
    except Exception:
        return None


def parse_comment_count(data: dict) -> str | None:
    """Comment count text from the comments panel header ("116", "1.2K")."""
    for panel in data.get("engagementPanels") or []:
        renderer = panel.get("engagementPanelSectionListRenderer") or {}
        if renderer.get("panelIdentifier") in ("engagement-panel-comments-section",
                                               "comment-item-section"):
            header = (renderer.get("header") or {}).get("engagementPanelTitleHeaderRenderer") or {}
            text = text_of(header.get("contextualInfo")).strip()
            if text:
                return text
    return None


def parse_comments_message(data: dict) -> str | None:
    """YouTube's message in place of the comments, from the comment section
    of the watch page (itemSectionRenderer "comment-item-section" with a
    messageRenderer): "Comments are turned off." without the "Learn more"
    link. None when the section holds comments, or there is no section."""
    results = (((data.get("contents") or {}).get("twoColumnWatchNextResults") or {})
               .get("results") or {}).get("results") or {}
    for item in results.get("contents") or []:
        section = item.get("itemSectionRenderer") or {}
        if section.get("sectionIdentifier") != "comment-item-section":
            continue
        for part in section.get("contents") or []:
            runs = ((part.get("messageRenderer") or {}).get("text") or {}).get("runs") or []
            text = "".join(run.get("text", "") for run in runs
                           if "navigationEndpoint" not in run).strip()
            if text:
                return text
    return None


def youtube_comment_count(info: dict) -> tuple[str | None, int | None]:
    """(text for the Comments tile, number) of the count YouTube shows.

    Exact counts (the comment section's header since 0.16.3,
    comment_header_count(); the panel below a thousand) are formatted like
    the other numbers; short forms such as "1.2K" (the panel, when the
    header could not be read, and data from before) are shown as they are,
    since the exact number is unknown.
    """
    text = info.get(common.YT_COUNT_KEY)
    if text:
        digits = text.replace(",", "").replace("\u00a0", "").replace(" ", "")
        if digits.isdigit():
            return common.format_int(int(digits)), int(digits)
        return text, yt_dlp.utils.parse_count(text)
    # Without the page data: yt-dlp's count is YouTube's when comments were
    # not downloaded; otherwise it is the downloaded number, which equals the
    # available comments only for a complete download without a limit.
    count = info.get("comment_count")
    complete = common.LIMIT_KEY in info and info[common.LIMIT_KEY] is None
    if count is not None and ("comments" not in info or complete):
        return common.format_int(count), count
    return None, None


def text_of(node) -> str:
    """Text of a YouTube text object ({'simpleText': ...} or {'runs': [...]})."""
    if not isinstance(node, dict):
        return ""
    if "simpleText" in node:
        return str(node["simpleText"])
    if "content" in node:
        return str(node["content"])
    return "".join(str(run.get("text", "")) for run in node.get("runs") or [])


def embedded_json(webpage: str, name: str) -> dict:
    """A JSON object assigned to a variable in a watch page (e.g. ytInitialData)."""
    match = re.search(rf"""(?:window\s*\[\s*["']{name}["']\s*\]|\b{name})\s*=\s*""", webpage)
    if not match:
        raise ValueError(f"{name} not found")
    data, _ = json.JSONDecoder().raw_decode(webpage, match.end())
    return data


def initial_data_of(webpage: str) -> dict:
    """The ytInitialData object embedded in a watch page."""
    return embedded_json(webpage, "ytInitialData")


def translation_languages(player_response: dict) -> dict[str, str]:
    """{code: name} of the languages YouTube's auto-translate offers."""
    tracklist = (player_response.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {}
    return {lang["languageCode"]: text_of(lang.get("languageName")) or lang["languageCode"]
            for lang in tracklist.get("translationLanguages") or [] if lang.get("languageCode")}


def like_count(player_response: dict) -> int | None:
    """The like count in the player data, for when yt-dlp has none.

    yt-dlp reads the count only from the like button's spoken label ("like
    this video along with 1,234 other people"), which has no number when
    nobody liked the video yet, so it gives None for zero likes. The player
    data's microformat has `likeCount` "0" then; when the author hides the
    count the field is not there (and `allowRatings` is false), so None
    stays and the Likes tile shows "—" as before.
    """
    renderer = (player_response.get("microformat") or {}).get("playerMicroformatRenderer") or {}
    count = renderer.get("likeCount")
    return int(count) if isinstance(count, str) and count.isdecimal() else None


def page_original_language(player_response: dict) -> str | None:
    """The language of the audio track the watch page marks as the original,
    by yt-dlp's rule for its language preference 10 (get_language_code_and_
    preference): "original" in the track's name ("Polish original"; the page
    is asked for in English), the part of its id before the dot ("pl.4"); an
    audio description is not the original. None without such a track."""
    for fmt in (player_response.get("streamingData") or {}).get("adaptiveFormats") or []:
        name = ((fmt.get("audioTrack") or {}).get("displayName") or "").lower()
        if "original" in name and "descriptive" not in name:
            return (fmt["audioTrack"].get("id") or "").split(".")[0] or None
    return None


def default_caption_track(player_response: dict) -> dict | None:
    """Language and kind of the caption track the transcript panel opens with.

    The player lists one audio track per language (auto-dubbed videos have
    many); `defaultAudioTrackIndex` points to the original audio, and its
    `defaultCaptionTrackIndex`, when present, to the caption track YouTube
    picks for it. Without that index, the original audio language is used.
    Returns {language, kind: "asr" | "manual" | None} or None.
    """
    tracklist = (player_response.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {}
    captions = tracklist.get("captionTracks") or []
    audio_tracks = tracklist.get("audioTracks") or []
    if not captions:
        return None
    index = tracklist.get("defaultAudioTrackIndex") or 0
    audio = audio_tracks[index] if 0 <= index < len(audio_tracks) else {}
    caption_index = audio.get("defaultCaptionTrackIndex")
    if isinstance(caption_index, int) and 0 <= caption_index < len(captions):
        track = captions[caption_index]
        if track.get("languageCode"):
            return {"language": track["languageCode"],
                    "kind": "asr" if track.get("kind") == "asr" else "manual"}
    # Original audio language: the audio stream marked "original", else the
    # audio track the player starts with.
    language = (page_original_language(player_response)
                or (audio.get("audioTrackId") or "").split(".")[0])
    if not language:
        indices = audio.get("captionTrackIndices") or [0]
        track = captions[indices[0]] if 0 <= indices[0] < len(captions) else captions[0]
        return {"language": track.get("languageCode"),
                "kind": "asr" if track.get("kind") == "asr" else "manual"}
    return {"language": language, "kind": None}


def read_panels(data: dict) -> list[dict]:
    """Every engagement panel with a timestamp list (macroMarkersListRenderer)."""
    lists = []
    for panel in data.get("engagementPanels") or []:
        renderer = panel.get("engagementPanelSectionListRenderer") or {}
        contents = (((renderer.get("content") or {})
                     .get("macroMarkersListRenderer") or {})
                    .get("contents") or [])
        items = []
        for content in contents:
            # Info rows ("These chapters are auto-generated") are skipped.
            marker = content.get("macroMarkersListItemRenderer")
            if not marker:
                continue
            time_text = text_of(marker.get("timeDescription"))
            start = ((marker.get("onTap") or {}).get("watchEndpoint") or {}).get("startTimeSeconds")
            if start is None:
                start = parse_clock(time_text)
            items.append({"start_time": start, "time_text": time_text,
                          "title": text_of(marker.get("title"))})
        if items:
            header = (renderer.get("header") or {}).get("engagementPanelTitleHeaderRenderer") or {}
            lists.append({"id": renderer.get("panelIdentifier") or "",
                          "title": text_of(header.get("title")),
                          "items": items})
    return lists


def read_player_bar(data: dict) -> list[dict]:
    """Chapters marked on the progress bar: [{key, items}].

    The key says where YouTube took them from (DESCRIPTION_CHAPTERS,
    AUTO_CHAPTERS). Heatmap entries have no chapters and are skipped.
    """
    bar = (((((data.get("playerOverlays") or {})
              .get("playerOverlayRenderer") or {})
             .get("decoratedPlayerBarRenderer") or {})
            .get("decoratedPlayerBarRenderer") or {})
           .get("playerBar") or {})
    entries = []
    for marker in (bar.get("multiMarkersPlayerBarRenderer") or {}).get("markersMap") or []:
        chapters = (marker.get("value") or {}).get("chapters") or []
        entries.append({"key": marker.get("key") or "", "chapters": chapters})
    # Older page layout without a key.
    old = (bar.get("chapteredPlayerBarRenderer") or {}).get("chapters")
    if old:
        entries.append({"key": "", "chapters": old})
    result = []
    for entry in entries:
        items = []
        for chapter in entry["chapters"]:
            renderer = chapter.get("chapterRenderer") or {}
            millis = renderer.get("timeRangeStartMillis")
            if millis is None:
                continue
            start = int(millis) // 1000
            items.append({"start_time": start, "time_text": common.format_duration(start),
                          "title": text_of(renderer.get("title"))})
        if items:
            result.append({"key": entry["key"], "items": items})
    return result


CLOCK_RE = re.compile(r"(?<![\d:])(?:\d{1,2}:)?\d{1,2}:\d{2}(?![\d:])")


def parse_clock(text: str) -> int | None:
    """'1:02:03' -> 3723; None if the text is not a clock time."""
    if not re.fullmatch(r"\d+(?::\d{1,2}){1,2}", text or ""):
        return None
    return sum(int(p) * 60 ** i for i, p in enumerate(reversed(text.split(":"))))


def description_chapter_starts(description: str, duration) -> list[int] | None:
    """Start times of a chapter list in the description, or None if none is valid.

    YouTube's rules: the list starts at 0:00, has at least three timestamps in
    ascending order, and every chapter is at least 10 seconds long. The list
    is the run of consecutive timestamped lines that begins with the first
    0:00 line; it ends at the first line without a timestamp.
    """
    starts = []
    for line in description.splitlines():
        match = CLOCK_RE.search(line)
        if not match:
            if starts:
                break
            continue
        seconds = parse_clock(match.group(0))
        if not starts:
            if seconds == 0:
                starts.append(0)
            continue
        if seconds <= starts[-1]:
            break
        starts.append(seconds)
    if len(starts) < 3:
        return None
    ends = starts[1:] + ([duration] if duration else [])
    if any(end - start < 10 for start, end in zip(starts, ends)):
        return None
    return starts


# Where YouTube says the chapters come from, by progress-bar key and panel id.
BAR_SOURCES = {"DESCRIPTION_CHAPTERS": "description", "AUTO_CHAPTERS": "auto"}
PANEL_SOURCES = {
    "engagement-panel-macro-markers-description-chapters": "description",
    "engagement-panel-macro-markers-auto-chapters": "auto",
}


def decide_chapter_source(claims: list[str], items: list[dict],
                          description: str, duration) -> tuple[str, str | None]:
    """Combine YouTube's own markings with a check of the description.

    Returns (source, problem): source is "description", "auto" or "uncertain";
    problem explains an "uncertain" result.
    """
    unknown = [c for c in claims if c not in ("description", "auto")]
    if unknown:
        return "uncertain", f"unknown chapter type {', '.join(unknown)}"
    if not claims:
        return "uncertain", "YouTube does not say where the chapters come from"
    if len(set(claims)) > 1:
        return "uncertain", "YouTube's own markings disagree: " + ", ".join(claims)
    claim = claims[0]
    listed = description_chapter_starts(description, duration)
    shown = [item["start_time"] for item in items]
    matches = listed is not None and listed == shown
    if claim == "description":
        if matches:
            return "description", None
        return "uncertain", ("YouTube says the chapters come from the description, "
                             "but the description has no matching chapter list")
    if listed is None:
        return "auto", None
    return "uncertain", ("YouTube says the chapters are auto-generated, "
                         "but the description has a valid chapter list")


def parse_marker_lists(data: dict, description: str = "", duration=None) -> list[dict]:
    """Chapters first, then every other timestamp list (e.g. Walkthroughs).

    Each list: {id, title, source, items: [{start_time, time_text, title}]},
    where source is "description", "auto", "uncertain" (chapters) or None.
    """
    panels = read_panels(data)
    bar = read_player_bar(data)
    chapter_panels = [p for p in panels if "chapters" in p["id"]]
    other_panels = [p for p in panels if "chapters" not in p["id"]]

    lists = []
    if bar or chapter_panels:
        # The progress bar defines the chapters; panels give name and origin.
        items = bar[0]["items"] if bar else chapter_panels[0]["items"]
        claims = [BAR_SOURCES.get(b["key"], b["key"] or "(no key)") for b in bar[:1]]
        claims += [PANEL_SOURCES.get(p["id"], p["id"]) for p in chapter_panels]
        source, problem = decide_chapter_source(claims, items, description, duration)
        if problem:
            common.log(f"  Chapter source unclear: {problem}. Shown without a source note.")
        title = next((p["title"] for p in chapter_panels if p["title"]), "") or "Chapters"
        lists.append({"id": "chapters", "title": title, "source": source,
                      "source_problem": problem, "items": items})
    for panel in other_panels:
        lists.append({**panel, "title": panel["title"] or "Timestamps", "source": None})
    return lists


def structured_description_items(data: dict) -> list[dict]:
    """Items of the expanded description panel, in YouTube's display order."""
    for panel in data.get("engagementPanels") or []:
        renderer = panel.get("engagementPanelSectionListRenderer") or {}
        if renderer.get("panelIdentifier") == "engagement-panel-structured-description":
            content = ((renderer.get("content") or {}).get("structuredDescriptionContentRenderer")
                       or {})
            return content.get("items") or []
    return []


def parse_description_extras(data: dict) -> list[dict]:
    """Extra elements YouTube shows below the description text.

    In YouTube's order. Types:
      video_summary   AI-generated video summary: {title, paragraphs}
      people          "People mentioned": {title, subtitle, info, people:
                      [{name, description, image}]}
      playlists       "Explore the podcast" (or course): {title, items:
                      [{title, url, byline, count, image}]}; also from
                      YouTube's newer podcast card ("Podcast", no byline)
    `info` is attributed text: {text, links: [{start, length, url}]}.
    """
    extras = []
    for item in structured_description_items(data):
        if "videoAttributesSectionViewModel" in item:
            people = parse_people_section(item["videoAttributesSectionViewModel"])
            if people:
                extras.append(people)
            continue
        if "videoDescriptionCourseSectionRenderer" in item:
            playlists = parse_playlist_section(item["videoDescriptionCourseSectionRenderer"])
            if playlists:
                extras.append(playlists)
            continue
        podcast = parse_podcast_card(item)
        if podcast:
            extras.append(podcast)
            continue
        metadata = item.get("expandableMetadataRenderer")
        if metadata:
            summary = (metadata.get("expandedContent") or {}).get("videoSummaryContentViewModel")
            if summary:
                paragraphs = [
                    ((p.get("videoSummaryParagraphViewModel") or {}).get("text") or {})
                    .get("content") or ""
                    for p in summary.get("paragraphs") or []
                ]
                paragraphs = [p for p in paragraphs if p.strip()]
                if paragraphs:
                    title = text_of((metadata.get("header") or {}).get("expandedTitle"))
                    extras.append({"type": "video_summary",
                                   "title": title or "AI-generated video summary",
                                   "paragraphs": paragraphs})
    return extras


def best_image_url(sources: list[dict], wanted: int = 240) -> str | None:
    """The smallest image at least `wanted` px wide, else the largest one."""
    sources = [s for s in sources or [] if s.get("url")]
    if not sources:
        return None
    sized = sorted(sources, key=lambda s: s.get("width") or 0)
    return next((s["url"] for s in sized if (s.get("width") or 0) >= wanted), sized[-1]["url"])


def attributed_text(node: dict) -> dict:
    """{text, links} from a YouTube attributed text ({content, commandRuns}).

    Only runs that open a web address become links; runs that trigger
    YouTube's own scripts (e.g. "send feedback") stay plain text.
    """
    links = []
    for run in node.get("commandRuns") or []:
        command = ((run.get("onTap") or {}).get("innertubeCommand") or {})
        url = (command.get("urlEndpoint") or {}).get("url")
        if url and run.get("startIndex") is not None and run.get("length"):
            url = unwrap_redirect(url)   # "/t/terms" and "//x" as full addresses (review B15)
            links.append({"start": run["startIndex"], "length": run["length"], "url": url})
    return {"text": node.get("content") or "", "links": links}


def parse_people_section(section: dict) -> dict | None:
    """The "People mentioned" section (videoAttributesSectionViewModel)."""
    people = []
    for attribute in section.get("videoAttributeViewModels") or []:
        model = attribute.get("videoAttributeViewModel") or {}
        name = model.get("title")
        if isinstance(name, dict):
            name = text_of(name)
        if not name:
            continue
        description = model.get("subtitle")
        if isinstance(description, dict):
            description = text_of(description)
        people.append({"name": name, "description": description or "",
                       "image": best_image_url((model.get("image") or {}).get("sources"))})
    if not people:
        return None
    # The text of the (i) dialog next to the heading.
    dialog = (((((((section.get("headerInfoButton") or {}).get("buttonViewModel") or {})
                  .get("onTap") or {}).get("innertubeCommand") or {})
                .get("showDialogCommand") or {}).get("panelLoadingStrategy") or {})
              .get("inlineContent") or {}).get("dialogViewModel") or {}
    paragraphs = (((dialog.get("content") or {}).get("basicContentViewModel") or {})
                  .get("paragraphs") or [])
    info = attributed_text(paragraphs[0].get("text") or {}) if paragraphs else None
    return {"type": "people", "title": section.get("headerTitle") or "People mentioned",
            "subtitle": section.get("headerSubtitle") or "", "info": info, "people": people}


def parse_playlist_section(section: dict) -> dict | None:
    """The "Explore the podcast" section (videoDescriptionCourseSectionRenderer).

    The large "Podcasts" button below it (topicLink) is left out.
    """
    items = []
    for lockup in section.get("mediaLockups") or []:
        model = lockup.get("structuredDescriptionPlaylistLockupRenderer")
        if not model:
            continue
        browse_id = (((model.get("navigationEndpoint") or {}).get("browseEndpoint") or {})
                     .get("browseId") or "")
        playlist_id = browse_id[2:] if browse_id.startswith("VL") else browse_id
        items.append({
            "title": text_of(model.get("title")),
            "url": f"{common.YOUTUBE}/playlist?list={playlist_id}" if playlist_id else None,
            "byline": text_of(model.get("shortBylineText")),
            "count": text_of(model.get("videoCountShortText")),
            "image": best_image_url((model.get("thumbnail") or {}).get("thumbnails")),
        })
    if not items:
        return None
    return {"type": "playlists",
            "title": text_of(section.get("sectionTitle")) or "Explore the podcast",
            "items": items}


def parse_podcast_card(item: dict) -> dict | None:
    """YouTube's newer form of the podcast section (seen 23.11.2026 on
    Z8lf5oWKfj0, in place of "Explore the podcast"): an itemSectionRenderer
    holding a cardViewModel marked "podcast_hero_card", with the podcast's
    title and episode count as metadata rows, its square cover as the
    background and the playlist as the tap target. As a "playlists" element
    headed "Podcast" (the card's badge; it has no heading) and without a
    byline (it names no author); parts of a row joined with " · ". None for
    anything else."""
    for content in (item.get("itemSectionRenderer") or {}).get("contents") or []:
        card = content.get("cardViewModel") or {}
        if card.get("accessibilityId") != "podcast_hero_card":
            continue
        body = (card.get("bodyContent") or {}).get("heroCardBodyViewModel") or {}
        layout = (body.get("bodyContent") or {}).get("linearLayoutViewModel") or {}
        rows = []   # the podcast's title, then "8 episodes"
        for entry in layout.get("items") or []:
            for row in (entry.get("contentMetadataViewModel") or {}).get("metadataRows") or []:
                rows.append(" · ".join(text_of(part.get("text"))
                                     for part in row.get("metadataParts") or []))
        if not rows or not rows[0]:
            continue
        tap = (((card.get("rendererContext") or {}).get("commandContext") or {})
               .get("onTap") or {}).get("innertubeCommand") or {}
        browse_id = (tap.get("browseEndpoint") or {}).get("browseId") or ""
        playlist_id = browse_id[2:] if browse_id.startswith("VL") else browse_id
        image = (((card.get("background") or {}).get("heroCardBackgroundViewModel") or {})
                 .get("image") or {}).get("sources")
        return {"type": "playlists", "title": "Podcast", "items": [{
            "title": rows[0],
            "url": f"{common.YOUTUBE}/playlist?list={playlist_id}" if playlist_id else None,
            "byline": None, "count": rows[1] if len(rows) > 1 else None,
            "image": best_image_url(image)}]}
    return None


# Info cards: the content is a lockup in the description panel's infocards
# section; the time and the teaser text are in ytInitialData["cards"], in the
# same order. (ytInitialPlayerResponse["cards"] holds only YouTube's own
# "View corrections" teaser, not the author's cards.)
CARD_TYPES = {
    "structuredDescriptionVideoLockupRenderer": "video",
    "structuredDescriptionPlaylistLockupRenderer": "playlist",
    "structuredDescriptionChannelLockupRenderer": "channel",
    "mediaLockupRenderer": "link",
}


def card_cues(data: dict) -> list[dict]:
    """[{start (seconds or None), message}] of the cards, in order."""
    cues = []
    collection = (data.get("cards") or {}).get("cardCollectionRenderer") or {}
    for card in collection.get("cards") or []:
        renderer = card.get("cardRenderer") or {}
        cue = (renderer.get("cueRanges") or [{}])[0]
        try:
            start = int(cue.get("startCardActiveMs")) / 1000
        except (TypeError, ValueError):
            start = None
        teaser = (renderer.get("teaser") or {}).get("simpleCardTeaserRenderer") or {}
        cues.append({"start": start, "message": text_of(teaser.get("message")).strip()})
    return cues


def parse_card(content: dict) -> dict | None:
    """One info card's target from its lockup; None for unknown kinds."""
    kind = next((CARD_TYPES[key] for key in CARD_TYPES if key in content), None)
    if not kind:
        return None
    model = next(content[key] for key in CARD_TYPES if key in content)
    navigation = model.get("navigationEndpoint") or {}
    title = text_of(model.get("title")).strip()
    byline = re.sub(r"^by\s+", "", text_of(model.get("shortBylineText")).strip())
    url, details = None, []
    if kind == "video":
        video_id = (navigation.get("watchEndpoint") or {}).get("videoId")
        url = f"{common.YOUTUBE}/watch?v={video_id}" if video_id else None
        details = [byline, text_of(model.get("lengthText")), text_of(model.get("metadataDetails"))]
    elif kind == "playlist":
        playlist_id = (navigation.get("watchEndpoint") or {}).get("playlistId")
        if not playlist_id:
            browse_id = (navigation.get("browseEndpoint") or {}).get("browseId") or ""
            playlist_id = browse_id[2:] if browse_id.startswith("VL") else browse_id
        url = f"{common.YOUTUBE}/playlist?list={playlist_id}" if playlist_id else None
        count = text_of(model.get("videoCountShortText")).strip()
        details = [byline,
                   f"{count} video{'' if count == '1' else 's'}" if count.isdigit() else count]
    elif kind == "channel":
        url = common.channel_address((navigation.get("browseEndpoint") or {}).get("browseId"))
        details = [text_of(model.get("subscriberCountText"))]
    else:  # link: a YouTube redirect; the target address is not in the data
        target = ((model.get("endpoint") or {}).get("urlEndpoint") or {}).get("url")
        url = unwrap_redirect(target) if target else None
        subtitle = text_of(model.get("subtitle")).strip()
        details = [subtitle if subtitle != title else ""]
    image = best_image_url(((model.get("thumbnail") or model.get("thumbnailDetails") or {})
                            .get("thumbnails")), wanted=160)
    return {"type": kind, "title": title, "url": url, "image": image,
            "details": [d.strip() for d in details if d and d.strip()]}


# The "Are you sure you want to leave YouTube?" page behind a link card's
# redirect has the target in this button.
LEAVE_BUTTON_RE = re.compile(r'<a\b[^>]*\bid="invalid-token-redirect-goto-site-button"[^>]*>')
HREF_RE = re.compile(r'\bhref="([^"]*)"')


def resolve_card_links(ydl, cards: list[dict]) -> None:
    """Replace the one-time YouTube redirects of link cards with their target
    address and add its domain to the details. One request per link card;
    if it fails, the card keeps the redirect and the video is archived as usual."""
    links = [c for c in cards if c.get("type") == "link"
             and "youtube.com/redirect" in (c.get("url") or "")]
    if links:
        common.log(f"Reading the target{'s' if len(links) > 1 else ''} of "
                   f"{common.plural(len(links), 'info card link')}...")
    for card in links:
        try:
            with ydl.urlopen(card["url"]) as response:
                page = response.read().decode("utf-8", errors="replace")
            button = LEAVE_BUTTON_RE.search(page)
            href = HREF_RE.search(button.group(0)) if button else None
            target = html.unescape(href.group(1)) if href else ""
            if not re.match(r"https?://", target):
                raise ValueError("no target address on the page")
        except Exception as error:
            common.log(f"  Info card link {card.get('title')!r} kept as a YouTube redirect "
                       f"({error}).")
            continue
        card["url"] = target
        domain = urllib.parse.urlsplit(target).netloc.removeprefix("www.")
        if domain:
            card["details"] = [*card.get("details", []), domain]


def parse_cards(data: dict) -> list[dict]:
    """The author's info cards, sorted by time, each with its time and the teaser
    text if it differs from the title (e.g. "Check out Nonstop Eurotrip!").
    Times are used only when there are as many as cards, so a card never
    gets another card's time."""
    contents = []
    for item in structured_description_items(data):
        section = item.get("videoDescriptionInfocardsSectionRenderer")
        if section:
            contents += [(c.get("compactInfocardRenderer") or {}).get("content") or {}
                         for c in section.get("infocards") or []]
    cues = card_cues(data)
    if len(cues) != len(contents):
        cues = [{}] * len(contents)
    cards = []
    for content, cue in zip(contents, cues):
        card = parse_card(content)
        if card:
            message = cue.get("message") or ""
            card["start"] = cue.get("start")
            card["message"] = message if message.casefold() != card["title"].casefold() else ""
            cards.append(card)
    # In the order of the video, like chapters; cards without a time last.
    return sorted(cards, key=lambda c: (c["start"] is None, c["start"] or 0))


def extra_image_urls(info: dict) -> set[str]:
    """Images used by the description extras (people photos, podcast covers)
    and by the info cards."""
    urls = set()
    for extra in info.get(common.EXTRAS_KEY) or []:
        for entry in (extra.get("people") or []) + (extra.get("items") or []):
            if entry.get("image"):
                urls.add(entry["image"])
    for card in info.get(common.CARDS_KEY) or []:
        if card.get("image"):
            urls.add(card["image"])
    return urls


def marker_lists_of(info: dict) -> list[dict]:
    """Timestamp lists to show; falls back to yt-dlp's `chapters`.

    The fallback has no source note: yt-dlp may even return a Walkthroughs
    list as chapters.
    """
    lists = info.get(common.MARKERS_KEY)
    if lists is not None:
        return lists
    chapters = info.get("chapters") or []
    items = [{"start_time": int(c.get("start_time") or 0),
              "time_text": common.format_duration(c.get("start_time") or 0),
              "title": c.get("title") or ""} for c in chapters]
    return ([{"id": "chapters", "title": "Chapters", "source": None, "items": items}]
            if items else [])


def markers_summary(lists: list[dict]) -> str:
    """Timestamp lists by name and count, chapters first: "chapters (12),
    walkthroughs (5)"."""
    def name(m: dict) -> str:
        return ("chapters" if m.get("id") == "chapters"
                else (m.get("title") or "timestamps").lower())
    return ", ".join(f"{name(m)} ({len(m.get('items') or [])})"
                     for m in sorted(lists, key=lambda m: m.get("id") != "chapters"))


def keep_earlier_markers(old: dict, fresh_lists: list | None, previous: list) -> None:
    """--json refresh and --page ovr --json add: timestamp lists the saved data
    hold and YouTube now shows otherwise (or not at all: the chapters of
    vNCutsX1MgQ, 21.11.2026) go into PREVIOUS_KEY with the day, as the title
    and description do; YouTube cannot give them again (the user, 07.12.2026).
    None (the watch page not read now) and empty saved lists keep nothing."""
    lists = old.get(common.MARKERS_KEY)
    if not lists or fresh_lists is None or fresh_lists == lists:
        return
    previous.append({"until": dt.date.today().isoformat(), common.MARKERS_KEY: lists})
    common.log(f"  Note: the timestamps changed on YouTube ({markers_summary(lists)} saved, "
               f"{markers_summary(fresh_lists) or 'none'} now); the earlier ones are kept in the "
               "saved data")


def earlier_markers(info: dict) -> str:
    """The earlier timestamp lists of PREVIOUS_KEY: "chapters (12) until
    07.12.2026"; "" when none."""
    return "; ".join(f"{markers_summary(p[common.MARKERS_KEY]) or 'none'} "
                     f"until {common.format_date(p['until'])}"
                     for p in info.get(common.PREVIOUS_KEY) or [] if common.MARKERS_KEY in p)


# --------------------------------------------------------------------------
# Images
# --------------------------------------------------------------------------

def fetch_image(url: str) -> str | None:
    """Download an image and return it as a data URI, or None on failure."""
    if not url:
        return None
    if url.startswith("//"):   # an address without its scheme (review C2)
        url = "https:" + url
    try:
        request = urllib.request.Request(url, headers={"User-Agent": common.USER_AGENT})
    except ValueError:   # not an address urllib can open: no image, the page goes on
        return None
    for _ in range(common.IMAGE_RETRIES):
        try:
            with urllib.request.urlopen(request, timeout=common.IMAGE_TIMEOUT) as response:
                data = response.read()
                mime = response.headers.get_content_type()
            if not mime.startswith("image/"):
                mime = sniff_image_type(data)
            if not data or not mime:
                return None
            return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
        except Exception:  # network errors, HTTP errors, timeouts
            continue
    return None


def sniff_image_type(data: bytes) -> str | None:
    """Guess an image MIME type from its first bytes."""
    if data.startswith(b"\xff\xd8"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:3] == b"GIF":
        return "image/gif"
    return None


def resize_avatar_url(url: str) -> str:
    """Ask YouTube's image server for a small avatar (=s88-... -> =s80-...)."""
    return re.sub(r"=s\d+(?=-|$)", f"=s{common.AVATAR_SIZE}", url, count=1)


def full_avatar_url(url: str | None) -> str | None:
    """The channel avatar at the size it was uploaded (=s0; the user,
    13.12.2026: 1254×1254 where the channel's page offers 900 at most),
    kept in the page beside the small one and opened in a new tab by a
    click on it; None for an address without a size."""
    if not url or not re.search(r"=s\d+(?=-|$)", url):
        return None
    return re.sub(r"=s\d+(?=-|$)", "=s0", url, count=1)


def channel_avatar_url(info: dict) -> str | None:
    """The channel's avatar: from the watch page, else from a comment of the
    uploader (pages made from older JSON files, or an unreadable watch page)."""
    return info.get(common.CHANNEL_AVATAR_KEY) or next(
        (c.get("author_thumbnail") for c in info.get("comments") or []
         if c.get("author_is_uploader") and c.get("author_thumbnail")), None)


def channel_avatar_urls(info: dict) -> list[str | None]:
    """The avatar of each channel shown under the video: the channels of a
    video made together (COLLABORATORS_KEY), else the one channel."""
    channels = info.get(common.COLLABORATORS_KEY)
    if channels:
        return [channel_avatar_url(info) if i == 0 else c.get("avatar")
                for i, c in enumerate(channels)]
    return [channel_avatar_url(info)]


def comment_avatar_urls(info: dict) -> set[str]:
    """The avatars of the comment authors (the channel's own is apart: it stays
    with --page avatars:no). The same set is downloaded and counted in "About this copy"."""
    return {c.get("author_thumbnail") for c in info.get("comments") or []} - {None, ""}


def avatar_urls(info: dict, comments: bool = True) -> set[str]:
    """The avatars to download: the channel's, and the comment authors' unless
    left out (--page avatars:no)."""
    urls = comment_avatar_urls(info) if comments else set()
    return {url for url in urls | set(channel_avatar_urls(info)) if url}


def fetch_thumbnail(info: dict) -> str | None:
    """Embed the best available thumbnail, falling back to smaller ones."""
    candidates = [info.get("thumbnail")]
    thumbs = sorted(
        info.get("thumbnails") or [],
        key=lambda t: (t.get("preference") or 0, t.get("width") or 0),
        reverse=True,
    )
    candidates += [t.get("url") for t in thumbs]
    seen = set()
    for url in candidates:
        if url and url not in seen:
            seen.add(url)
            data_uri = fetch_image(url)
            if data_uri:
                return data_uri
    return None


def image_key(url: str) -> str:
    """The key of an image in the page (the first 12 hex digits of the
    SHA-256 of its address): the page made again takes the image with the
    same address from it (images_of_page())."""
    return hashlib.sha256(common.utf8(url)).hexdigest()[:12]


def on_youtube(url: str) -> bool:
    """Whether an image comes from YouTube's own image servers (i.ytimg.com,
    yt3.ggpht.com, …googleusercontent.com): taken from the old page first;
    others are asked for first (the user, 25.11.2026)."""
    host = urllib.parse.urlsplit(url).hostname or ""
    return host.endswith((".ytimg.com", ".ggpht.com", ".googleusercontent.com"))


def cover_url(info: dict) -> str:
    """YouTube's small ready-made cover (mqdefault, 320×180), for the index."""
    return f"https://i.ytimg.com/vi/{info.get('id')}/mqdefault.jpg"


def counted(n: int, what: str) -> str:
    """'1 avatar', '2 avatars', '2 images (people, podcast, cards)': the
    words before a bracket take the plural (the user, 14.12.2026)."""
    words, bracket, rest = what.partition(" (")
    return common.plural(n, words) + bracket + rest


def fetch_images(urls: set, what: str, resize=None, kept: dict | None = None,
                 reuse: bool = True) -> dict[str, str]:
    """The images at `urls`: {original url: data URI}; `what` names one
    ("avatar"), counted() in the console.

    `kept` holds those of the existing page ({image_key(): data URI},
    images_of_page()): with `reuse` an image of YouTube's servers (on_youtube())
    is taken from it without a request; the others are downloaded in parallel,
    and one that cannot be is taken from it too. `resize` may turn a URL into
    one for a smaller image (avatars). Images neither downloaded nor kept are
    left out; the page shows a placeholder.
    """
    kept = kept or {}
    urls = sorted(u for u in urls if u)
    images = {u: kept[image_key(u)] for u in urls
              if reuse and on_youtube(u) and image_key(u) in kept}
    wanted = [u for u in urls if u not in images]
    if images:
        common.log(f"{counted(len(images), what)} from the existing page.")
    if not wanted:
        return images
    common.log(f"Downloading {counted(len(wanted), what)}...")
    with ThreadPoolExecutor(max_workers=common.IMAGE_WORKERS) as pool:
        results = pool.map(lambda u: fetch_image(resize(u) if resize else u), wanted)
        got = {u: d for u, d in zip(wanted, results) if d}
    spare = {u: kept[image_key(u)] for u in wanted if u not in got and image_key(u) in kept}
    images.update(got)
    images.update(spare)
    if spare:
        common.log(f"  {len(spare)} could not be downloaded; kept from the existing page.")
    if len(got) + len(spare) < len(wanted):
        common.log(f"  {len(wanted) - len(got) - len(spare)} could not be downloaded "
                   "(placeholders used).")
    return images
