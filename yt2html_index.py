"""The index of a list file (--index FILE, --index-only FILE).

A list file is plain UTF-8 text, close to Markdown: videos (address, id or
a page name with "[VIDEO_ID]"), playlists, video files of the user's own,
an optional title ("# Title"), chapters ("##" to "####"), notes ("> text"),
a title of the user's own for the next video or playlist ("= Title"),
comments ("// text") and settings ("!numbers: no", "!thumbnails: no",
"!layout: compact", "!banner: Banner.jpg"). The
whole file is checked before anything is downloaded; a line that is not
understood stops the run with its number.

The index is always built from what lies in the output folder: pages
(found by "[VIDEO_ID].html", read only up to their <title>: the yt2html:...
metadata), video files (found by "[VIDEO_ID]" and a video extension) and
the user's own files, so --index, --index-only and --json use give the
same index for the same folder. Only the videos of a playlist come from
YouTube, read each time; the index keeps them (a JSON data block, not
shown) for when YouTube cannot be reached.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import html
import json
import random
import re
import struct
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

import yt_dlp

import yt2html as core


# --------------------------------------------------------------------------
# The list file
# --------------------------------------------------------------------------

# Settings ("!key: value", at the top of the file, several on a line as the
# "=" details: a value ends at the next "!"): the allowed values, the first
# one the default. The index's theme comes only from !theme (the pages'
# from --page theme:).
SETTINGS = {"numbers": ("yes", "no"), "thumbnails": ("yes", "no"),
            "layout": ("plain", "compact", "cards"), "dates": ("yes", "no"),
            "theme": ("auto", "light", "dark"), "order": ("list", "oldest", "newest")}
# Settings whose value is the user's own, kept as written: !banner, an image
# file in the output folder shown above the title (the user, 13.12.2026)
FREE_SETTINGS = ("banner",)
LEVELS = 3   # chapters: "##" (1) to "####" (3)
# Details of one video or file, on "=" lines above it: "!key: value", several
# on a line (a value ends at the next "!" or at the end of the line). A "="
# line starting with one of these keys holds details; any other is the title.
DETAILS = ("date", "lang")
DETAILS_LINE = re.compile(r"!\s*(?:" + "|".join(DETAILS) + r")\s*:", re.I)
DATE_FORMS = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})|(\d{1,2})\.(\d{4})|(\d{4})", re.A)
LANGUAGE_CODE = core.LANGUAGE_CODE   # one pattern for the program
HEADING = re.compile(r"(#+)(?:\s+(.*))?")
YOUTUBE_HOSTS = core.YOUTUBE_HOSTS


class ListFileError(ValueError):
    """A list file that cannot be used; the message names the line."""


@dataclass
class Item:
    """A line with a video ("video": a YouTube video id), a playlist
    ("playlist": its id) or a file of the user's own ("file": its name)."""
    kind: str
    ref: str
    line: int
    text: str                      # the line as written
    title: str | None = None       # from a "=" line above it
    notes: list[str] = field(default_factory=list)   # notes under a video or file
    date: str | None = None        # from "= !date:", as shown (DD.MM.YYYY, MM.YYYY, YYYY)
    lang: str | None = None        # from "= !lang:", lower case
    subtitle: str | None = None    # from a second "=" line (a video or a file), as written


@dataclass
class Chapter:
    level: int                     # 1 to 3
    text: str                      # may be empty
    line: int
    children: list = field(default_factory=list)


@dataclass
class ListFile:
    path: Path
    title: str                     # "" without "#" or with an empty "#"
    settings: dict[str, str]       # every key of SETTINGS, with the default if not given
    children: list                 # Item, Chapter and str (a note: one paragraph)
    banner: tuple[str, int] | None = None   # (!banner's file name, its line)

    def items(self, children: list | None = None):
        """Every Item, in the order of the file."""
        for child in self.children if children is None else children:
            if isinstance(child, Item):
                yield child
            elif isinstance(child, Chapter):
                yield from self.items(child.children)


def link_line(text: str) -> tuple[str, str] | None:
    """What a line with a link refers to: ("video", id), ("playlist", id),
    ("file", name), or None. Raises ValueError for an address that is no
    video or playlist. The order: an address; a playlist id; a name with
    "[VIDEO_ID]" (a page, a video file); a video id; a file name with a
    video extension and no folder."""
    # an address copied without "https://" has a "/" after the host
    # ("YouTube.Rewind.2018.mp4" is a file name: review C3)
    text = core.with_scheme(text)          # copied from the address bar without it
    if "://" in text:
        video_id = core.video_id_from_url(text)
        if video_id:
            return "video", video_id
        playlist_id = core.playlist_id_from_url(text)
        if playlist_id:
            return "playlist", playlist_id
        if core.is_channel_url(text):
            raise ValueError(f"a channel address ({text}); a list takes videos and playlists")
        raise ValueError(f"not the address of a YouTube video or playlist: {text}")
    playlist_id = core.playlist_id_from_url(text)       # a bare id: no address is left
    if playlist_id:
        return "playlist", playlist_id
    video_id = core.id_in_name(text, playlists=False)
    if video_id:
        return "video", video_id
    if core.VIDEO_ID.fullmatch(text):
        return "video", text
    if ("/" not in text and "\\" not in text
            and Path(text).suffix.lower().lstrip(".") in core.VIDEO_EXTENSIONS):
        return "file", text
    return None


def settle_own_files(listing: "ListFile", folder: Path) -> None:
    """A line with a video ending whose "[…]" of eleven characters only
    looks like a video id ("Tatry [1080p_60fps].mp4"; review B11): a file of
    the user's own when it lies in the folder and the folder has neither a
    page nor saved data with that id (the user, 07.12.2026). Nothing is
    asked of YouTube. A video file of yt2html whose page and data are gone
    is one's own file then too; its id or address makes the page again."""
    for item in listing.items():
        if (item.kind == "video"
                and Path(item.text).suffix.lower().lstrip(".") in core.VIDEO_EXTENSIONS
                and "/" not in item.text and "\\" not in item.text
                and (folder / item.text).is_file()
                and not core.files_with_id(folder, item.ref, (".html", ".info.json"))):
            item.kind, item.ref = "file", item.text


def forced_date(value: str, today: dt.date | None = None) -> str:
    """The date of a "= !date:" line as the row shows it: DD.MM.YYYY,
    DD.MM.YY, MM.YYYY or YYYY, leading zeros optional, from 1900 to this
    year; a two-digit year is the latest such year up to this one (in 2026:
    26 is 2026, 27 is 1927). Raises ValueError."""
    this_year = (today or dt.date.today()).year
    problem = f"not a date (DD.MM.YYYY, DD.MM.YY, MM.YYYY or YYYY, from 1900 to {this_year})"
    found = DATE_FORMS.fullmatch(value)
    if not found:
        raise ValueError(problem)
    day, month, year, alone_month, month_year, year_alone = found.groups()
    if year_alone:
        year, shown = int(year_alone), year_alone
    elif month_year:
        year, month = int(month_year), int(alone_month)
        shown = f"{month:02}.{year}"
    else:
        year = int(year)
        if len(found.group(3)) == 2:
            year = this_year - (this_year - year) % 100
        try:
            dt.date(year, int(month), int(day))
        except ValueError:
            raise ValueError(problem) from None
        shown = f"{int(day):02}.{int(month):02}.{year}"
    if not 1900 <= year <= this_year or (month_year and not 1 <= month <= 12):
        raise ValueError(problem)
    return shown


def forced_language(value: str) -> str:
    """The language code of a "= !lang:" line, lower case as the rows show
    languages (pl, en-us, zh-hans, es-419). Raises ValueError."""
    if not LANGUAGE_CODE.fullmatch(value):
        raise ValueError("not a language code (e.g. pl, en-US)")
    return value.lower()


DETAIL_CHECKS = {"date": forced_date, "lang": forced_language}


def read_list_file(name: str) -> ListFile:
    """Read and check a list file. Raises ListFileError, naming the line."""
    path = Path(name)
    if path.suffix.lower() in (".html", ".htm"):
        raise ListFileError(f"{name} is a page; give the list file the index is made from "
                            f"(e.g. {path.stem}.txt)")
    try:
        data = path.read_bytes()
    except OSError as error:
        raise ListFileError(f"cannot read list file '{name}': "
                            f"{error.strerror or error}") from None
    # UTF-16 (PowerShell 5's > and Out-File, Notepad's "UTF-16 LE") is named,
    # not read (the user, 28.12.2026): by its byte order mark, or without one
    # by zero bytes, which UTF-8 text never has
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise ListFileError(f"list file '{name}' is UTF-16 text; save it as UTF-8")
    if b"\x00" in data:
        raise ListFileError(f"list file '{name}' looks like UTF-16 text without a byte "
                            f"order mark; save it as UTF-8")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ListFileError(f"list file '{name}' is not UTF-8 text") from None

    def fail(number: int, message: str):
        raise ListFileError(f"{name}, line {number}: {message}")

    title = None                   # (text, line) of the "#" line
    settings = {key: values[0] for key, values in SETTINGS.items()}
    banner = None                  # (file name, line) of !banner
    given: set[str] = set()        # the settings written in the file
    root = Chapter(0, "", 0)
    open_chapters = [root]
    header = True                  # before the first chapter, video or playlist
    pending = None                 # the "=" lines above the next element: first line, title,
                                   # subtitle, details
    owner = None                   # the video or file the next notes belong to
    # lines end only at line breaks: splitlines() also splits at U+2028 and
    # others, which an editor does not show, so the line numbers went wrong
    # (review D8)
    for number, raw in enumerate(text.replace("\r\n", "\n").replace("\r", "\n")
                                 .split("\n"), 1):
        # odd whitespace in his own text (the user's choice 20.12.2026): U+200B
        # goes, U+2028 and U+2029 end a note's paragraph (below), elsewhere they
        # are a space; U+00A0 stays (Polish typography)
        raw = raw.replace("\u200b", "")
        if not raw.lstrip().startswith(">"):
            raw = re.sub(r"\s*[\u2028\u2029]\s*", " ", raw)
        line = raw.strip()
        found = None
        if line and not line.startswith(("//", "!", "#", ">", "=")):
            try:
                found = link_line(line)
            except ValueError as error:
                fail(number, str(error))
            if not found:
                fail(number, f"not a video, playlist or video file: {line} "
                             "(comments start with //)")
        if pending and not found and not line.startswith("="):
            fail(pending["line"], "a '=' line must stand directly above a video, playlist or file")
        if not line or line.startswith("//"):
            continue
        if line.startswith("!"):                  # "!key: value", any case and spacing
            if not header:
                fail(number, f"{line}: settings go at the top of the file, before the "
                             "first chapter, video or playlist")
            for part in line.split("!")[1:]:       # several on a line, as "=" details
                setting = "!" + part.strip()
                key, _, value = part.partition(":")
                key, value = key.strip().lower(), value.strip()
                if key not in SETTINGS and key not in FREE_SETTINGS:
                    fail(number, f"unknown setting: {setting} (known: "
                                 + ", ".join(f"!{k}" for k in (*SETTINGS, *FREE_SETTINGS)) + ")")
                if key in given:
                    fail(number, f"!{key} is given twice")
                if key == "banner":   # a file name as written: spaces, any case; quotes around it go
                    if len(value) >= 2 and value[0] == value[-1] == '"':
                        value = value[1:-1].strip()
                    if not value:
                        fail(number, "!banner names an image file in the output folder, "
                                     "e.g. !banner: Banner.jpg")
                    given.add(key)
                    banner = (value, number)
                    continue
                value = value.lower()
                if value not in SETTINGS[key]:
                    fail(number, f"{setting}: !{key} is one of: " + ", ".join(SETTINGS[key])
                                 + f" (e.g. !{key}: {SETTINGS[key][-1]})")
                if key in given:
                    fail(number, f"!{key} is given twice")
                given.add(key)
                settings[key] = value
            continue
        if line.startswith("#"):
            heading = HEADING.fullmatch(line)
            if not heading:
                fail(number, f"not a title or chapter: {line} (a space goes after the #; "
                             "comments start with //)")
            level = len(heading.group(1)) - 1
            words = (heading.group(2) or "").strip()
            if level == 0:
                if title:
                    fail(number, f"a second title (the first is on line {title[1]}); "
                                 "chapters are ## to ####, comments start with //")
                title = (words, number)
                continue
            if level > LEVELS:
                fail(number, "too deep: chapters go from ## to #### (three levels)")
            while open_chapters[-1].level >= level:
                open_chapters.pop()
            chapter = Chapter(level, words, number)
            open_chapters[-1].children.append(chapter)
            open_chapters.append(chapter)
            header, owner = False, None
            continue
        if line.startswith(">"):
            for note in core.LINE_SEPARATORS.split(line[1:]):   # like more ">" lines
                if note.strip():
                    (owner.notes if owner else open_chapters[-1].children).append(note.strip())
            continue
        if line.startswith("="):
            words = line[1:].strip()
            if not words:
                fail(number, "an empty '=' line")
            pending = pending or {"line": number, "title": None, "subtitle": None, "details": {}}
            if DETAILS_LINE.match(words):
                for part in words.split("!")[1:]:
                    key, colon, value = part.partition(":")
                    key = key.strip().lower()
                    if not colon or key not in DETAILS:
                        fail(number, f"not a detail: !{part.strip()} (details: "
                                     + ", ".join(f"!{k}: …" for k in DETAILS)
                                     + "; a value ends at the next !)")
                    if key in pending["details"]:
                        fail(number, f"!{key} is given twice for one element")
                    try:
                        pending["details"][key] = DETAIL_CHECKS[key](value.strip())
                    except ValueError as problem:
                        fail(number, f"!{key}: {value.strip()}: {problem}")
            elif pending["subtitle"]:
                # the first "=" text is the title, the second the subtitle (the user, 05.12.2026)
                fail(number, f"a third '=' line (the title is on line {pending['title'][1]}, "
                             f"the subtitle on line {pending['subtitle'][1]}); details start "
                             "with " + " or ".join(f"!{k}:" for k in DETAILS))
            elif pending["title"]:
                pending["subtitle"] = (words, number)
            else:
                pending["title"] = (words, number)
            continue
        kind, ref = found
        details = pending["details"] if pending else {}
        if details and kind == "playlist":
            fail(pending["line"], ", ".join(f"!{k}" for k in details) + ": only for a video "
                                  "or a file, not a playlist (its dates come from its videos)")
        if pending and pending["subtitle"] and kind == "playlist":
            fail(pending["subtitle"][1], "a subtitle (the second '=' line): only for a video "
                                         "or a file, not a playlist (it becomes a chapter)")
        named = pending["title"][0] if pending and pending["title"] else None
        item = Item(kind, ref, number, line, named,
                    date=details.get("date"), lang=details.get("lang"),
                    subtitle=pending["subtitle"][0] if pending and pending["subtitle"] else None)
        open_chapters[-1].children.append(item)
        pending, header = None, False
        owner = item if kind != "playlist" else None   # notes after a playlist follow it
    if pending:
        fail(pending["line"], "a '=' line must stand directly above a video, playlist or file")
    return ListFile(path, title[0] if title else "", settings, root.children, banner)


def index_path(list_file: str, output_dir: Path) -> Path:
    """seria.txt -> OUTPUT/seria.html (the last extension, if any, dropped)."""
    return output_dir / (Path(list_file).stem + ".html")


def check_index_target(list_file: str, output_dir: Path) -> None:
    """Before any request: the index replaces only an index. A page there with
    the index's name that yt2html did not make as an index (one's own
    index.html, a video's page for "Lecture 1 [ID].txt") is a ListFileError:
    replaced, it would be lost, and a video page would then be the index."""
    path = index_path(list_file, output_dir)
    if path.is_file() and core.INDEX_TAG not in core.read_page_metadata(path):
        raise ListFileError(f"{path} is not an index made by yt2html, and the index of "
                            f"{Path(list_file).name} would replace it; rename the list file "
                            f"or move that page")


# --------------------------------------------------------------------------
# Playlists: read from YouTube, else the list kept in the earlier index
# --------------------------------------------------------------------------

DATA_ID = "yt2html-playlists"
DATA_RE = re.compile(rf'<script type="application/json" id="{DATA_ID}">(.*?)</script>', re.S)


def kept_playlists(path: Path) -> dict[str, dict]:
    """The playlists an earlier index keeps ({} if there is none)."""
    try:
        found = DATA_RE.search(path.read_text(encoding="utf-8"))
        data = json.loads(found.group(1)) if found else {}
    except (OSError, UnicodeDecodeError, ValueError):
        return {}
    return data


def playlist_data(section: dict) -> dict:
    """What the index needs of a playlist read in this run (and keeps)."""
    return {key: section.get(key) for key in
            ("title", "channel", "channel_url", "count", "description")} | {
        "entries": [entry["id"] for entry in section["entries"]],
        "read": dt.datetime.now().strftime("%Y-%m-%dT%H:%M")}


def read_playlists(listing: ListFile, args: argparse.Namespace, run: core.Run,
                   kept: dict[str, dict]) -> tuple[dict[str, dict | None], int]:
    """Each playlist of the list: read from YouTube (only the list of its
    videos; kept in `run` for the download), else as the earlier index kept
    it, else None. Also the number of playlists that could not be read at
    all."""
    found, failed = {}, 0
    for item in listing.items():
        if item.kind != "playlist" or item.ref in found:
            continue
        url = f"{core.YOUTUBE}/playlist?list={item.ref}"
        try:
            found[item.ref] = playlist_data(core.read_playlist(url, args, run))
            continue
        except Exception as error:
            reason = core.failure_reason(error)
        if item.ref in kept:
            found[item.ref] = kept[item.ref]
            when = kept[item.ref].get("read") or ""
            core.log(f"Playlist {item.ref} could not be read ({reason}); using the list kept "
                     f"in the index" + (f" (read {when_text(when)})" if when else "") + ".")
        else:
            found[item.ref] = None
            failed += 1
            core.log(f"FAILED: playlist {url}: {reason}")
    return found, failed


def when_text(moment: str) -> str:
    """2026-11-18T14:05 -> 18.11.2026 14:05."""
    try:
        return dt.datetime.fromisoformat(moment).strftime(f"{core.DATE_FORMAT} %H:%M")
    except ValueError:
        return moment


def videos_to_download(listing: ListFile, run: core.Run) -> list[tuple[str, str | None]]:
    """(watch URL, playlist id or None) of each YouTube video of the list, in
    its order, each once: the video lines and the videos of the playlists
    read in this run."""
    seen, found = set(), []
    for item in listing.items():
        if item.kind == "video":
            ids = [(item.ref, None)]
        elif item.kind == "playlist" and item.ref in run.playlists:
            ids = [(entry["id"], item.ref) for entry in run.playlists[item.ref]["entries"]]
        else:
            continue
        for video_id, playlist_id in ids:
            if video_id not in seen:
                seen.add(video_id)
                found.append((f"{core.YOUTUBE}/watch?v={video_id}", playlist_id))
    return found


def saved_list_videos(args: argparse.Namespace) -> tuple[list[str], list[str]]:
    """--json show --index FILE: the ids of the list's YouTube videos, in its
    order, each once: its video lines and the videos of its playlists as the
    index page keeps them (nothing is read from YouTube); and notes for the
    playlists it does not keep."""
    kept = kept_playlists(index_path(args.index, Path(args.output_dir)))
    seen, found, notes, playlists = set(), [], [], set()
    for item in args.list.items():
        if item.kind == "playlist":   # each once, as the videos (review D9)
            if item.ref in playlists:
                continue
            playlists.add(item.ref)
        if item.kind == "video":
            ids = [item.ref]
        elif item.kind == "playlist" and (kept.get(item.ref) or {}).get("entries") is not None:
            ids = kept[item.ref]["entries"]
            when = kept[item.ref].get("read")
            notes.append(f"Playlist {item.ref}: the videos as the index keeps them"
                         + (f" (read {when_text(when)})" if when else "") + ".")
        elif item.kind == "playlist":
            notes.append(f"Playlist {item.ref}: not in the index page, and --json show reads "
                         f"nothing from YouTube; its videos are left out (make the index first: "
                         f"yt2html --index {args.index}).")
            continue
        else:
            continue
        for video_id in ids:
            if video_id not in seen:
                seen.add(video_id)
                found.append(video_id)
    return found, notes


# --------------------------------------------------------------------------
# The structure of the index: chapters, rows, notes
# --------------------------------------------------------------------------

ID_IN_NAME = re.compile(r"\[([A-Za-z0-9_-]{11})\]")


@dataclass
class Row:
    kind: str                      # "video", "file" or "playlist" (could not be read)
    ref: str
    line: int
    title: str | None = None       # from "="
    name: str | None = None        # the line, when it is a page or file name
    notes: list[str] = field(default_factory=list)
    date: str | None = None        # from "= !date:"
    lang: str | None = None        # from "= !lang:"
    removed: bool = False          # a video its playlist no longer has, kept in the folder
    subtitle: str | None = None    # from the second "=" line, as written
    playlist: bool = False         # one of a playlist's videos (kept in its order by !order)


@dataclass
class Heading:
    level: int
    text: str
    children: list                 # Heading, Row, Notes, PlaylistNotes


@dataclass
class Notes:
    paragraphs: list[str]


@dataclass
class PlaylistNotes:
    playlist_id: str
    data: dict
    removed: int = 0               # videos the playlist no longer has, kept at its end


def item_row(item: Item) -> Row:
    named = item.kind == "file" or ("[" in item.text and "://" not in item.text)
    return Row(item.kind, item.ref, item.line, item.title, item.text if named else None,
               item.notes, item.date, item.lang, subtitle=item.subtitle)


def lone_playlist(children: list) -> Item | None:
    """The playlist that is the only element (not counting notes) here."""
    elements = [c for c in children if not isinstance(c, str)]
    if len(elements) == 1 and isinstance(elements[0], Item) and elements[0].kind == "playlist":
        return elements[0]
    return None


def structure(children: list, level: int, playlists: dict[str, dict | None],
              removed=lambda playlist_id: []) -> list:
    """The index's blocks for one level: a playlist that is the only element
    of its level puts its videos in its place; next to other elements it
    becomes a chapter one level lower, at the lowest level its videos stand
    next to the other elements. Notes in a row are one block. `removed`
    gives the videos a playlist no longer has and the folder keeps: they
    stand at its end (Builder.removed_from())."""
    lone = lone_playlist(children)
    blocks: list = []
    for child in children:
        if isinstance(child, str):
            if blocks and isinstance(blocks[-1], Notes):
                blocks[-1].paragraphs.append(child)
            else:
                blocks.append(Notes([child]))
        elif isinstance(child, Chapter):
            inner = lone_playlist(child.children)
            text = child.text
            if not text and inner:
                data = playlists.get(inner.ref)
                text = inner.title or (data or {}).get("title") or ""
            blocks.append(Heading(child.level, text,
                                  structure(child.children, child.level, playlists, removed)))
        elif child.kind != "playlist":
            blocks.append(item_row(child))
        elif playlists.get(child.ref) is None:
            blocks.append(Row("playlist", child.ref, child.line, child.title))
        else:
            data = playlists[child.ref]
            gone = removed(child.ref)
            videos = ([PlaylistNotes(child.ref, data, len(gone))]
                      + [Row("video", video_id, child.line, playlist=True)
                         for video_id in data["entries"]]
                      + [Row("video", video_id, child.line, removed=True, playlist=True)
                         for video_id in gone])
            if child is lone or level >= LEVELS:
                blocks.extend(videos)
            else:
                blocks.append(Heading(level + 1, child.title or data.get("title") or "", videos))
    return blocks


def shown_videos(children: list, playlists: dict[str, dict | None]) -> set[str]:
    """Every video the index shows: its own rows and the playlists' videos."""
    shown: set[str] = set()
    for child in children:
        if isinstance(child, Chapter):
            shown |= shown_videos(child.children, playlists)
        elif isinstance(child, Item) and child.kind == "video":
            shown.add(child.ref)
        elif isinstance(child, Item) and child.kind == "playlist" and playlists.get(child.ref):
            shown.update(playlists[child.ref]["entries"])
    return shown


def list_title(listing: ListFile, playlists: dict[str, dict | None]) -> str:
    """The title of the index: the "#" line; else, for the only playlist of
    the file, its "=" title or its title on YouTube; else the file's name
    without its extension."""
    if listing.title:
        return listing.title
    found = [item for item in listing.items() if item.kind == "playlist"]
    if len(found) == 1:
        data = playlists.get(found[0].ref) or {}
        title = found[0].title or data.get("title")
        if title:
            return title
    return listing.path.stem


# --------------------------------------------------------------------------
# Durations of the user's own files, from their headers (no ffmpeg)
# --------------------------------------------------------------------------

def mp4_duration(file) -> float | None:
    """Seconds from the "mvhd" box of an MP4/M4V file (inside "moov", which
    may stand before or after the media data)."""
    def boxes(end: int | None):
        while end is None or file.tell() < end:
            start = file.tell()
            head = file.read(8)
            if len(head) < 8:
                return
            size, kind = struct.unpack(">I4s", head)
            if size == 1:
                size = struct.unpack(">Q", file.read(8))[0]
            elif size == 0:
                size = None        # to the end of the file
            yield kind, start, size
            if size is None or size < 8:
                return
            file.seek(start + size)

    for kind, start, size in boxes(None):
        if kind != b"moov":
            continue
        scale = length = None
        for inner, inner_start, inner_size in boxes(start + size if size else None):
            if inner == b"mvhd":
                version = file.read(4)[0]
                if version == 1:
                    file.read(16)
                    scale, length = struct.unpack(">IQ", file.read(12))
                else:
                    file.read(8)
                    scale, length = struct.unpack(">II", file.read(8))
                if length:
                    break
            elif inner == b"mvex":   # (after mvhd, as the standard has it)
                # a fragmented MP4 has 0 in mvhd and its length in mvex/mehd (in
                # mvhd's units; review B16), when the file tells it at all
                for part, _, _ in boxes(inner_start + inner_size if inner_size else None):
                    if part == b"mehd":
                        version = file.read(4)[0]
                        length = struct.unpack(">Q" if version == 1 else ">I",
                                               file.read(8 if version == 1 else 4))[0]
                        break
                break
        return length / scale if scale and length else None   # (0: not told, or broken)
    return None


def ebml_number(file, keep_marker: bool) -> int:
    """A variable-length number of EBML: an element id (with its marker
    bit) or a size (without it; an "unknown" size, all ones, stays a huge
    number, which only the Segment may have here, and it is not skipped)."""
    first = file.read(1)
    if not first:
        raise EOFError
    byte = first[0]
    length = next((n for n in range(8) if byte & (0x80 >> n)), None)
    if length is None:
        raise ValueError("not EBML")
    value = byte if keep_marker else byte & (0xFF >> (length + 1))
    for b in file.read(length):
        value = (value << 8) | b
    return value


SEGMENT, INFO, CLUSTER = 0x18538067, 0x1549A966, 0x1F43B675
TIMESTAMP_SCALE, EBML_DURATION = 0x2AD7B1, 0x4489


def ebml_duration(file) -> float | None:
    """Seconds from the Duration in the Info element of a WebM/MKV file
    (near its start, before the first Cluster)."""
    try:
        while True:
            element, size = ebml_number(file, True), ebml_number(file, False)
            if element == SEGMENT:
                break              # look inside
            file.seek(size, 1)
        while True:
            element, size = ebml_number(file, True), ebml_number(file, False)
            if element == CLUSTER:
                return None
            if element != INFO:
                file.seek(size, 1)
                continue
            end, scale, length = file.tell() + size, 1_000_000, None
            while file.tell() < end:
                element, size = ebml_number(file, True), ebml_number(file, False)
                data = file.read(size)
                if element == TIMESTAMP_SCALE:
                    scale = int.from_bytes(data, "big")
                elif element == EBML_DURATION and size in (4, 8):
                    length = struct.unpack(">f" if size == 4 else ">d", data)[0]
            return length * scale / 1e9 if length is not None else None
    except (EOFError, ValueError):
        return None


def file_duration(path: Path) -> float | None:
    """Seconds of a video file, read from its header; None if not found."""
    try:
        with open(path, "rb") as file:
            if path.suffix.lower() in (".webm", ".mkv"):
                return ebml_duration(file)
            return mp4_duration(file)
    except (OSError, struct.error, IndexError):
        return None


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

URL_RE = re.compile(r"\bhttps?://[^\s<>\"]+")
BOLD_RE = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
# ((text)): grey, the colour of what the program adds (the user, 22.11.2026);
# brackets inside only in pairs, so (((dates))) greys "(dates)" with its brackets
ASIDE_RE = re.compile(r"\(\((?=\S)((?:[^()]|\([^()]*\))+?)(?<=\S)\)\)")
ITALIC_RE = re.compile(r"(?<![*\w])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![*\w])"
                       r"|(?<!\w)_(?=\S)(.+?)(?<=\S)_(?!\w)")


# A link in a note of a list file, simplified Markdown (the user, 20.11.2026):
# [text](https://address), an http(s) address up to the first ")"; empty
# brackets show the address; a bare address is text
# a bare address in a note: also right after "_" (emphasis), which \b misses
NOTE_URL_RE = re.compile(r"(?<![^\W_])https?://[^\s<>\"]+")
# the tags emphasis puts in, which another emphasis must not cross
TAGS = (('<span class="aside">', "</span>"), ("<strong>", "</strong>"))
NOTE_LINK_RE = re.compile(r"\[([^\]]*)\]\((https?://[^\s)]+)\)")
# A time in a video's note (the user, 23.12.2026): a link to that moment, as
# on the video's page; a backslash right before it keeps it text, and is left
# out only then (before anything that would not be a link it stays as written)
NOTE_TIME_RE = re.compile(r"(\\?)(" + core.TIME_PATTERN + ")")
# A range of two such times, with a hyphen or the dash and any spaces round
# it (0:00-37:11, 0:00 - 37:11, 0:00 –37:11), is written one way: the dash
# without spaces, 0:00–37:11, as the program writes its own ranges (the user,
# 23.12.2026)
NOTE_RANGE_RE = re.compile(r"(\\?)(" + core.TIME_PATTERN + r") *[-\u2013] *(\\?)("
                           + core.TIME_PATTERN + ")")


@dataclass
class NoteTimes:
    """What the times in the notes of one row link to: the video on YouTube
    (None: not a YouTube video, or no longer there) and the file in the
    folder (its player, or the file itself without JavaScript); `duration`
    in seconds (None: unknown, every time counts)."""
    youtube: str | None
    file: Path | None
    duration: float | None

    def link(self, token: str) -> str | None:
        """The link of a time, or None when it is no time of this video or
        there is nothing to link it to."""
        seconds = core.time_seconds(token, self.duration)
        if seconds is None or not (self.youtube or self.file):
            return None
        href = (f"{self.youtube}&t={seconds}s" if self.youtube
                else f"{urllib.parse.quote(self.file.name)}#t={seconds}")
        # class t: the player plays it, in the colour of the video page's times
        # that play the copy; without a file a plain link, as "YouTube"
        played = f' class="t" data-t="{seconds}"' if self.file else ""
        return (f'<a{played} href="{core.esc(href)}" target="_blank" '
                f'rel="noopener noreferrer">{core.esc(token)}</a>')


def note_html(text: str, times: NoteTimes | None = None) -> str:
    """A paragraph of a note: escaped, [text](https://address) links,
    **bold**, *italic* / _italic_ and ((grey)) (also round a link); with
    `times` (a video's note), its times as links to that moment, \\1:30 as
    text, and a hyphen between two of them the range's dash. Anything else
    stays as written, tags and bare addresses included (no emphasis inside
    an address; no time inside a link or an address)."""
    links = []

    def keep(html: str) -> str:   # a mark the escaping and emphasis leave alone
        links.append(html)
        return f"\0{len(links) - 1}\0"

    def bare(found: re.Match) -> str:
        # a bare address as written, no emphasis inside it (review E4); what
        # ends it as in links_only(), and a closing * or _ of emphasis round it
        url = core.trim_url(found.group(0))[0].rstrip("*_")
        return keep(core.esc(url)) + found.group(0)[len(url):]

    def balanced(make):
        # emphasis that would cross another one's tags stays as written, so
        # no broken HTML (`**a *b** c*`; review E4)
        def sub(found: re.Match) -> str:
            inner = next(group for group in found.groups() if group is not None)
            if all(inner.count(open_) == inner.count(close) for open_, close in TAGS):
                return make(inner)
            return found.group(0)
        return sub

    part = NOTE_LINK_RE.sub(lambda m: keep(core.link(m.group(2), m.group(1) or m.group(2))),
                            text.replace("\0", ""))
    part = NOTE_URL_RE.sub(bare, part)
    if times:
        def dash(found: re.Match) -> str:
            first_mark, first, second_mark, second = found.groups()
            if times.link(first) is None or times.link(second) is None:
                return found.group(0)
            return f"{first_mark}{first}\u2013{second_mark}{second}"
        part = NOTE_RANGE_RE.sub(dash, part)

        def time(found: re.Match) -> str:
            backslash, token = found.groups()
            html = times.link(token)
            if html is None:
                return found.group(0)             # no link: as written, a backslash too
            return token if backslash else keep(html)
        part = NOTE_TIME_RE.sub(time, part)
    part = core.esc(part)
    part = ASIDE_RE.sub(r'<span class="aside">\1</span>', part)
    part = BOLD_RE.sub(balanced(lambda inner: f"<strong>{inner}</strong>"), part)
    part = ITALIC_RE.sub(balanced(lambda inner: f"<em>{inner}</em>"), part)
    return re.sub(r"\0(\d+)\0", lambda m: links[int(m.group(1))], part)


def links_only(text: str) -> str:
    """Escaped text with http(s) addresses as links (punctuation at the end
    stays outside): YouTube's own texts, such as a playlist's description.
    Anything else stays as written, tags included."""
    out, position = [], 0
    for found in URL_RE.finditer(text):
        url, tail = core.trim_url(found.group(0))
        out.append(core.esc(text[position:found.start()]))
        out.append(core.link(url, url))
        position = found.start() + len(url)
    out.append(core.esc(text[position:]))
    return "".join(out)


PLAY_ICON = ('<svg viewBox="0 0 10 12" aria-hidden="true"><path d="M1.6 1v10l8-5z"/></svg>')


class Builder:
    """Renders the blocks; reads the folder once per video."""

    def __init__(self, output_dir: Path, settings: dict[str, str]):
        self.output_dir = output_dir
        self.numbers = settings["numbers"] == "yes"
        self.thumbnails = settings["thumbnails"] == "yes"
        self.layout = settings["layout"]   # plain: the note under the thumbnail; else beside it
        self.dates = settings["dates"] == "yes"   # publication days in rows and playlists
        self.order = settings["order"]
        self.notes: list[tuple[int, str, str]] = []   # (line, note, advice) for the console
        self.old_pages: set[str] = set()
        self.missing: dict[int, list[str]] = {}   # line -> videos not downloaded
        self.pages: dict[str, tuple[Path | None, dict]] = {}   # video id -> (page, metadata)
        self.placed: set[str] = set()   # videos kept at the end of a playlist (removed_from())

    # -- one row ---------------------------------------------------------------

    def row(self, row: Row, depth: int, number: int) -> str:
        if row.kind == "file":
            parts = self.own_file(row)
        elif row.kind == "playlist":
            parts = self.unread_playlist(row)
        else:
            parts = self.video(row)
        thumb, title, line, missing, times = parts
        if row.removed:
            line = [*line, '<span class="removed">removed from the playlist</span>']
        notes = (f'<div class="note">{"".join(f"<p>{note_html(p, times)}</p>" for p in row.notes)}'
                 f'</div>' if row.notes else "")
        if row.subtitle:
            # under the title, in its column (not under the number), formatted as a
            # note; data-text keeps it as written, for --reverse (the user, 05.12.2026)
            title = (f'<div class="head">{title}<div class="sub" '
                     f'data-text="{core.esc(row.subtitle)}">{note_html(row.subtitle)}</div></div>')
        # the number goes before the title, beside it: a long title wraps under its
        # own first letter; the layout is the same without the number
        if self.numbers:
            title = f'<div class="title"><span class="num">{number}</span> {title}</div>'
        info = (f'<div class="info">{title}'
                f'<div class="line">{" · ".join(p for p in line if p)}</div>')
        return (f'<div class="row d{depth}{" missing" if missing else ""}">' + thumb
                + (f'{info}</div>{notes}' if self.layout == "plain" else f'{info}{notes}</div>')
                + '</div>')

    def thumb(self, duration: float | None, cover: str | None = None, label: str = "",
              file: Path | None = None) -> str:
        """The image (or, with !thumbnails: no, the round play button); with
        a video file it plays the file in the player (data-file: its address
        relative to the index)."""
        play = f' data-file="{core.esc(urllib.parse.quote(file.name))}"' if file else ""
        if not self.thumbnails:
            return f'<span class="play{"" if file else " off"}"{play}>{PLAY_ICON}</span>'
        time = (f'<span class="time">{core.format_duration(duration)}</span>'
                if duration is not None else "")
        classes = "thumb" + ("" if file else " off")
        if cover:
            return (f'<span class="{classes}"{play}><img src="{core.esc(cover)}" alt="">{time}'
                    f'</span>')
        if label:
            return f'<span class="{classes} format"{play}>{core.esc(label)}{time}</span>'
        return f'<span class="{classes} empty"></span>'

    def time_in_line(self, duration: float | None) -> str:
        """The duration at the start of the line, when it is not on the image."""
        if self.thumbnails or duration is None:
            return ""
        return core.format_duration(duration)

    def page_of(self, video_id: str) -> tuple[Path | None, dict]:
        """The video's page in the folder and its metadata, read once."""
        if video_id not in self.pages:
            page = core.existing_page(self.output_dir, video_id)
            self.pages[video_id] = (page, core.read_page_metadata(page) if page else {})
        return self.pages[video_id]

    def removed_from(self, shown: set[str]):
        """What structure() asks for each playlist: the videos whose pages in
        the folder name it (yt2html:playlist, as on the day of their download)
        and that the index shows nowhere else (not in this playlist, another
        one or a row of their own), in their old places' order; each once."""
        members: dict[str, list[tuple[int, str]]] = {}
        # (any case, as files_with_id(): "*.html" misses ".HTML" on Linux, review F2)
        pages = (sorted(p for p in self.output_dir.iterdir() if p.name.lower().endswith(".html"))
                 if self.output_dir.is_dir() else [])
        # every "[…]" of eleven characters: a title may hold one too (its page's
        # yt2html:video-id tells which is the video's)
        for video_id in dict.fromkeys(found for path in pages
                                      for found in ID_IN_NAME.findall(path.name)):
            meta = self.page_of(video_id)[1]
            playlist = meta.get("yt2html:playlist")
            if playlist and video_id not in shown and meta.get("yt2html:video-id") == video_id:
                try:
                    position = int(meta.get("yt2html:playlist-position") or 0)
                except ValueError:
                    position = 0
                members.setdefault(playlist, []).append((position, video_id))

        def removed(playlist_id: str) -> list[str]:
            gone = [video_id for _, video_id in sorted(members.get(playlist_id, []))
                    if video_id not in self.placed]
            self.placed.update(gone)
            return gone
        return removed

    def published(self, video_ids: list[str]) -> list[dt.date | None]:
        """The publication day of each video (its page's yt2html:published),
        None for a video without a page or without the tag; with !dates: no,
        no days at all."""
        return [day_of(self.page_of(video_id)[1]) for video_id in video_ids] if self.dates else []

    def day_in_line(self, meta: dict, row: Row | None = None) -> str:
        """The publication day first in a row's line (the user, 21.11.2026):
        the row's "= !date:", else the page's; nothing when neither tells it
        or with !dates: no."""
        if not self.dates:
            return ""
        if row and row.date:
            return row.date
        day = day_of(meta)
        return day.strftime(core.DATE_FORMAT) if day else ""

    def video(self, row: Row) -> tuple[str, str, list[str], bool, NoteTimes]:
        video_id = row.ref
        page, meta = self.page_of(video_id)
        if page and "yt2html:metadata" not in meta:
            self.old_pages.add(page.name)
        file = core.first_of(core.video_files(self.output_dir, video_id), self.output_dir,
                             video_id, "video files")
        original = meta.get("yt2html:title")
        title = (row.title or original or name_without_id(row.name, video_id)
                 or (name_without_id(page.name, video_id) if page else None)
                 or (name_without_id(file.name, video_id) if file else None))
        shown = core.esc(title) if title else f'<span class="id">{core.esc(video_id)}</span>'
        url = f"{core.YOUTUBE}/watch?v={video_id}"
        hint = f' title="{core.esc(original)}"' if original else ""
        youtube = (f'<span class="miss"{hint}>no longer on YouTube</span>'
                   if "yt2html:unavailable" in meta else
                   f'<a href="{core.esc(url)}" target="_blank" rel="noopener noreferrer"{hint}>'
                   f'YouTube</a>')
        if page:
            name = (f'<a class="name" href="{core.esc(urllib.parse.quote(page.name))}" '
                    f'target="_blank" rel="noopener noreferrer">{shown}</a>')
            try:
                duration = float(meta["yt2html:duration"])
            except (KeyError, ValueError):
                duration = None
            language = row.lang or (meta.get("yt2html:language") or "").lower()
            times = NoteTimes(None if "yt2html:unavailable" in meta else url, file, duration)
            if file:
                kind = format_label(file)
                return (self.thumb(duration, meta.get("yt2html:cover"), kind, file),
                        name, [self.day_in_line(meta, row), self.time_in_line(duration), language,
                               f'<span title="{core.esc(file.name)}">{kind}</span>', youtube],
                        False, times)
            return (self.thumb(duration, meta.get("yt2html:cover")), name,
                    [self.day_in_line(meta, row), self.time_in_line(duration), language,
                     '<span class="miss">only the page downloaded</span>', youtube], True, times)
        name = f'<span class="name">{shown}</span>'
        if file:
            duration = file_duration(file)
            kind = format_label(file)
            self.notes.append((row.line, f"line {row.line}: {video_id} has a video file but "
                                         f"no page ({file.name})", " (--index makes it)"))
            return (self.thumb(duration, label=kind, file=file), name,
                    [self.day_in_line(meta, row), self.time_in_line(duration), row.lang,
                     f'<span title="{core.esc(file.name)}">{kind}</span>', youtube], False,
                    NoteTimes(url, file, duration))
        self.missing.setdefault(row.line, []).append(video_id)
        youtube = f'<a href="{core.esc(url)}" target="_blank" rel="noopener noreferrer">YouTube</a>'
        return (self.thumb(None), name,
                [self.day_in_line(meta, row), row.lang,
                 '<span class="miss">not downloaded</span>', youtube], True,
                NoteTimes(url, None, None))

    def own_file(self, row: Row) -> tuple[str, str, list[str], bool, NoteTimes | None]:
        path = self.output_dir / row.ref
        title = row.title or Path(row.ref).stem
        name = f'<span class="name">{core.esc(title)}</span>'
        if not path.is_file():
            self.notes.append((row.line, f"line {row.line}: file not found: {row.ref} (looked "
                                         f"for in {self.output_dir}; check the name)", ""))
            return (self.thumb(None), name,
                    [self.day_in_line({}, row), row.lang,
                     f'<span class="miss" title="{core.esc(row.ref)}">file not found</span>'], True,
                    None)
        duration = file_duration(path)
        kind = format_label(path)
        return (self.thumb(duration, label=kind, file=path), name,
                [self.day_in_line({}, row), self.time_in_line(duration), row.lang,
                 f'<span title="{core.esc(path.name)}">{kind}</span>'], False,
                NoteTimes(None, path, duration))

    def unread_playlist(self, row: Row) -> tuple[str, str, list[str], bool, None]:
        url = f"{core.YOUTUBE}/playlist?list={row.ref}"
        shown = core.esc(row.title) if row.title else f'<span class="id">{core.esc(row.ref)}</span>'
        return (self.thumb(None), f'<span class="name">{shown}</span>',
                ['<span class="miss">playlist could not be read</span>',
                 f'<a href="{core.esc(url)}" target="_blank" rel="noopener noreferrer">YouTube</a>'],
                True, None)

    # -- blocks ----------------------------------------------------------------

    # -- the order ---------------------------------------------------------------

    def row_day(self, row: Row) -> tuple[int, int, int] | None:
        """The day a row shows, for !order, also with !dates: no: its "= !date:"
        (a month or a year alone counts before the days in it), else its
        page's; None without either (not downloaded, one's own file)."""
        if row.date:
            parts = [int(part) for part in reversed(row.date.split("."))]
            return tuple(parts + [0] * (3 - len(parts)))
        day = day_of(self.page_of(row.ref)[1])     # one's own file: no page of its name
        return (day.year, day.month, day.day) if day else None

    def ordered(self, blocks: list) -> list:
        """!order oldest / newest (the user, 26.12.2026): the rows of each
        level (the videos before its first chapter are one) sorted by the day
        they show, in the places rows took; those without a day at the end,
        rows of the same day as in the list. Notes, chapters and playlists
        stay where they are, a playlist's videos in its own order."""
        if self.order == "list":
            return blocks
        places = [i for i, block in enumerate(blocks)
                  if isinstance(block, Row) and block.kind != "playlist" and not block.playlist]
        rows = [blocks[i] for i in places]
        dated = [(day, row) for row in rows if (day := self.row_day(row))]
        dated.sort(key=lambda pair: pair[0], reverse=self.order == "newest")
        undated = [row for row in rows if not self.row_day(row)]
        out = list(blocks)
        for i, row in zip(places, [row for _, row in dated] + undated):
            out[i] = row
        return [Heading(b.level, b.text, self.ordered(b.children)) if isinstance(b, Heading)
                else b for b in out]

    def blocks(self, blocks: list, depth: int) -> list[str]:
        # numbers per level, the chapters among chapters and the videos among
        # videos (the user, 26.12.2026; until 0.16.9 one count of both, so a
        # chapter after three videos was 4)
        out, chapters, videos = [], 0, 0
        # notes standing on their own belong to the chapter: at its indent, not at
        # the indent of its videos and chapters (the list's notes at the title's)
        level = max(depth - 1, 0)
        for block in blocks:
            if isinstance(block, Notes):
                out.append(f'<div class="note d{level}">'
                           + "".join(f"<p>{note_html(p)}</p>" for p in block.paragraphs)
                           + "</div>")
            elif isinstance(block, PlaylistNotes):
                out.append(playlist_notes(block, level,
                                          self.published(block.data.get("entries") or []),
                                          block.removed))
            elif isinstance(block, Heading):
                chapters += 1
                tag = f"h{block.level + 1}"
                out.append(f'<{tag} class="chapter d{block.level - 1}">'
                           + (f'<span class="num">{chapters}</span>' if self.numbers else "")
                           + f'<span class="text">{core.esc(block.text)}</span></{tag}>')
                out.extend(self.blocks(block.children, block.level))
            else:
                videos += 1
                out.append(self.row(block, depth, videos))
        return out

    def console_notes(self, advice: bool) -> list[str]:
        """What the console gets after the index: rows without a page or
        file, pages of older versions."""
        # the advice names --index, so only after --index-only
        lines = [(line, text + (tip if advice else "")) for line, text, tip in self.notes]
        for line, videos in self.missing.items():
            what = videos[0] if len(videos) == 1 else core.plural(len(videos), "video")
            lines.append((line, f"line {line}: {what} not downloaded"
                          + (" (--index downloads it)" if advice and len(videos) == 1 else
                             " (--index downloads them)" if advice else "")))
        lines = [note for _, note in sorted(lines, key=lambda pair: pair[0])]
        lines += [f"Made by an older version, without the data the index needs (make it "
                  f"again): {name}" for name in sorted(self.old_pages)]
        return lines


def day_of(meta: dict) -> dt.date | None:
    """A page's publication day (yt2html:published), None without a readable one."""
    try:
        return dt.date.fromisoformat(meta["yt2html:published"])
    except (KeyError, ValueError):
        return None


def name_without_id(name: str | None, video_id: str) -> str | None:
    """'Title [ID].html' -> 'Title'; None without a name."""
    if not name:
        return None
    return name.split(f"[{video_id}]")[0].strip() or None


def format_label(path: Path) -> str:
    return path.suffix.lstrip(".").upper()


def published_range(days: list[dt.date | None]) -> str:
    """The span of the videos' publication days, oldest to newest (not first to
    last: a playlist need not be in order): "03.05.2024–12.11.2026", one day
    alone; "known range …" / "known …" when some days are not known (videos not
    downloaded, pages without the tag); "" when none is."""
    known = sorted(day for day in days if day)
    if not known:
        return ""
    oldest, newest = (day.strftime(core.DATE_FORMAT) for day in (known[0], known[-1]))
    span = oldest if oldest == newest else f"{oldest}–{newest}"
    if len(known) < len(days):
        return f"known {'range ' if oldest != newest else ''}{span}"
    return span


def playlist_notes(block: PlaylistNotes, depth: int, days: list[dt.date | None],
                   removed: int = 0) -> str:
    """The notes the program adds to a playlist: "Playlist" and its title,
    its count as YouTube gives it with the span of its videos' publication
    days in grey (the program puts it together from the pages in the folder;
    the user, 21.11.2026), "Channel" and its name; then its description, each
    line a paragraph as in the user's notes, trimmed, blank lines left out
    (the user, 22.11.2026: the notes' paragraphs are the spacing). Videos
    the playlist no longer has and the index keeps are counted apart, in
    grey: "(+2 removed from the playlist, kept here)"."""
    data = block.data
    url = f"{core.YOUTUBE}/playlist?list={block.playlist_id}"
    channel = data.get("channel")
    span = published_range(days)
    span = f'<span class="days">({core.esc(span)})</span>' if span else ""
    if removed:
        span = (f'{span} <span class="days">(+{core.format_int(removed)} removed from the '
                f'playlist, kept here)</span>').lstrip()
    count = (core.esc(f'{core.format_int(data["count"])} video{"" if data["count"] == 1 else "s"}')
             if data.get("count") is not None else "")
    first = ["Playlist " + core.link(url, data.get("title") or block.playlist_id)
             + (f" {span}" if span and not count else ""),
             f"{count} {span}".rstrip() if count else "",
             ("Channel " + (core.link(data["channel_url"], channel) if data.get("channel_url")
                            else core.esc(channel))) if channel else ""]
    paragraphs = [line.strip() for line in (data.get("description") or "").splitlines()]
    return (f'<div class="note d{depth} playlist-note"><p>{" · ".join(p for p in first if p)}</p>'
            + "".join(f'<p class="about">{links_only(line)}</p>' for line in paragraphs if line)
            + "</div>")


INDEX_CSS = """
/* Index of a list file: rows with a small thumbnail, chapters indented */
.index{--indent:20px;--thumb-h:72px}
.index .chapter{display:flex;gap:.5em;font-weight:700;margin:20px 0 6px;overflow-wrap:anywhere}
.index h2.chapter{font-size:17px;line-height:24px}
.index h3.chapter{font-size:16px;line-height:22px}
.index h4.chapter{font-size:15px;line-height:21px}
.index .num{color:var(--muted);
  font-variant-numeric:tabular-nums}
.index .d1{margin-left:var(--indent)}
.index .d2{margin-left:calc(2 * var(--indent))}
.index .d3{margin-left:calc(3 * var(--indent))}
.index .row{display:flex;gap:12px;align-items:flex-start;padding:6px 0}
.index .row .title{display:flex;gap:.5em}
.index .row .num{font-weight:600}
.index .thumb{position:relative;display:flex;flex:none;width:128px;height:var(--thumb-h);
  border-radius:8px;overflow:hidden;background:var(--chip);align-items:center;
  justify-content:center;color:var(--muted);font-size:12px;font-weight:600}
.index .thumb img{width:100%;height:100%;object-fit:cover}
.index .thumb.empty,.index .thumb.off,.index .play.off{opacity:.45}
.index .thumb .time{position:absolute;right:4px;bottom:4px;padding:1px 4px;border-radius:4px;
  background:var(--badge-bg);color:var(--badge-fg);font-size:12px;line-height:16px;
  font-weight:600;font-variant-numeric:tabular-nums}
.index .play{display:flex;flex:none;width:28px;height:28px;border-radius:50%;
  background:var(--chip);color:var(--text);align-items:center;justify-content:center}
.index .play svg{width:10px;height:12px;margin-left:.6px;fill:currentColor}
.index .info{min-width:0;flex:1}
.index .name{font-weight:600;overflow-wrap:anywhere}
.index a.name{color:var(--text)}
.index .name .id{font-family:ui-monospace,Consolas,"Cascadia Mono",monospace;font-size:13px}
.index .line{color:var(--muted);font-size:12px;line-height:18px;margin-top:2px}
/* a subtitle: the type of a note; title, subtitle and line close together
   (its -2 px take back the line's 2 px), so a framed row with one line of
   each is as tall as the thumbnail (the user, 05.12.2026) */
.index .sub{font-size:13px;line-height:18px;margin-bottom:-2px;overflow-wrap:anywhere}
.index .line [title]{cursor:help}
.index .miss{font-style:italic}
.index .note{background:var(--panel);border-radius:8px;padding:8px 12px;margin-top:6px;
  margin-bottom:6px;
  font-size:13px;line-height:18px;overflow-wrap:anywhere}
.index .row .note{margin-bottom:0}
/* 12 px under the title and under every chapter, a note or a row next alike
   (a row has 6 px padding of its own); the title's top level with the player's */
.index>h1.title{margin:0 0 6px}
.index>h1.title+.note,.index .chapter+.note{margin-top:12px}
.index .note p{margin:0 0 6px}
.index .note p:last-child{margin-bottom:0}
.index .playlist-note .days{color:var(--muted)}
.index .note .aside{color:var(--muted)}
/* !banner above the title: the cards' corners with cards, square with the others */
.index .banner{display:block;width:100%;height:auto;margin:0 0 16px}
.index.layout-cards .banner{border-radius:8px}
/* The layouts (!layout). plain: the note of a row under its thumbnail (or
   round button), from its left edge to the right; compact: beside it, under
   the title and the line; both without frames, the notes of chapters too.
   cards: every row's title, line and note in one frame, at least as tall as
   the thumbnail (or the button); the notes of chapters framed as well */
.index.layout-plain .row{display:grid;grid-template-columns:auto minmax(0,1fr);row-gap:0}
.index.layout-plain .row>.note{grid-column:1/3}
.index.layout-plain .note,.index.layout-compact .note,.index.layout-cards .row .note{
  background:none;border-radius:0;padding:0}
.index.layout-cards .row .info{min-height:var(--thumb-h);padding:8px 12px;border-radius:8px;
  background:var(--panel)}
.index.layout-cards .row>.play~.info{min-height:28px}
.index.layout-cards .row>.play{margin-top:4px}
@media (max-width:600px){
  .index{--indent:12px;--thumb-h:54px}
  .index .thumb{width:96px}
}
/* The player on the left (the page player's look, shown by the script):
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

SPEEDS = core.PLAYER_SPEEDS


def render_player() -> str:
    """The player panel: hidden without the script (the index then is a plain
    list), always shown with it. Buttons that show symbols have an
    aria-label: the name screen readers and voice control use."""
    speeds = "".join(f'<button type="button" data-speed="{v}" aria-pressed="{str(v == "1").lower()}" '
                     f'aria-label="Speed {v}">{v}×</button>' for v in SPEEDS)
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
                  f'title="{core.esc(title)}" aria-label="{label}">{core.esc(text)}</button>'
                  for do, title, label, text in buttons)
        + '<button type="button" data-do="autoplay" aria-pressed="false" '
        'title="Autoplay: play the next file when this one ends" aria-label="Autoplay">A</button>'
        '</div>'
        f'<div class="buttons speed">{speeds}</div>'
        '<div class="ix-playing"></div>'
        '</aside>')


# The only script of the index: the player. The thumbnails (or round
# buttons) of rows with a video file play it; the panel plays one file at a
# time. Without the script the index is a plain list.
PLAYER_JS = r"""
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


def render_banner(listing: ListFile, builder: "Builder") -> str:
    """!banner: the image above the title, embedded as the covers are (the
    user, 13.12.2026: like a channel's banner); a file not there or no image:
    a note, and the index without it."""
    if not listing.banner:
        return ""
    name, line = listing.banner
    path = builder.output_dir / name
    try:
        data = path.read_bytes() if path.is_file() else None
    except OSError:
        data = None
    kind = core.sniff_image_type(data) if data else None
    if not kind:
        builder.notes.append((line, f"line {line}: !banner: "
                              + (f"not an image: {name}" if data else
                                 f"no such file: {name} (looked for in {builder.output_dir})")
                              + "; the index is made without it", ""))
        return ""
    return f'<img class="banner" src="data:{kind};base64,{base64.b64encode(data).decode()}" alt="">'


def render_index(listing: ListFile, playlists: dict[str, dict | None], output_dir: Path,
                 theme: str = "auto", today: dt.date | None = None) -> tuple[str, Builder]:
    """The index page, and the builder with its notes for the console."""
    today = today or dt.date.today()
    builder = Builder(output_dir, listing.settings)
    removed = builder.removed_from(shown_videos(listing.children, playlists))
    body = builder.blocks(builder.ordered(structure(listing.children, 0, playlists, removed)), 0)
    title = list_title(listing, playlists)
    kept = {pid: data for pid, data in playlists.items() if data}
    # "<" escaped, so the data can never close its <script> element
    data = json.dumps(kept, ensure_ascii=False, indent=1).replace("<", "\\u003c")
    page = "\n".join([
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<meta name="generator" content="yt2html {core.__version__} (yt-video-archiver)">',
        f'<meta name="{core.INDEX_TAG}" content="list">',
        f"<title>{core.esc(title)}</title>",
        f'<meta name="color-scheme" content="{core.COLOR_SCHEMES.get(theme, "dark")}">',
        f"<style>{core.CSS}\n{INDEX_CSS}\n{core.theme_css(theme)}\n</style>",
        "</head>",
        "<body>",
        render_player(),
        f'<main class="page index layout-{builder.layout}">',
        render_banner(listing, builder),
        # data-text: the "#" line as written, only when the title is it (not a
        # playlist's title or the file's name), for --reverse (the user, 26.12.2026)
        (f'<h1 class="title" data-text="{core.esc(listing.title)}">{core.esc(title)}</h1>'
         if listing.title else f'<h1 class="title">{core.esc(title)}</h1>'),
        *body,
        f'<footer class="footer">Index made with yt2html on {today.strftime(core.DATE_FORMAT)}.'
        f'</footer>',
        "</main>",
        f'<script type="application/json" id="{DATA_ID}">{data}</script>',
        f"<script>{PLAYER_JS}</script>",
        "</body>",
        "</html>",
        "",
    ])
    return page, builder


def start(args: argparse.Namespace, run: core.Run) -> tuple[dict[str, dict | None], int]:
    """Before any download: the playlists of the list (see read_playlists())."""
    path = index_path(args.index or args.index_only, Path(args.output_dir))
    return read_playlists(args.list, args, run, kept_playlists(path))


def write_index(args: argparse.Namespace, playlists: dict[str, dict | None]) -> bool:
    """Write the index of the list file from the folder; False if it failed."""
    output_dir = Path(args.output_dir)
    path = index_path(args.index or args.index_only, output_dir)
    try:
        page, builder = render_index(args.list, playlists, output_dir,
                                     args.list.settings["theme"])
        output_dir.mkdir(parents=True, exist_ok=True)
        core.write_atomically(path, page)
    except OSError as error:
        core.log(f"FAILED: index {path}: {error.strerror or error}")
        return False
    core.log(f"Saved index: {path}")
    for note in builder.console_notes(advice=not args.index):
        core.log(f"  {note}")
    return True


# --------------------------------------------------------------------------
# --reverse INDEX LIST [details:…]: an unofficial option (the user's,
# 20.11.2026; not in --help, the user guides, DEVELOPMENT or the CHANGELOG;
# described in his notes): the videos of an index page, one line each,
# written to a list file; with details:title,date,lang (22.11.2026, as
# --reverse-details until 24.11.2026) each video under "=" lines with what
# its row shows of them; with chapters (26.12.2026) also the list's "#" title
# and its chapters, "##" to "####" (a playlist's chapter too), in their places.
# --------------------------------------------------------------------------

ROW_LINE = re.compile(r'<div class="line">(.*?)</div>')


NAME = re.compile(r'class="name"[^>]*>(.*?)</(?:a|span)>')
SUBTITLE = re.compile(r'<div class="sub" data-text="([^"]*)">')
SHOWN_DATE = re.compile(r"\d\d\.\d\d\.\d{4}|\d\d\.\d{4}|\d{4}")
LIST_TITLE = re.compile(r'<h1 class="title" data-text="([^"]*)">')
CHAPTER = re.compile(r'<h([2-4]) class="chapter[^"]*">(?:<span class="num">\d+</span>)?'
                     r'<span class="text">(.*?)</span>')


def reverse_rows(page_html: str
                 ) -> list[tuple[str, str | None, str | None, str | None, str | None]]:
    """The videos of an index page in its order, one per row, with what the row
    shows: (line, title, date, language, subtitle). The line: the YouTube id (from the
    row's YouTube link, else from its page's name, for a video no longer on
    YouTube), else the user's own file by its name; a playlist that could not
    be read stays a playlist id. The title: the row's (none when it shows only
    the id); the date and the language: from its line, when it has them; the
    subtitle as written in the list (data-text, formatting marks included). Each
    row is one line of the page (Builder), its own line of details first,
    before any notes."""
    return [found for row in page_html.split("\n") if (found := reverse_row(row))]


def reverse_row(row: str) -> tuple[str, str | None, str | None, str | None, str | None] | None:
    """One line of an index page as reverse_rows() reads it; None for a line
    that is no video's row."""
    if not row.startswith('<div class="row '):
        return None
    line = ROW_LINE.search(row).group(1)
    youtube = re.search(r'href="https://www\.youtube\.com/watch\?v=([^"&]+)"', line)
    page = re.search(r'<a class="name" href="([^"]+)"', row)
    file = re.search(r' data-file="([^"]+)"', row)
    lost = re.search(r'<span class="miss" title="([^"]*)">file not found', line)
    playlist = re.search(r'href="https://www\.youtube\.com/playlist\?list=([^"&]+)"', line)
    if youtube:
        ref = youtube.group(1)
    elif page:
        ref = core.id_in_name(urllib.parse.unquote(page.group(1)), playlists=False)
    elif file:
        ref = urllib.parse.unquote(file.group(1))   # quoted: no "&amp;" in it
    elif lost:
        ref = html.unescape(lost.group(1))
    elif playlist:
        ref = playlist.group(1)
    else:
        return None
    name = NAME.search(row).group(1)
    title = None if name.startswith('<span class="id">') else html.unescape(name)
    sub = SUBTITLE.search(row)
    subtitle = html.unescape(sub.group(1)) if sub else None
    parts = line.split(" · ")
    date = parts[0] if SHOWN_DATE.fullmatch(parts[0]) else None
    language = next((part for part in parts if LANGUAGE_CODE.fullmatch(part)), None)
    return ref, title, date, language, subtitle


def reverse_lines(page_html: str) -> list[str]:
    """--reverse: the line of each video of an index page (reverse_rows())."""
    return [ref for ref, *_ in reverse_rows(page_html)]


REVERSE_DETAILS = ("title", "date", "lang", "chapters")


def reverse_details_spec(text: str) -> tuple[str, ...]:
    """--reverse's third value: details:title,date,lang,chapters (any of
    them, each once, any case) or details:no (the default: none); () for no."""
    head, _, value = text.partition(":")
    names = [name.strip().lower() for name in value.split(",")]
    if head.strip().lower() != "details" or not all(names):
        raise ListFileError(f"--reverse: '{text}': the third value is "
                            f"details:title,date,lang,chapters (any of them) or details:no")
    if names == ["no"]:
        return ()
    for name in names:
        if name == "no":
            raise ListFileError(f"--reverse: '{text}': no goes alone (no details at all)")
        if name not in REVERSE_DETAILS:
            raise ListFileError(f"--reverse: '{text}': '{name}' is not a detail (title, date, "
                                f"lang or chapters)")
        if names.count(name) > 1:
            raise ListFileError(f"--reverse: '{text}': {name} is given more than once")
    return tuple(names)


def reverse_details(page_html: str, details: tuple[str, ...] = ("title", "date", "lang")
                    ) -> list[str]:
    """--reverse with details: each video's line under its "= title" line
    and its "= subtitle" line, if any (with title), and its "= !date: …
    !lang: …" line, date and lang in the order given (each only when asked
    for and the row shows something for it); with chapters, the list's "#"
    title first (when the index has it from a "#" line) and each chapter's
    "##" to "####" line in its place. Videos and chapters apart by a blank
    line; with chapters alone, the videos one under another (only a chapter
    after a blank line)."""
    out = []
    apart = any(key in details for key in ("title", "date", "lang"))
    if "chapters" in details:
        title = LIST_TITLE.search(page_html)    # only an index's "#" line has it, never empty
        if title:
            out.append(f"# {html.unescape(title.group(1))}")
    for page_line in page_html.split("\n"):
        chapter = CHAPTER.match(page_line)
        if chapter and "chapters" in details:
            out += [""] if out else []
            heading = "#" * int(chapter.group(1))
            text = html.unescape(chapter.group(2))
            out.append(f"{heading} {text}" if text else heading)
        found = reverse_row(page_line)
        if not found:
            continue
        ref, title, date, language, subtitle = found
        shown = {"date": date, "lang": language}
        line = " ".join(f"!{key}: {shown[key]}" for key in details
                        if key in shown and shown[key])
        out += [""] if out and apart else []
        out += [f"= {title}"] if title and "title" in details else []
        out += [f"= {subtitle}"] if title and subtitle and "title" in details else []
        out += [f"= {line}"] if line else []
        out.append(ref)
    return out


def folder_lines(folder: Path) -> list[str]:
    """--reverse FOLDER LIST (the user's, 24.11.2026): the names of the video
    files in the folder itself (VIDEO_EXTENSIONS; not its subfolders, not the
    formats of an unfinished --video download, other files left out without a
    word), as they are, one a line, in plain alphabetical order without
    regard to case (no numbers read as numbers: the user numbers 01, 02, …).
    Names the list would read otherwise (#…, >…) are written too: he
    corrects them by hand."""
    names = [path.name for path in folder.iterdir()
             if path.is_file() and path.suffix.lower().lstrip(".") in core.VIDEO_EXTENSIONS
             and not core.FORMAT_PART_RE.search(path.name)]
    return sorted(names, key=lambda name: (name.casefold(), name))


def reverse_index(page_name: str, list_name: str, *more: str
                  ) -> tuple[list[str], int, Path, Path | None]:
    """--reverse INDEX LIST [details:…] or --reverse FOLDER LIST: the lines,
    the number of videos and where they go: the list's name, or, when that
    file exists, the name with "-1" before its extension (then the taken
    name is returned too); both taken is an error, as are a page that is not
    an index made by yt2html and an index or folder without videos."""
    if len(more) > 1:
        raise ListFileError("--reverse takes the index page, the list file and, if you like, "
                            "details:title,date,lang")
    if list_name.lower().startswith("details:"):
        # the list's name left out: it would become a file "details:…" (on
        # Windows an alternate data stream, and a traceback; the user, 04.12.2026)
        raise ListFileError(f"--reverse: the list file's name is missing ({list_name} stands "
                            f"in its place); give: --reverse {page_name} list.txt {list_name}")
    target = list_target(list_name)   # a name not allowed: an error before any reading
    details = reverse_details_spec(more[0]) if more else ()
    if Path(page_name).is_dir():
        if details:   # (details:no asks for nothing: no error)
            raise ListFileError(f"--reverse: a folder gives only its files' names, so no "
                                f"{more[0]}; details: goes with an index page")
        try:
            lines = folder_lines(Path(page_name))
        except OSError as error:
            raise ListFileError(f"cannot read folder '{page_name}': "
                                f"{error.strerror or error}") from None
        if not lines:
            raise ListFileError(f"no video files in '{page_name}'; nothing was written")
        return (lines, len(lines), *target)
    if not page_name.lower().endswith(".html"):
        raise ListFileError(f"--reverse takes an index page (e.g. index.html) or a folder "
                            f"(not {page_name})")
    path = Path(page_name)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ListFileError(f"cannot read index page '{page_name}': "
                            f"{getattr(error, 'strerror', None) or error}") from None
    if '<main class="page index' not in text:
        raise ListFileError(f"'{page_name}' is not an index page made by yt2html")
    count = len(reverse_lines(text))
    if not count:
        raise ListFileError(f"no videos in '{page_name}'; nothing was written")
    lines = reverse_details(text, details) if details else reverse_lines(text)
    return (lines, count, *target)


NOT_IN_NAMES = re.compile(r'[:*?"<>|\x00-\x1f]')   # besides \ and /, the folders' marks


def list_target(list_name: str) -> tuple[Path, Path | None]:
    """Where a list the program writes goes: the name given, or, when that
    file exists, the name with "-1" before its extension (then the taken
    name too); both taken is an error. The user's list is never replaced.
    A name Windows does not allow is an error on every system (a list made
    on one system is used on another)."""
    target = Path(list_name)
    if NOT_IN_NAMES.search(target.name):
        raise ListFileError(f"'{target.name}' cannot be a file name: Windows does not allow "
                            f': * ? " < > | in names')
    if not target.exists():
        return target, None
    other = target.with_name(f"{target.stem}-1{target.suffix}")
    if other.exists():
        raise ListFileError(f"'{target}' and '{other}' exist; give another name")
    return other, target


def write_reverse(lines: list[str], count: int, target: Path, taken: Path | None) -> int:
    """Write a list file (--reverse, --channel); the exit code."""
    try:
        target.parent.mkdir(parents=True, exist_ok=True)   # as -o makes its folder
        # as every file the program writes: bytes, the same line ends on every system
        # (as text, Windows would turn each "\n" into "\r\n")
        core.write_atomically(target, "".join(f"{line}\n" for line in lines))
    except OSError as error:
        core.log(f"FAILED: cannot write the list '{target}': {error.strerror or error}; "
                 f"nothing was written")
        return 1
    if taken:
        core.log(f"Note: {taken} exists, so the list went to {target}.")
    core.log(f"Saved list: {target} ({count} video{'' if count == 1 else 's'})")
    return 0


# --------------------------------------------------------------------------
# --channel CHANNEL LIST PERIOD: an unofficial option (the user's, 22.11.2026,
# --channel-list until 24.11.2026; not in --help, the user guides, DEVELOPMENT
# or the CHANGELOG; described in his notes, 5.4): some videos of a channel,
# chosen by their publication dates or as the newest N, written to a list
# file, without downloading them; at most --take of them (the videos to check
# for a period, N for the newest N).
# --------------------------------------------------------------------------

LAST = re.compile(r"last:(\d+)", re.I)
CHECK_PAUSE = (2, 5)        # seconds between the date requests, chosen at random
PROGRESS_EVERY = 1000       # videos of the channel's list read between progress lines
CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")
CHANNEL_ADDRESS = re.compile(r"(https?://(?:www\.|m\.)?youtube\.com/(?:@[^/?#]+|channel/[^/?#]+"
                             r"|c/[^/?#]+|user/[^/?#]+))(?:[/?#].*)?", re.I)
PERIOD_FORMS = ("DD.MM.YYYY, MM.YYYY or YYYY, or two of them joined by - (a range), "
                "or last:N for the newest N videos")


def channel_videos_url(text: str) -> str:
    """The address of a channel's Videos tab from what the user gave: an
    address of the channel (any of its tabs), @handle or a channel id.
    Raises ListFileError for anything else, a video or playlist named."""
    text = text.strip()
    if text.startswith("@"):
        text = f"{core.YOUTUBE}/{text}"
    elif CHANNEL_ID.fullmatch(text):
        text = f"{core.YOUTUBE}/channel/{text}"
    elif "://" not in text and text.lower().startswith(YOUTUBE_HOSTS):
        text = "https://" + text
    found = CHANNEL_ADDRESS.fullmatch(text)
    if found:
        return found.group(1) + "/videos"
    if core.video_id_from_url(text) or core.playlist_id_from_url(text):
        raise ListFileError(f"--channel takes a channel, not a video or playlist: {text}")
    raise ListFileError(f"--channel: not a YouTube channel: {text} (e.g. "
                        "https://www.youtube.com/@name, @name or a channel id UC…)")


def period_of(text: str, today: dt.date | None = None) -> tuple[dt.date, dt.date]:
    """The first and last day of DD.MM.YYYY, MM.YYYY or YYYY (as "= !date:",
    forced_date()). Raises ValueError."""
    parts = [int(part) for part in forced_date(text, today).split(".")]
    if len(parts) == 3:
        day = dt.date(parts[2], parts[1], parts[0])
        return day, day
    if len(parts) == 2:
        month, year = parts
        following = dt.date(year + month // 12, month % 12 + 1, 1)
        return dt.date(year, month, 1), following - dt.timedelta(days=1)
    return dt.date(parts[0], 1, 1), dt.date(parts[0], 12, 31)


def channel_choice(text: str, today: dt.date | None = None) -> int | tuple[dt.date, dt.date]:
    """The third value of --channel: N of last:N (at most --take: checked by
    the caller), or the first and last day of the period. Raises
    ListFileError."""
    found = LAST.fullmatch(text.strip())
    if found:
        number = int(found.group(1))
        if number < 1:
            raise ListFileError(f"--channel: {text}: last:N takes N of 1 or more")
        return number
    sides = re.split(r"\s*[-–]\s*", text.strip())
    try:
        if len(sides) > 2:
            raise ValueError
        start, end = period_of(sides[0], today)[0], period_of(sides[-1], today)[1]
    except ValueError:
        raise ListFileError(f"--channel: {text}: not a period ({PERIOD_FORMS})") from None
    if start > end:
        raise ListFileError(f"--channel: {text}: the period ends before it starts")
    return start, end


def approximate_day(entry: dict) -> tuple[dt.date, int] | None:
    """yt-dlp's approximate date of a video of the channel's list and the
    unit of the list's "N … ago" behind it, in days (a year from a year on,
    a month from four weeks, a week from seven days, else a day). None
    without a date."""
    if entry.get("timestamp") is None:
        return None
    approximate = dt.datetime.fromtimestamp(entry["timestamp"], dt.timezone.utc).date()
    age = (dt.datetime.now(dt.timezone.utc).date() - approximate).days
    return approximate, 366 if age >= 365 else 31 if age >= 28 else 7 if age >= 7 else 1


def possible_days(entry: dict) -> tuple[dt.date, dt.date] | None:
    """The days a video of the channel's list may have been published on, from
    yt-dlp's approximate date (the list says only "5 months ago", "6 years
    ago": the moment is "now" less that, so the video is from up to one unit
    earlier; a day more on both sides for time zones). None without a date."""
    found = approximate_day(entry)
    if not found:
        return None
    approximate, unit = found
    return approximate - dt.timedelta(days=unit + 1), approximate + dt.timedelta(days=1)


def approximate_comment(entry: dict) -> str | None:
    """last:N: the list's approximate date as a comment line, "// ~" and the
    date as precise as the list tells it: YYYY, MM.YYYY or DD.MM.YYYY (the
    user, 22.11.2026: a comment, as "= !date:" would hide the page's real
    date; on a line of its own, for processing). None without a date."""
    found = approximate_day(entry)
    if not found:
        return None
    approximate, unit = found
    shown = approximate.strftime("%Y" if unit == 366 else "%m.%Y" if unit == 31
                                 else core.DATE_FORMAT)
    return f"// ~{shown}"


def oldest_first(chosen: list[list]) -> list[list]:
    """The chosen videos oldest first (the user, 23.11.2026): the channel's
    list turned round (its Videos tab lists the newest first), then sorted by
    the best day known, the exact one, else the list's approximate one (the
    fourth item of each video); a video with neither stays after the one before
    it. The sort is stable, so videos of one day keep the turned-round order."""
    ordered, keys, key = chosen[::-1], [], dt.date.min
    for video in ordered:
        key = (video[2] if isinstance(video[2], dt.date) else None) or video[3] or key
        keys.append(key)
    return [video for _, video in sorted(zip(keys, ordered), key=lambda pair: pair[0])]


def fetch_channel(url: str, args: argparse.Namespace):
    """yt-dlp's flat list of a channel tab, with approximate dates: first the
    channel's data, then its videos one by one, newest first, a page read only
    when it is reached (so stopping early saves the rest)."""
    opts = {"skip_download": True, "extract_flat": "in_playlist", "noprogress": True,
            "quiet": True, "extractor_args": {"youtubetab": {"approximate_date": [""]},
                                              "youtube": core.WHOLE_LIST}}
    if args.cookies:
        opts["cookiesfrombrowser"] = core.cookies_spec(args.cookies)
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False, process=False)
        for _ in range(3):  # follow a redirect to the real list, as fetch_playlist()
            if info.get("_type") not in ("url", "url_transparent"):
                break
            info = ydl.extract_info(info["url"], download=False, process=False,
                                    ie_key=info.get("ie_key"))
        yield info
        yield from info.get("entries") or []


def check_video(video_id: str, args: argparse.Namespace) -> tuple[dt.date | None, str | None]:
    """A video's publication day, as its page shows it (core.published_day()),
    and its title in the video's own language (yt-dlp's videoDetails title:
    the channel's list gives it in the language asked for, often translated),
    from its own data: one request."""
    info = core.fetch_formats(f"{core.YOUTUBE}/watch?v={video_id}", args)
    return core.published_day(info), info.get("title")


def channel_list(args: argparse.Namespace) -> int:
    """--channel: read the channel's list, choose, write the list file; the
    exit code. The list is read as far as the choice needs, with a line of
    progress every PROGRESS_EVERY videos (no limit: a long channel takes long,
    Ctrl+C stops it and writes nothing)."""
    url, choice, target, taken = args.channel_job
    limit = getattr(args, "take_limit", None)
    period = None if isinstance(choice, int) else choice
    # [id, title as listed, exact day (last:N: the approximate one as a comment)
    #  or None, the list's approximate day or None, the original title or None]
    chosen, read = [], 0
    core.log(f"Reading the videos of {url} (newest first)...")
    try:
        entries = fetch_channel(url, args)
        channel = next(entries)
        for entry in entries:
            video_id = core.entry_video_id(entry)
            if not video_id or entry.get("live_status") == "is_upcoming":
                continue
            read += 1
            approximate = (approximate_day(entry) or [None])[0]
            if read % PROGRESS_EVERY == 0:
                core.log(f"Reading the channel's list: {read:,} videos"
                         + (f", now at {approximate.strftime('%m.%Y')}" if approximate else "")
                         + "...")
            if period is None:
                chosen.append([video_id, entry.get("title"), approximate_comment(entry),
                               approximate, None])
                if len(chosen) == choice:
                    break
                continue
            days = possible_days(entry)
            if days and days[1] < period[0]:
                break                           # older from here on
            if not days or days[0] <= period[1]:
                chosen.append([video_id, entry.get("title"), None, approximate, None])
        entries.close()
    except KeyboardInterrupt:
        core.log("Interrupted (Ctrl+C) while reading the channel: nothing was written.")
        return 130
    except yt_dlp.utils.DownloadError:
        core.log(f"FAILED: {url}")              # yt-dlp has already said why
        return 1
    except yt_dlp.utils.ExtractorError as error:   # from a later page, read lazily
        core.log(f"FAILED: {url}: {core.failure_reason(error)}")
        return 1
    if period:
        core.log(f"Read {core.plural(read, 'video')} of the list; "
                 f"{core.plural(len(chosen), 'video')} may be from the period.")
        if limit is not None and len(chosen) > limit:
            default = " (the default)" if getattr(args, "take", None) is None else ""
            core.log(f"That is more than --take {limit}{default} to check one by one (a "
                     f"request each); give --take {len(chosen)} or --take all, or a shorter "
                     f"period. Nothing was written.")
            return 1
        if chosen:
            core.log(f"Checking the date of each, with a pause of {CHECK_PAUSE[0]}–"
                     f"{CHECK_PAUSE[1]} s between them...")
        try:
            for number, video in enumerate(chosen, 1):
                if number > 1:
                    time.sleep(random.uniform(*CHECK_PAUSE))
                try:
                    video[2], video[4] = check_video(video[0], args)
                except Exception as error:
                    if core.no_connection(error):   # every check after it would fail too
                        core.log(f"FAILED: no connection to YouTube "
                                 f"({core.failure_reason(error)}): nothing was written. Run "
                                 f"the same command again when the connection is back.")
                        return 1
                    core.log(f"  {number}/{len(chosen)} {video[0]}: date not read "
                             f"({core.failure_reason(error)}); kept in the list")
                    continue
                shown = video[2].strftime(core.DATE_FORMAT) if video[2] else "no date"
                core.log(f"  {number}/{len(chosen)} {video[0]}: {shown}")
        except KeyboardInterrupt:
            core.log("Interrupted (Ctrl+C) while checking the dates: nothing was written.")
            return 130
        chosen = [video for video in chosen
                  if video[2] is None or period[0] <= video[2] <= period[1]]
    if not chosen:
        core.log("No videos of the channel in the period; nothing was written.")
        return 0
    name = channel.get("channel") or channel.get("uploader") or channel.get("title") or url
    lines = [f"# {name}",
             f"// {url}, {args.channel[2]}: made by yt2html --channel on "
             f"{dt.date.today().strftime(core.DATE_FORMAT)}; "
             # a period asks each video, whose answer has the original title; last:N
             # asks none, so its titles are the list's (the user, 06.12.2026: two notes)
             + ("original titles" if period else "titles as YouTube lists them (may be "
                                                 "translated)")
             + ", so in comments; oldest first"]
    # the date on a line of its own under the title (the user, 22.11.2026): an exact
    # one as "= !date:" (the page's own date: nothing changes, and a row not yet
    # downloaded shows it), the list's approximate one as a comment
    for video_id, title, day, _, original in oldest_first(chosen):
        lines += ["", f"// {original or title or video_id}"]
        if original and title and title != original:
            lines.append(f"// listed as: {title}")
        if period:
            lines.append(f"= !date: {day.strftime(core.DATE_FORMAT)}" if day
                         else "// date not read")
        elif day:
            lines.append(day)
        lines.append(video_id)
    return write_reverse(lines, len(chosen), target, taken)
