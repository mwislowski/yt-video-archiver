"""yt2html - archive a YouTube video page as a single self-contained HTML file.

The page contains the video's metadata (thumbnail, title, channel, counts,
dates, full description, AI-generated video summary), YouTube's timestamp
lists (Chapters, Walkthroughs), People mentioned, the podcast the video
belongs to, the transcript, the license (if not the standard one) and all
comments with their reply threads, sorted oldest first. Images (thumbnail,
avatars, photos) are embedded as data URIs, so the result is one file that
works offline, like a page saved with SingleFile. The video itself is not
downloaded.

Layout of this file: a video's data put together; --video formats and
--json show; --json add and --json merge; the options and the run. The
settings, the keys of the data and the formatting helpers are in common.py,
what comes from YouTube and how (yt-dlp, the watch page, images) in
fetching.py, the transcript in transcripts.py, the saved data in
datafile.py, the video file in videofile.py, the page in render.py, the
players in player.py, the index of a list file in index.py.

Usage (installed as a command, or with "uv run yt2html" in the project):
    yt2html URL [URL ...] [options]
    yt2html --help
    yt2html --version
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import glob
import os
import random
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import yt_dlp

import yt2html
from yt2html import common, datafile, fetching, render, transcripts, videofile


# --------------------------------------------------------------------------
# A video's data, put together (its parts: fetching.py)
# --------------------------------------------------------------------------

def fetch_info(url: str, args: argparse.Namespace) -> dict:
    """Extract metadata and comments with yt-dlp (no video download)."""
    max_comments = "all" if args.comment_limit is None else str(args.comment_limit)
    opts = {
        "skip_download": True,
        "noplaylist": True,
        # A URL that still turns out to be a playlist or channel returns only
        # the list of its videos, which are not extracted (comments included).
        "extract_flat": "in_playlist",
        "getcomments": not args.no_comments,
        # The video is not downloaded, so a missing format must not be fatal.
        "ignore_no_formats_error": True,
        "format": fetching.NO_MERGE_FORMAT,   # no warning about a missing ffmpeg
        "noprogress": True,
        "extractor_args": {
            "youtube": {
                # Newest first gives the exact chronological order of top-level
                # comments; the page reverses it.
                "comment_sort": ["new"],
                # total, parents, replies, replies per thread
                "max_comments": [max_comments, "all", "all", "all"],
            }
        },
    }
    if args.cookies:
        opts["cookiesfrombrowser"] = fetching.cookies_spec(args.cookies)
    started = time.monotonic()
    with yt_dlp.YoutubeDL(opts) as ydl:
        seen, said = fetching.watch_bot_check(ydl), fetching.watch_no_formats(ydl)
        empty = fetching.watch_empty_replies(ydl)
        info = ydl.sanitize_info(ydl.extract_info(url, download=False))
        fetching.note_bot_check(info, seen, args)
        if info.get("_type") not in ("playlist", "multi_video"):
            videofile.note_no_formats(info, said)
        info[common.ARCHIVED_KEY] = dt.date.today().isoformat()
        fetching.mark_empty_replies(info, empty, info[common.ARCHIVED_KEY])
        datafile.stamp_comment_times(info.get("comments"), info[common.ARCHIVED_KEY])
        if getattr(args, "olang", None):
            info[common.OLANG_KEY] = args.olang
        info[common.DOWNLOAD_KEY] = fetching.download_record(ydl, args)
        if not args.no_comments:
            info[common.LIMIT_KEY] = args.comment_limit
            info[common.LIMIT_GIVEN_KEY] = args.page is not None and args.page["comments"] is not None
        if info.get("_type") not in ("playlist", "multi_video"):
            fetching.add_watch_page_data(ydl, info, cards=not args.no_cards)
            if not args.no_comments:
                datafile.note_comments(info)   # (after the watch page: YouTube's message)
            if args.transcript:
                gaps = dict(info.get(common.NOT_SAVED_KEY) or {})   # the watch page's notes stay
                transcript = transcripts.fetch_transcript(
                    ydl, info, gaps, transcripts.source_keys(args.transcript, None),
                    not_before=transcripts.Deadline(started, transcripts.translation_wait()))
                if transcript:   # none: only its note says so (transcript_gap())
                    info[common.TRANSCRIPT_KEY] = transcript
                fetching.set_gaps(info, gaps)
        return info


# --------------------------------------------------------------------------
# --video formats, --json show
# --------------------------------------------------------------------------

def list_formats(args: argparse.Namespace) -> int:
    """--video formats: for each source, the formats a download can take,
    printed; no page is made. Playlists and channels are not listed."""
    failed = left = listed = 0
    for source in args.sources:
        try:
            if not (common.is_channel_url(source) or common.playlist_id_from_url(source)):
                fetching.taking(args, common.video_id_from_url(source) or source)
        except fetching.TakeReached:
            left += 1
            continue
        if listed:
            print()
        listed += 1
        try:
            if common.is_channel_url(source) or common.playlist_id_from_url(source):
                raise ValueError("--video formats lists single videos, not playlists or "
                                 "channels")
            else:
                info = videofile.fetch_formats(source, args)
            if info.get("_type") in ("playlist", "multi_video"):
                raise ValueError("--video formats lists single videos, not playlists")
        except yt_dlp.utils.DownloadError:
            common.log(f"FAILED: {source}")  # yt-dlp has already printed the reason
            failed += 1
            continue
        except Exception as error:
            common.log(f"FAILED: {source}: {error}")
            failed += 1
            continue
        print("\n".join(videofile.format_list(info)), flush=True)
        if not info[common.DOWNLOAD_KEY]["deno"]:
            common.log("Note: no JavaScript runtime (Deno) found, so YouTube may have offered "
                       "more formats than listed.")
    if left:
        common.log(take_note(args, left))
    return 1 if failed else 0


# --json show (the user's decisions, 25.11.2026): what the saved data hold,
# by the four options, with the files next to them; read only, without YouTube.

SRT_KIND = re.compile(rf"\.({common.LANGUAGE_CODE_PATTERN})\."
                      r"(author|auto-generated|translated|own|fixed)\.srt$", re.IGNORECASE)
SHOW_INDENT = 14   # "  Next to it: " and the lines under it


def show_lines(label: str, lines: list[str]) -> list[str]:
    """One part of a video's block: the label, then its lines under each other."""
    lines = lines or ["none"]
    head = f"  {label + ':':<{SHOW_INDENT - 2}}"
    return [head + lines[0]] + [" " * SHOW_INDENT + line for line in lines[1:]]


def show_data(info: dict, level: str = "standard") -> list[str]:
    """The Data part: the download and the later runs (the playlist is in
    Contents). show:full names each run with its time and what it did;
    standard folds them as the Downloaded row does (folded_runs(); the user,
    07.12.2026 and 13.12.2026: what they added is in Contents)."""
    epoch = info.get("epoch")
    when = (render.date_time(dt.datetime.fromtimestamp(epoch)) if epoch else
            common.format_date(info[common.ARCHIVED_KEY]) if info.get(common.ARCHIVED_KEY) else "date unknown")
    version = (info.get(common.DOWNLOAD_KEY) or {}).get("yt2html")
    updates, before, first = datafile.copy_runs(info)
    lines = [f"downloaded {when}" + (f" (yt2html {version})" if version else "")
             + (", again (--page ovr)" if first else "")]

    def run_line(update: dict) -> str:
        done = list(update.get("added") or [])
        comments = update.get("comments") or {}
        done += [common.plural(comments[key], word) + after for key, word, after in
                 (("new", "new comment", ""), ("gone", "comment", " gone"),
                  ("back", "comment", " back")) if comments.get(key)]
        return (f"{datafile.run_event(update)} {common.format_date(update['date'])} "
                f"{update.get('time') or ''}".rstrip()
                + (f" ({', '.join(done)})" if done else ""))

    def runs(updates: list[dict]) -> list[str]:
        return ([run_line(update) for update in updates] if level == "full"
                else render.folded_runs(updates, {}))

    lines += runs(updates)
    if first:   # the copies before this one
        lines += [f"before it: downloaded {common.format_date(first)}"]
        lines += [f"before it: {line}" for line in runs(before)]
    unavailable = info.get(common.UNAVAILABLE_KEY)
    if unavailable:
        lines.append(f"no longer on YouTube: {unavailable.get('reason') or 'reason unknown'}")
    return lines


# The state of a part of the copy (notes 5.4, the user's decisions 26.11.2026):
# what the data hold, what a command asked for and did not get (NOT_SAVED_KEY),
# and, for the full map only, what no command asked for.
SAVED, PARTLY_SAVED, NOT_SAVED, NOT_ASKED = "saved", "partly saved", "not saved", "not asked for"
CONTENTS_LABEL_WIDTH = 18   # "extra audio en", "transcript fr"; a longer label shifts its line
SHOW_LEVELS = ("brief", "standard", "full")   # --json show:LEVEL; standard when not given


def gap_state_text(entry: dict) -> str:
    """A NOT_SAVED_KEY entry for Contents: the reason, the day, and whether
    the same command asks for it again."""
    day = f", {common.format_date(entry['date'])}" if entry.get("date") else ""
    return (f"{entry.get('reason') or 'reason unknown'}{day}"
            + ("" if entry.get("again") else " (not asked for again)"))


def contents_playlist(info: dict, gaps: dict, page=None) -> list[tuple]:
    playlist = info.get(common.PLAYLIST_KEY)
    if not playlist:
        return [("playlist", NOT_ASKED, ["downloaded on its own"])]
    return [("playlist", SAVED, [f"video {playlist.get('position') or '?'} of "
                                 f"{playlist.get('count') or '?'} in "
                                 f"{playlist.get('title') or playlist.get('id') or '?'}"])]


def contents_video_page(info: dict, gaps: dict, page=None) -> list[tuple]:
    status = fetching.watch_page_status(info)
    if status == "read":
        return [("video page", SAVED, [])]
    note = gaps.get(common.WATCH_PAGE_GAP) or {}
    day = f", {common.format_date(note['date'])}" if note.get("date") else ""
    if status == "partial":
        return [("video page", PARTLY_SAVED,
                 [f"{note.get('reason')}{day}", "(transcript language guessed)"])]
    return [("video page", NOT_SAVED, [f"{note.get('reason')}{day}",
                                       "(--page ovr downloads it anew)"])]


def contents_markers(info: dict, gaps: dict, page=None) -> list[tuple]:
    """Chapters first, then the other timestamp lists, as in "About this copy"."""
    lists = fetching.marker_lists_of(info)
    read = fetching.watch_page_status(info) != "failed"
    parts = []
    for item in sorted(lists, key=lambda m: m.get("id") != "chapters"):
        count = len(item.get("items") or [])
        if item.get("id") == "chapters":
            origin = (render.CHAPTER_ORIGINS.get(item.get("source"), "origin unclear") if read
                      else "origin unknown")
            parts.append(f"chapters ({count}), {origin}")
        else:
            parts.append(f"{(item.get('title') or 'timestamps').lower()} ({count})")
    earlier = fetching.earlier_markers(info)
    return [("markers", SAVED, ["; ".join(parts) or "none"]
             + ([f"earlier: {earlier}"] if earlier else []))]


def contents_cards(info: dict, gaps: dict, page=None) -> list[tuple]:
    if common.CARDS_KEY in info:
        cards = info[common.CARDS_KEY]
        return [("info cards", SAVED, [str(len(cards)) if cards else "none"])]
    if common.CARDS_GAP in gaps:
        return [("info cards", NOT_SAVED, [gap_state_text(gaps[common.CARDS_GAP])])]
    return [("info cards", NOT_ASKED, [])]


def contents_transcript(info: dict, gaps: dict, page=None) -> list[tuple]:
    """The transcript, then each of its sources (a translation, YouTube's or
    one's own, subtitles of their own) with what is noted of it."""
    note = transcripts.transcript_gap(info)
    if not info.get(common.TRANSCRIPT_KEY):
        rows = [("transcript", NOT_SAVED, [gap_state_text(note)]) if note else
                ("transcript", NOT_ASKED, [])]
    else:
        transcript = info[common.TRANSCRIPT_KEY]
        kind = "auto-generated" if transcript.get("kind") == "auto" else "by the author"
        name = transcript.get("name") or transcript.get("language") or "language unknown"
        rows = [("transcript", SAVED,
                 [f"{transcript.get('language') or '?'} ({name}, {kind}), "
                  f"{common.plural(len(transcript.get('cues') or []), 'line')}"])]
    transcript = info.get(common.TRANSCRIPT_KEY) or {}
    youtube, own = transcripts.translations_of(transcript), transcripts.own_of(transcript)
    tracks = transcript.get("tracks") or {}
    noted = transcripts.transcript_gaps(info)
    for source in sorted(set(youtube) | set(own) | set(tracks) | set(noted)):
        saved = []
        if source in youtube:
            saved.append("YouTube's translation")
        if source in own:
            day = (own[source].get("own") or {}).get("date")
            saved.append("own translation" + (f", {common.format_date(day)}" if day else ""))
        if source in tracks:
            saved.append("subtitles of their own")
        note = noted.get(source)
        if saved and note:
            rows.append((f"transcript {source}", PARTLY_SAVED,
                         ["; ".join(saved) + f"; not saved: {gap_state_text(note)}"]))
        elif saved:
            rows.append((f"transcript {source}", SAVED, ["; ".join(saved)]))
        else:
            rows.append((f"transcript {source}", NOT_SAVED, [gap_state_text(note)]))
    return rows


def contents_comments(info: dict, gaps: dict, page=None) -> list[tuple]:
    status = datafile.comment_status(info)
    if status == "not-downloaded":
        return [("comments", NOT_ASKED, ["--page comments:no"])]
    note = gaps.get(common.COMMENTS_GAP) or {}
    day = f", {common.format_date(note['date'])}" if note.get("date") else ""
    if status in ("turned-off", "unavailable"):
        reason = datafile.comments_gap_reason(info) or ""
        return [("comments", NOT_SAVED, [f"{reason.rstrip('.') if day else reason}{day}",
                                         "(--json refresh asks again)"])]
    saved = info["comments"]
    count_text, _ = fetching.youtube_comment_count(info)
    text = f"{len(saved)}" + (f" of {count_text}" if count_text else "")
    text += {"complete": "", "interrupted": ", interrupted (Ctrl+C)",
             "limited": f", limited to {info.get(common.LIMIT_KEY)}"}[status]
    if empty := render.empty_threads(saved):
        text += f", replies of {common.plural(empty, 'thread')} not received"
    gone = sum(1 for c in saved if c.get(common.MISSING_SINCE_KEY))
    if gone:
        text += f", {gone} not on YouTube"
    texts = [text + (day if status == "interrupted" else "")]
    if status == "interrupted":
        texts.append("(--json refresh gets the rest)")
    closed = info.get(common.COMMENTS_CLOSED_KEY) or []
    if closed and not closed[-1].get("until"):
        texts.append(f"turned off on YouTube since {common.format_date(closed[-1]['from'])}")
    return [("comments", PARTLY_SAVED if status == "interrupted" else SAVED, texts)]


def contents_images(info: dict, gaps: dict, page=None) -> list[tuple]:
    """The images, from the notes the page keeps (`page`: page_image_notes(),
    None without a page or its notes: no line)."""
    if page is None:
        return []
    notes = [page[key] for key in render.IMAGE_PARTS if key in page]
    if not notes:
        return [("images", SAVED, [])]
    days = sorted(n["date"] for n in notes if n.get("date"))
    return [("images", PARTLY_SAVED, [n.get("reason") or "reason unknown" for n in notes]
             + [(f"(since {common.format_date(days[0])}; " if days else "(")
                + "each page build tries again)"])]


def contents_video_file(info: dict, gaps: dict, page=None) -> list[tuple]:
    record = info.get(common.VIDEO_KEY) or {}
    video = record.get("video") or {}
    note = gaps.get("video")
    rows = []
    if video:
        what = " ".join(str(v) for v in (video.get("quality"), video.get("codec")) if v)
        if video.get("audio"):
            what += f" + {video['audio']}" + (f" {video['audio_codec']}"
                                               if video.get("audio_codec") else "")
        when = common.format_date(video["date"]) if video.get("date") else "found next to the page"
        parameters = render.video_parameters(info)
        rows.append(("video file", SAVED, [f"{what or video.get('file') or 'video'}, {when}"
                                           + (f" (--video {parameters})" if parameters else "")]))
    elif note:
        rows.append(("video file", NOT_SAVED, [gap_state_text(note)]))
    else:
        rows.append(("video file", NOT_ASKED, []))
    return rows


def contents_extra_audio(info: dict, gaps: dict, page=None) -> list[tuple]:
    rows = [(f"extra audio {track['audio']}", SAVED, [track["role"]] if track.get("role") else [])
            for track in (info.get(common.VIDEO_KEY) or {}).get("extra_audio") or []]
    rows += [(f"extra audio {key.partition(' ')[2]}", NOT_SAVED, [gap_state_text(entry)])
             for key, entry in sorted(gaps.items()) if key.partition(" ")[0] == "audio"]
    return rows or [("extra audio", NOT_ASKED, [])]


# The parts of a copy, in the order of "About this copy" (notes 5.4, the user's
# decisions 26.11.2026): its name in --json show, the first word of the
# NOT_SAVED_KEY entries it reads ("" for none), and how to tell its state.
# The list is the one place that knows them (docs/DEVELOPMENT.md, *The parts
# of a copy*, names the same ones; a test keeps the two together).
ELEMENTS = (
    ("playlist", "", contents_playlist),
    ("video page", "watch", contents_video_page),
    ("markers", "", contents_markers),
    ("info cards", "cards", contents_cards),
    ("transcript", "transcript", contents_transcript),
    ("comments", "comments", contents_comments),
    ("images", "", contents_images),
    ("video file", common.VIDEO_GAP, contents_video_file),
    ("extra audio", "audio", contents_extra_audio),
)


def show_contents(info: dict, page=None) -> list[tuple]:
    """Each part of the copy (ELEMENTS) with its state: [(label, state,
    [text, …])]; a note no part reads comes last under its own key, so
    nothing noted is left out. `page`: the image notes of the page next to
    the data (contents_images())."""
    gaps = info.get(common.NOT_SAVED_KEY) or {}
    rows = [row for _, _, describe in ELEMENTS for row in describe(info, gaps, page)]
    owned = {notes for _, notes, _ in ELEMENTS if notes}
    rows += [(key, NOT_SAVED, [gap_state_text(entry)]) for key, entry in sorted(gaps.items())
             if key.partition(" ")[0] not in owned]
    return rows


SHOW_WIDTH = 100   # a line of --json show, at most, unless a name or YouTube's text is longer


def contents_lines(rows: list[tuple]) -> list[str]:
    """The Contents part's lines: the label in its column, the state and
    what it holds; more lines under the text. A line longer than SHOW_WIDTH
    puts its closing remark in brackets on the next line (nothing else is
    broken: names and commands stay whole, to be found and copied)."""
    lines = []
    for label, state, texts in rows:
        head = f"{label:<{CONTENTS_LABEL_WIDTH}}  "
        texts = [text for text in texts if text]
        first = head + state + (f": {texts[0]}" if texts else "")
        remark = re.search(r" (\([^()]*\))$", first)
        if remark and SHOW_INDENT + len(first) > SHOW_WIDTH:
            first, texts = first[:remark.start()], texts[:1] + [remark.group(1)] + texts[1:]
        lines.append(first)
        lines += [" " * len(head) + text for text in texts[1:]]
    return lines


def show_versions(transcript: dict) -> list[str]:
    """The --transcript versions --json use can show from the data: plain
    and timed, then for each source the shortest version that takes it
    (dual for a translation, plain for subtitles of their own)."""
    if not transcript.get("cues"):
        return []
    versions = ["plain", "timed"]
    if transcripts.has_fixes(transcript):   # the corrected original, and YouTube's text beside it
        language = transcript.get("language") or "und"
        versions += [f"timed:{language}.fixed", f"timed:{language}.{transcripts.original_kind(transcript)}"]
    youtube, own = transcripts.translations_of(transcript), transcripts.own_of(transcript)
    for code in sorted(set(youtube) | set(own)):
        if code in own:
            versions.append(f"dual:{code}")
        if code in youtube:
            versions.append(f"dual:{code}.translated" if code in own else f"dual:{code}")
    versions += [f"plain:{key}" for key in sorted(transcript.get("tracks") or {})]
    return versions


def show_transcript(info: dict) -> list[str]:
    """The Transcript part, beside Contents: the corrections and the versions
    --json use can show; none without a transcript."""
    transcript = info.get(common.TRANSCRIPT_KEY)
    if not transcript:
        return []
    lines = []
    fixed = transcript.get("fixed") or {}
    if fixed.get("cues"):
        lines.append(f"corrections: {fixed.get('file') or 'file unknown'}"
                     + (f" ({common.format_date(fixed['date'])})" if fixed.get("date") else ""))
    lines.append("possible: " + (", ".join(show_versions(transcript)) or "none"))
    return lines


def kept_page(options: dict | None, version: str | None = None, load: bool = False) -> str:
    """The --page and --transcript that make the page again as it is, from
    its options (read_page_options(); the user, 17.12.2026: a command that
    asks again must not take the page's sections away), with `version` added
    to its versions and, with `load`, --json use first. For a page without
    options (or none): as before, `version` beside the original, or the
    transcript with load."""
    if options is None:
        return ((" --json use" if load else "")
                + (f" --transcript plain,{version}" if version else
                   " --transcript" if load else ""))
    versions = [item for item in (options.get("transcript") or "").split(",") if item]
    if version and version not in versions:
        versions = (versions or ["plain"]) + [version]
    return ((" --json use" if load else "")
            + (f" --page {options['page']}" if options.get("page") else "")
            + (f" --transcript {','.join(versions)}" if versions else ""))

def again_as_it_is(page: Path | None) -> str:
    """The --json use that makes a page from its data again as it is: with
    the page's own options (use:kept; the user, 28.12.2026), else (no page)
    with the transcript."""
    return " --json use:kept" if page else kept_page(None, load=True)


def show_hints(info: dict, folder: Path = Path(common.DEFAULT_OUTPUT_DIR),
               page: Path | None = None) -> list[str]:
    """The commands that ask again for what is noted with `again`, for data
    in `folder` (review D1: with its -o, and an id starting with "-" as an
    address), keeping the `page` next to them as it is (kept_page()). A
    translation into a language of one's own translation is named
    `.translated`: without a kind the version takes one's own
    (source_keys()). Each command once: a page that shows both of two
    refused translations gives the same one for each (the user, 30.12.2026)."""
    hints = []
    video = common.command_source(info.get("id") or "") + folder_option(folder)
    own = transcripts.own_of(info.get(common.TRANSCRIPT_KEY) or {})
    options = render.read_page_options(page)
    for key, entry in sorted((info.get(common.NOT_SAVED_KEY) or {}).items()):
        kind, _, source = key.partition(" ")
        if entry.get("again") and source and kind == "transcript":
            version = (f"plain:{source}" if "." in source else
                       f"dual:{source}.translated" if source in own else f"dual:{source}")
            hints.append(f"to try again: yt2html {video} --json add{kept_page(options, version)}")
        elif entry.get("again") and kind == "audio":
            hints.append(f"to try again: yt2html {video} --json add --video audio:{source}"
                         + kept_page(options))
        elif entry.get("again") and key == common.VIDEO_GAP:
            parameters = render.video_parameters(info)
            hints.append(f"to try again: yt2html {video} --json add --video"
                         + (f" {parameters}" if parameters else "") + kept_page(options))
    return list(dict.fromkeys(hints))


def show_files(info: dict, folder: Path, mark: str | None = None) -> tuple[list[str], dict]:
    """The Next to it part: the page (whether it was made from these data,
    `mark`: made_from()), the video files (whether the data describe them:
    the Video file row and the yellow marks need it), the extra audio and the
    SRT files; and what the summary counts."""
    ident = info.get("id")
    record = info.get(common.VIDEO_KEY) or {}
    video = record.get("video") or {}
    pages = common.files_with_id(folder, ident, (".html",))
    found = {"page": bool(pages), "behind": bool(pages) and not render.made_from(pages[0], mark)}
    parts = ["no page" if not pages else
             "page (not made from these data)" if found["behind"] else "page"]
    videos = videofile.video_files(folder, ident)
    found["described"] = False
    for path in videos:
        same = bool(video.get("quality")) and video.get("size") == path.stat().st_size
        found["described"] = found["described"] or same
        parts.append(f"{path.suffix.lstrip('.')} ({'described' if same else 'not described'})")
    missing = [video["file"]] if video.get("file") and not videos else []
    for track in record.get("extra_audio") or []:
        key = (track["audio"], track.get("role"))
        if common.file_by_suffix(folder, ident, videofile.audio_suffix(key), "audio files"):
            parts.append(videofile.audio_suffix(key).lstrip("."))
        else:
            missing.append(track.get("file") or videofile.audio_suffix(key).lstrip("."))
    srt = common.files_with_id(folder, ident, (".srt",))
    if srt:
        kinds = [f"{m.group(1)} ({m.group(2).lower()})" if (m := SRT_KIND.search(p.name))
                 else p.name for p in srt]
        parts.append(f"{common.plural(len(srt), 'SRT')}: {', '.join(kinds)}")
    lines = [", ".join(parts)]
    if missing:
        lines.append("missing: " + ", ".join(missing))
    found["missing"] = bool(missing)
    return lines, found


def show_block(info: dict, data_path: Path, level: str = "standard") -> tuple[list[str], dict]:
    """The block of one video at `level` (SHOW_LEVELS: brief is one line),
    and what the summary counts of it."""
    size = data_path.stat().st_size
    size_text = f"{size / 1e6:.1f} MB" if size >= 1e6 else f"{-(-size // 1000)} kB"
    head = f"{info.get('title') or '(no title)'} [{info.get('id') or '?'}]"
    pages = common.files_with_id(data_path.parent, info.get("id"), (".html",))
    rows = show_contents(info, render.page_image_notes(pages[0]) if pages else None)
    files, found = show_files(info, data_path.parent, render.data_mark(data_path.read_bytes()))
    record = info.get(common.TRANSCRIPT_KEY) or {}
    video = (info.get(common.VIDEO_KEY) or {}).get("video") or {}
    found.update(not_saved=any(state in (NOT_SAVED, PARTLY_SAVED) for _, state, _ in rows),
                 transcript=bool(record.get("cues")), youtube=sorted(transcripts.translations_of(record)),
                 own=bool(transcripts.own_of(record)), fixed=bool((record.get("fixed") or {}).get("cues")),
                 quality=video.get("quality") if info.get(common.VIDEO_KEY) else None,
                 video=bool(videofile.video_files(data_path.parent, info.get("id"))))
    if level == "brief":
        return [f"{head}  {show_brief(rows, found)}"], found
    if level != "full":
        rows = [row for row in rows if row[1] != NOT_ASKED]
    hints = show_hints(info, data_path.parent, pages[0] if pages else None)
    if not found["page"] or found["behind"]:   # a page there: again as it is
        hints.append(f'to make the page{" from these data" if found["page"] else ""}: '
                     f'yt2html "{data_path.name}"{folder_option(data_path.parent)}'
                     + again_as_it_is(pages[0] if pages else None))
    transcript = show_transcript(info)
    # show:full: what --video could take, as YouTube offered it then (the
    # user, 16.12.2026; --video formats asks YouTube now)
    day = videofile.formats_day(info)
    formats = ([f"as on YouTube on {common.format_date(day)} (saved data):" if day
                else "as on YouTube when saved:"] + videofile.format_list(info, saved=True)[1:]
               if level == "full" else [])
    lines = ([f"{head}  ({data_path.name}, {size_text})"]
             + show_lines("Data", show_data(info, level)) + show_lines("Contents", contents_lines(rows))
             + (show_lines("Transcript", transcript) if transcript else [])
             + (show_lines("Formats", formats) if formats else [])
             + show_lines("Next to it", files) + [f"  ({hint})" for hint in hints])
    return lines, found


def show_brief(rows: list[tuple], found: dict) -> str:
    """--json show:brief: only what is missing, by the names of Contents,
    and the page and files next to it; "all saved" when nothing is."""
    parts = []
    for state in (NOT_SAVED, PARTLY_SAVED):
        labels = list(dict.fromkeys(label for label, row_state, _ in rows if row_state == state))
        if labels:
            parts.append(f"{state}: {', '.join(labels)}")
    if not found["page"]:
        parts.append("no page")
    elif found["behind"]:
        parts.append("page not made from these data")
    if found["missing"]:
        parts.append("files missing")
    return "; ".join(parts) or "all saved"


def show_summary(found: list[dict], without: list[str]) -> str:
    """The last line for several videos: what the data and the files have."""
    parts = []
    translations = Counter(code for f in found for code in f["youtube"])
    texts = [f"translation {code} in {n}" for code, n in sorted(translations.items())]
    for key, word in (("own", "own translations"), ("fixed", "corrections")):
        n = sum(1 for f in found if f[key])
        if n:
            texts.append(f"{word} in {n}")
    no_transcript = sum(1 for f in found if not f["transcript"])
    if no_transcript:
        texts.append(f"no transcript in {no_transcript}")
    parts.append(", ".join(texts) or "no translations")
    videos = [f for f in found if f["video"]]
    if videos:
        qualities = Counter(f["quality"] for f in videos if f["quality"])
        # "720p 30 fps: 48": the quality without its comma, the number after a colon,
        # the items apart by semicolons (the user, 15.12.2026)
        detail = ["; ".join(f"{q.replace(', ', ' ')}: {n}" for q, n in sorted(
            qualities.items(), key=lambda item: -int(re.match(r"\d*", item[0]).group() or 0)))]
        undescribed = sum(1 for f in videos if not f["described"])
        if undescribed:
            detail.append(f"{undescribed} not described")
        detail = "; ".join(d for d in detail if d)
        parts.append(f"video in {len(videos)}" + (f" ({detail})" if detail else ""))
    else:
        parts.append("no video files")
    for key, word in (("not_saved", "something not saved in"), ("missing", "files missing in")):
        n = sum(1 for f in found if f[key])
        if n:
            parts.append(f"{word} {n}")
    pages = sum(1 for f in found if not f["page"])
    if pages:
        parts.append(f"no page for {pages}")
    behind = sum(1 for f in found if f["behind"])
    if behind:
        parts.append(f"a page not made from its data for {behind}")
    if without:
        parts.append(f"no saved data for {len(without)} ({', '.join(without)})")
    return f"{common.plural(len(found), 'video')}: " + "; ".join(parts)


def show_saved(args: argparse.Namespace) -> int:
    """--json show: a block for each saved data file (the sources as for
    --json use, or the videos of --index FILE: its video lines and the
    playlists as the index page keeps them, nothing read from YouTube), at
    the level of show:LEVEL (SHOW_LEVELS; a line for each with brief), then
    a summary for several. 1 when a source given in the command has no
    readable data; a video of the list without data is only counted."""
    output_dir = Path(args.output_dir)
    without = []
    if args.index is not None:
        from yt2html import index   # (here: that module imports this one)
        ids, notes = index.saved_list_videos(args)
        for note in notes:
            common.log(note)
        sources = []
        for video_id in ids:
            if common.file_with_id(output_dir, video_id, (".info.json",), "saved data files"):
                sources.append(video_id)
            else:
                without.append(video_id)
    else:
        sources = args.sources
    level = getattr(args, "show_level", "standard")
    failed, found = 0, []
    for source in sources:
        try:
            data_path = saved_data_path(source, output_dir)
            info = datafile.read_saved(data_path)
            lines, facts = show_block(info, data_path, level)
        except (OSError, ValueError) as error:
            common.log(f"FAILED: {source}: {getattr(error, 'strerror', None) or error}")
            failed += 1
            continue
        if found and level != "brief":   # brief: a line for each video, one under the other
            print()
        print("\n".join(lines), flush=True)
        found.append(facts)
    if len(found) > 1 or (found and without):
        print()
        print(show_summary(found, without), flush=True)
    elif without:
        print(f"No saved data for {', '.join(without)}.")
    return 1 if failed else 0


# --------------------------------------------------------------------------
# Playlists and what a run learns about them
# --------------------------------------------------------------------------
#
# The index of a list file (--index FILE, --index-only FILE) is made by the
# module index.

class Run:
    """What this run learned: the playlists read (for "About this copy" of
    their videos and for the index)."""

    def __init__(self):
        self.playlists: dict[str, dict] = {}  # playlist id -> its list (read_playlist())


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------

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
    info = fetching.fetch_playlist(source, args)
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


def playlist_videos(source: str, args: argparse.Namespace, seen: set[str],
                    run: Run) -> list[str]:
    """Watch URLs of the videos of a playlist, without those already in `seen`
    (videos given earlier in this run or twice in the playlist); adds the
    new ones to `seen`."""
    section = read_playlist(source, args, run)
    urls = []
    for entry in section["entries"]:
        if entry["id"] not in seen:
            seen.add(entry["id"])
            urls.append(entry["url"])
    listed = len(section["entries"])
    duplicates = listed - len(urls)
    note = f" ({common.plural(duplicates, 'duplicate')} ignored)" if duplicates else ""
    common.log(f'Playlist "{section["title"]}": {common.plural(listed, "video")}{note}.')
    return urls


def playlist_context(run: Run, source: str, url: str) -> dict | None:
    """The playlist a video comes from, for "About this copy": its id, title,
    the video's position (first occurrence) and the number of videos."""
    section = run.playlists.get(common.playlist_id_from_url(source) or source)
    video_id = common.video_id_from_url(url)
    if not section:
        return None
    entries = section["entries"]
    position = next((i for i, e in enumerate(entries, 1) if e["id"] == video_id), None)
    return {"id": section["playlist_id"], "title": section["title"],
            "position": position, "count": len(entries)}


# --------------------------------------------------------------------------
# --json add: the saved data a source names, the transcript added to them
# --------------------------------------------------------------------------

def update_data_path(source: str, output_dir: Path) -> Path | None:
    """The saved data a --json add source adds to: a saved data file
    given as it is, else the ".info.json" file with the video's id in square
    brackets in the output folder; None when there is none. Raises ValueError
    for a file name that leads nowhere."""
    path = Path(source)
    other = not_a_page(source)
    if other:   # (an .html file without an id; its page would be read as saved data)
        raise ValueError(other)
    if path.is_file():   # (other names with an id came as URLs: update_source())
        return path
    if "://" not in source and has_wildcards(source):   # (a URL has its "?")
        raise ValueError(f"no file matches {source}")
    video_id = common.video_id_from_url(source)
    if not video_id:
        if source.lower().endswith(".json"):
            raise ValueError(f"no such file: {source}")
        return None
    return common.file_with_id(output_dir, video_id, (".info.json",), "saved data files")


def update_transcript(info: dict, args: argparse.Namespace, whole: bool,
                      targets: list[str], fresh: dict | None = None,
                      started: float | None = None) -> list[str]:
    """--json add: the transcript (`whole`) or only its translations into
    `targets`, from fresh player data (no comments, no watch page: caption
    addresses expire, and the saved data know the track and the languages);
    --json refresh passes the `fresh` data it fetched at `started`.
    Returns what was added, for UPDATES_KEY."""
    opts = {"skip_download": True, "noplaylist": True, "ignore_no_formats_error": True,
            "noprogress": True, "quiet": True, "format": fetching.NO_MERGE_FORMAT}
    if args.cookies:
        opts["cookiesfrombrowser"] = fetching.cookies_spec(args.cookies)
    with yt_dlp.YoutubeDL(opts) as ydl:
        if fresh is None:
            common.log("Fetching the video's data (no comments) for what is missing...")
            started = time.monotonic()
            seen = fetching.watch_bot_check(ydl)
            fresh = ydl.sanitize_info(ydl.extract_info(f"{common.YOUTUBE}/watch?v={info.get('id')}",
                                                       download=False))
            fetching.note_bot_check(fresh, seen, args)
        # the track and the languages as the saved data know them
        data = transcripts.with_page_choices(fresh, info)
        not_before = transcripts.Deadline(started, transcripts.translation_wait())
        if whole:
            saved = info.get(common.TRANSCRIPT_KEY)
            own = transcripts.own_of(saved or {})
            fixed = (saved or {}).get("fixed")
            # the transcript's notes go with it; those of this download come
            gaps = transcripts.without_transcript_gaps(info.get(common.NOT_SAVED_KEY) or {})
            transcript = transcripts.fetch_transcript(ydl, data, gaps, targets, not_before)
            if transcript is None and saved:
                olang = data.get(common.OLANG_KEY)
                if not olang or transcripts.base_language(olang) == transcripts.base_language(saved.get("language")):
                    # captions the saved transcript came from, missing now: not a new version
                    common.log(f"  The saved transcript ({saved.get('name') or saved.get('language')}) "
                               f"stays, with all it holds: YouTube's data have no captions for it "
                               f"now. Try --transcript ovr again later.")
                    return []
                # --olang chose another language, and it has no captions: as asked, but named
                lost = "; ".join(datafile.transcript_parts(saved))
                common.log(f"  The saved transcript is dropped (lost: {lost}).")
            if transcript is None:   # none came: only its note says so
                info.pop(common.TRANSCRIPT_KEY, None)
                fetching.set_gaps(info, gaps)
                return []
            info[common.TRANSCRIPT_KEY] = transcript
            drop_own_versions(transcript, own, fixed, (saved or {}).get("language"))
            kept = keep_youtube_translations(transcript, saved or {}, transcripts.split_keys(targets)[0], gaps)
            fetching.set_gaps(info, gaps)
            return (["transcript"] + [f"translation {language}"
                                      for language in transcripts.translations_of(transcript)
                                      if language not in kept]
                    + [f"subtitles {key}" for key in transcript.get("tracks") or {}])
        transcript = info[common.TRANSCRIPT_KEY]
        gaps = dict(info.get(common.NOT_SAVED_KEY) or {})
        before = set(transcripts.translations_of(transcript)) | set(transcript.get("tracks") or {})
        translations = transcripts.split_keys(targets)[0]
        track = transcripts.choose_caption_track(data)
        url = transcripts.json3_url(track[2]) if track else None
        if translations and (not url or (track[0], track[1])
                             != (transcript.get("kind"), transcript.get("language"))):
            reason = (f"the transcript's captions ({transcript.get('name')}) are not in "
                      "YouTube's data now")
            common.log(f"No translation into {', '.join(translations)}: {reason}.")
            for target in translations:
                fetching.note_gap(gaps, transcripts.gap_key(target), reason, again=True)
            url = None
        named = transcripts.split_keys(transcripts.source_keys(args.transcript, transcript.get("language"),
                                                               set(transcripts.own_of(transcript))))[1]
        transcripts.add_sources(ydl, data, transcript, url, targets, gaps, not_before, named)
        fetching.set_gaps(info, gaps)
        return ([f"translation {language}" for language in transcripts.translations_of(transcript)
                 if language not in before]
                + [f"subtitles {key}" for key in transcript.get("tracks") or {}
                   if key not in before])


def keep_youtube_translations(transcript: dict, saved: dict, asked: list[str],
                              gaps: dict) -> set[str]:
    """--transcript ovr: a translation of YouTube's that the command asks for
    and that did not come now (refused, or no longer offered) stays as saved
    when it still fits the transcript downloaded again (the same lines at the
    same times), instead of its note in `gaps`; one that no longer fits
    is dropped with a message. Those not asked for go, as ovr asks. Returns
    the languages kept."""
    kept = set()
    earlier = transcripts.translations_of(saved)
    for language in asked:
        if language in transcripts.translations_of(transcript) or language not in earlier:
            continue
        reason = (gaps.get(transcripts.gap_key(language)) or {}).get("reason")
        try:
            check_own_cues(earlier[language].get("cues") or [], transcript)
        except ValueError as problem:
            common.log(f"  YouTube's translation into '{language}' did not come now, and the saved "
                       f"one is dropped: it no longer fits the transcript ({problem}).")
            continue
        transcript.setdefault("translations", {})[language] = earlier[language]
        gaps.pop(transcripts.gap_key(language), None)
        kept.add(language)
        common.log(f"  YouTube's translation into '{language}' did not come now"
                   + (f" ({reason})" if reason else "") + "; the saved one stays.")
    return kept


def drop_own_versions(transcript: dict, own: dict, fixed: dict | None,
                      language: str | None) -> None:
    """--transcript ovr replaces what is saved with YouTube's: one's own
    translations and corrections are dropped, even those that still fit (the
    user, 07.12.2026: who gives ovr expects it; --json merge brings them
    back, knowingly). One line says what was dropped and whether it fits the
    new transcript, by --json merge's rule (check_own_cues())."""
    def misfit(cues: list) -> str | None:
        saved = transcript.get("cues") or []
        if len(cues) != len(saved):
            return f"{common.plural(len(cues), 'line')} in it, {len(saved)} now"
        try:
            check_own_cues(cues, transcript)
        except ValueError:
            return "its lines start at other times"
        return None

    fits, parts = [], []
    for code, entry in own.items():
        why = ("the transcript is now in that language"
               if transcripts.base_language(code) == transcripts.base_language(transcript.get("language"))
               else misfit(entry.get("cues") or []))
        if why:
            parts.append(f"{code} (does not fit: {why})")
        else:
            fits.append(code)
    if fits:
        parts.insert(0, ", ".join(fits) + (" (fit" if len(fits) > 1 else " (fits")
                     + " the new transcript)")
    if (fixed or {}).get("cues"):
        why = misfit(fixed["cues"])
        parts.append(f"{language or 'the'} corrections ("
                     + (f"do not fit: {why})" if why else "fit)"))
    if parts:
        common.log("  Note: --transcript ovr: your own versions are dropped: " + ", ".join(parts)
                   + "; --json merge brings back the ones that fit.")


# --------------------------------------------------------------------------
# --json merge: a translation of one's own (an SRT file) into the saved data
# --------------------------------------------------------------------------

# "Title [ID].pl.own.srt", a translation of one's own, and "Title [ID].en.fixed.srt",
# the transcript with one's own corrections (the user, 25.11.2026): the words set
# them apart from the kinds of YouTube's subtitles in file names (author,
# auto-generated, translated)
OWN_SRT = re.compile(rf"\.({common.LANGUAGE_CODE_PATTERN})\.(own|fixed)\.srt$", re.IGNORECASE)
SRT_TIMING = re.compile(r"^\s*(\d+):(\d{2}):(\d{2})[,.](\d{3})\s*-->")


def srt_cues(path: Path) -> list[dict]:
    """The lines of an SRT file as transcript cues: [{start (s), text}], the
    text of a line on one line. Raises ValueError for what is not SRT or a
    line without text."""
    raw = path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    cues = []
    for block in re.split(r"\n\s*\n", raw.strip()):
        lines = block.split("\n")
        at = next((i for i, line in enumerate(lines[:2]) if SRT_TIMING.match(line)), None)
        if at is None:
            raise ValueError(f"{path.name} is not an SRT file (block {len(cues) + 1}: "
                             f"{lines[0][:40]!r})")
        h, m, sec, ms = map(int, SRT_TIMING.match(lines[at]).groups())
        text = " ".join(" ".join(lines[at + 1:]).split())
        if not text:
            raise ValueError(f"line {len(cues) + 1} of {path.name} has no text")
        cues.append({"start": round(h * 3600 + m * 60 + sec + ms / 1000, 3), "text": text})
    return cues


def check_own_cues(cues: list[dict], transcript: dict) -> None:
    """The translation must have the transcript's lines: as many, each from
    the same moment (so the file was made from the same captions); raises
    ValueError otherwise."""
    saved = transcript.get("cues") or []
    track = render.transcript_title(transcript, None)
    if len(cues) != len(saved):
        raise ValueError(f"{common.plural(len(cues), 'line')} in the file, {len(saved)} in the "
                         f"transcript ({track}): not made from the transcript's captions")
    for number, (cue, line) in enumerate(zip(cues, saved), 1):
        if round(cue["start"] * 1000) != round(float(line.get("start") or 0) * 1000):
            raise ValueError(f"line {number} starts at {transcripts.srt_time(round(cue['start'] * 1000))}, "
                             f"the transcript's at {transcripts.srt_time(round(float(line.get('start') or 0) * 1000))} "
                             f"({track}): not made from the transcript's captions")


def merge_fixed(path: Path, info: dict, data_path: Path, transcript: dict, language: str,
                same: bool, page_next: bool = False, outcome: dict | None = None) -> Path:
    """--json merge of "Title [ID].en.fixed.srt": the transcript's text with
    one's own corrections (the user, 25.11.2026: obvious mistakes of
    automatic captions), at its lines and times, so every translation still
    fits; kept beside YouTube's text ("fixed"), which stays in the data. The
    page shows it, with a note. The file merged before, unchanged: the data
    stay as they are (same_merge())."""
    if not same:
        raise ValueError(f"'{language}' is not the language of the transcript "
                         f"({render.transcript_title(transcript, None)}): corrections are in its "
                         f"language, "
                         f"'.{transcript.get('language')}.fixed.srt'; a translation of your own "
                         f"is '.{language}.own.srt'")
    cues = srt_cues(path)
    check_own_cues(cues, transcript)
    earlier = transcript.get("fixed") or {}
    if not same_merge(earlier, earlier, cues, path, outcome, "the corrections"):
        if earlier.get("date"):
            common.log(f"  Replaces the corrections added on {common.format_date(earlier['date'])}.")
        transcript["fixed"] = {"cues": cues, "file": path.name,
                               "date": dt.date.today().isoformat()}
        datafile.note_update(info, {}, ["own corrections of the transcript"])
        common.write_atomically(data_path, datafile.data_text(info))
        common.log(f"Updated metadata: {data_path} (own corrections of the transcript, "
                   f"{common.plural(len(cues), 'line')})")
    page = common.existing_page(data_path.parent, info.get("id"))
    if not page_next and not render.page_shows(page, data_path):
        folder = folder_option(data_path.parent)
        common.log(f"  The page is unchanged; to show it: yt2html \"{data_path.name}\"{folder}"
                   f"{again_as_it_is(page)}")
    return data_path


def same_merge(entry: dict | None, record: dict | None, cues: list[dict], path: Path,
               outcome: dict | None, what: str) -> bool:
    """Whether --json merge is given a file merged before and not changed
    since (`entry`: what the data have, `record`: its file and date): the
    same lines from a file of the same name. The data then stay as they are,
    their date and their history too (the user, 30.12.2026: "*.own.srt"
    merges all the files of a video each time); said in the console and
    noted in `outcome` for the summary."""
    if not entry or entry.get("cues") != cues or (record or {}).get("file") != path.name:
        return False
    day = (record or {}).get("date")
    common.log(f"  The same as {what}" + (f" added on {common.format_date(day)}" if day else "")
               + "; the saved data stay as they are.")
    if outcome is not None:
        outcome["unchanged"] = True
    return True


def merge_own_translation(source: str, args: argparse.Namespace,
                          outcome: dict | None = None) -> Path | None:
    """--json merge: a translation of one's own, "Title [ID].CODE.own.srt",
    into the saved data next to it (the ".info.json" file with the same id),
    as one's own translation into CODE ("own", beside YouTube's in that
    language, which stays: the user, 25.11.2026); the page is made after it
    only with --transcript (archive()), else --json use shows it. Nothing is asked of YouTube. It replaces an earlier
    one of one's own. Raises ValueError, with nothing saved, when the file
    does not fit the data."""
    path = Path(source)
    if not path.is_file():
        raise ValueError(f"no file matches {source}" if has_wildcards(source)
                         else f"no such file: {source}")
    named = OWN_SRT.search(path.name)
    if not named:
        raise ValueError(f"{path.name}: the name ends with '.CODE.own.srt' (a translation of "
                         "your own, e.g. 'Title [ID].pl.own.srt') or '.CODE.fixed.srt' (the "
                         "transcript with your corrections, e.g. 'Title [ID].en.fixed.srt')")
    fix = named.group(2).lower() == "fixed"
    language = videofile.standard_code(named.group(1))
    if not videofile.recognised_code(language, set()):
        raise ValueError(f"{path.name}: '{named.group(1)}' is not a language code "
                         "(e.g. pl, en, pt-BR)")
    video_id = common.id_in_name(path.name, playlists=False)
    if not video_id:
        raise ValueError(f"{path.name}: no [VIDEO_ID] in the name")
    data_path = common.file_with_id(path.parent, video_id, (".info.json",), "saved data files")
    if not data_path:
        raise ValueError(f"no saved data for {video_id} next to the file "
                         f"(looked for *[{video_id}]*.info.json in {path.parent})")
    common.log(f"Merging {path.name} into {data_path}")
    info = datafile.read_saved(data_path)
    transcript = info.get(common.TRANSCRIPT_KEY)
    if not transcript:
        raise ValueError("the saved data have no transcript to translate (download it "
                         "with --json add --transcript first)")
    same = transcripts.base_language(language) == transcripts.base_language(transcript.get("language"))
    if fix:
        return merge_fixed(path, info, data_path, transcript, language, same,
                           bool(args.transcript), outcome)
    if same:
        raise ValueError(f"'{language}' is the language of the transcript itself "
                         f"({render.transcript_title(transcript, None)}); corrections to it go in "
                         f"'{OWN_SRT.sub('', path.name)}.{transcript.get('language')}.fixed.srt'")
    earlier = transcripts.own_of(transcript).get(language)
    cues = srt_cues(path)
    check_own_cues(cues, transcript)
    if not same_merge(earlier, (earlier or {}).get("own"), cues, path, outcome,
                      f"the own translation into '{language}'"):
        if earlier:
            common.log(f"  Replaces the own translation into '{language}' added on "
                       f"{common.format_date(earlier['own']['date'])}.")
        transcripts.set_own(transcript, language, {
            "language": language,
            "name": (info.get(common.TRANSLATIONS_KEY) or {}).get(language) or language,
            "cues": cues, "own": {"file": path.name, "date": dt.date.today().isoformat()}})
        datafile.note_update(info, {}, [f"own translation {language}"])
        common.write_atomically(data_path, datafile.data_text(info))
        common.log(f"Updated metadata: {data_path} (own translation into '{language}', "
                   f"{common.plural(len(cues), 'line')})")
    page = common.existing_page(data_path.parent, info.get("id"))
    if not args.transcript and not render.page_shows(page, data_path, f"{language}.own"):
        # the page as it is, with the translation (the user, 27.12.2026: a hint
        # does not take the page's sections away, as those of --json show)
        folder = "" if args.output_dir == common.DEFAULT_OUTPUT_DIR else f' -o "{args.output_dir}"'
        options = render.read_page_options(page)
        common.log(f"  The page is unchanged; to show the translation: yt2html \"{data_path.name}\""
                   f"{folder}{kept_page(options, f'dual:{language}', load=True)}")
    return data_path


def merged_later(source: str, sources: list[str]) -> bool:
    """Whether another SRT file of the same video comes after this one among
    the --json merge sources (its page is then made after that one)."""
    video_id = common.id_in_name(Path(source).name, playlists=False)
    later = sources[sources.index(source) + 1:] if source in sources else []
    return any(common.id_in_name(Path(other).name, playlists=False) == video_id for other in later)


def data_page_args(args: argparse.Namespace) -> argparse.Namespace:
    """The options of --json merge as those of --json use, for the page made
    from the merged data when --transcript is given."""
    use = argparse.Namespace(**vars(args))
    use.json, use.merge_json, use.load_page = "use", False, True
    return use


KEPT_MISSING = "no existing page to take --page and --transcript from"


def kept_args(args: argparse.Namespace, page: Path | None) -> argparse.Namespace:
    """--json use:kept and refresh:kept: the options of the run, with the --page and
    --transcript the existing `page` was made with (its OPTIONS_TAG), so the
    page is made again as it was. No SRT files are written (files next to
    the page, not part of it; the user, 28.12.2026: transcript_srt stays
    off), but srt stays among the page's options and in its Command row, so
    a later command made from them still asks for the files (the user,
    30.12.2026). An empty --page there: the defaults of this version.
    ValueError without the page or its options."""
    options = render.read_page_options(page)
    if options is None:
        raise ValueError(KEPT_MISSING)
    kept = argparse.Namespace(**vars(args))
    kept.page = page_spec(options["page"]) if options.get("page") else None
    apply_page_spec(kept)
    spec = transcript_spec(options["transcript"]) if options.get("transcript") else []
    kept.transcript = [entry for entry in spec if entry != ("ovr", None)]
    return kept


PLAYLIST_ERROR = "this URL leads to a playlist or channel, not a single video"
CHANNEL_ERROR = ("this is a channel URL; only videos and playlists are supported "
                 "(open the channel's playlist and use its URL)")


def archive(source: str, args: argparse.Namespace, playlist: dict | None = None,
            outcome: dict | None = None) -> Path | None:
    """Make the page for one URL (or one .info.json file).

    Returns the page's path, or None if the video already has a page in the
    output folder and --page ovr was not given (with --json use the page is
    always made again; with --json add and --json refresh too when there
    are saved data, which get what the options need and they lack, and are
    saved back). Everything that can fail for a reason the user should know
    (playlist URL, missing translation) is checked before anything is
    written. `outcome` (for --video) gets the page's path ("target"), and for
    a page made now also its data ("info") and "rebuild": a function that
    saves the data (with --json add) and the page again from it, with the
    images already downloaded.
    """
    if getattr(args, "merge_json", False):
        merged = merge_own_translation(source, args, outcome)
        if not args.transcript or merged_later(source, args.sources):
            return merged
        # with --transcript, the page from the merged data, as --json use makes it,
        # once for a video: after the last of its files in the command
        return archive(str(merged), data_page_args(args), playlist, outcome)
    outcome = {} if outcome is None else outcome
    output_dir = Path(args.output_dir)
    adding = args.update_json or args.refresh_json     # to saved data, if there are any
    skip_existing = not (args.overwrite or args.load_page or adding)

    if skip_existing:
        # Checked before fetching, from the id in the URL: no request needed.
        found = common.existing_page(output_dir, common.video_id_from_url(source))
        if found:
            common.log(f"Skipped (page exists): {found}" + datafile.skipped_srt_hint(args))
            outcome["target"], outcome["id"] = found, common.video_id_from_url(source)
            return None

    if not args.load_page and common.is_channel_url(source):
        raise ValueError(CHANNEL_ERROR)
    add_json = args.add_json
    data_path = (saved_data_path(source, output_dir) if args.load_page else
                 update_data_path(source, output_dir) if adding else None)
    updating = adding and data_path is not None
    read_mark = None   # the mark of the saved data read (data_mark())
    if data_path:
        common.log(f"Reading {data_path}")
        info = datafile.read_saved(data_path)
        read_mark = render.data_mark(data_path.read_bytes())
        if getattr(args, "page_kept", False):
            args = kept_args(args, common.existing_page(output_dir, info.get("id")))
    else:
        if adding:
            found = common.existing_page(output_dir, common.video_id_from_url(source))
            if found:
                common.log(f"Skipped (page exists, no saved data to add to): {found}. Use "
                           "--page ovr --json add to download everything again with the data.")
                outcome["target"] = found
                return None
            if getattr(args, "page_kept", False):   # (refresh:kept) nothing to keep
                raise ValueError(KEPT_MISSING)
            common.log(f"No saved data for {source}: downloading everything.")
            add_json = True
        fetching.taking(args, common.video_id_from_url(source) or source)
        common.log(f"Fetching {source}")
        info = fetch_info(source, args)
        info[common.PLAYLIST_KEY] = playlist

    if info.get("_type") in ("playlist", "multi_video"):
        raise ValueError(PLAYLIST_ERROR)
    record = outcome.setdefault("record", {})   # this run's entry in UPDATES_KEY
    if updating and args.olang and info.get(common.OLANG_KEY) != args.olang:
        # --olang with saved data: recorded; a transcript in another language stays
        # unless --transcript ovr downloads it again (then in the language set)
        info[common.OLANG_KEY] = args.olang
        datafile.note_update(info, record, [f"original language {args.olang}"])
        saved = (info.get(common.TRANSCRIPT_KEY) or {}).get("language")
        if saved and transcripts.base_language(saved) != transcripts.base_language(args.olang) \
                and not args.transcript_ovr:
            common.log(f"  Warning: the saved transcript is in '{saved}', not in '{args.olang}' "
                       f"(--olang); --transcript ovr downloads it again in '{args.olang}'.")
    if updating:
        fresh = started = None
        gone = False
        if args.refresh_json:
            fetching.taking(args, info.get("id"))
            common.log(f"Fetching {source} (to refresh the saved data)")
            started = time.monotonic()
            try:
                # the transcript as the data have it; what it lacks comes below;
                # refresh:kept: the top of the page only, no comments (the user, 29.12.2026)
                fresh = fetch_info(f"{common.YOUTUBE}/watch?v={info.get('id')}",
                                   argparse.Namespace(**{**vars(args), "transcript": [],
                                                         **({"no_comments": True}
                                                            if args.page_kept else {})}))
            except fetching.VideoUnavailable as refusal:
                if not refusal.gone:   # may not last: nothing is marked, nothing saved
                    raise
                # recorded; the page is made again from the data, nothing else changes
                gone = True
                info[common.UNAVAILABLE_KEY] = {"status": refusal.status, "reason": refusal.reason}
                datafile.note_update(info, record, unavailable=True)
                common.log(f"No longer on YouTube: {refusal.reason} (recorded)")
            else:
                info.pop(common.UNAVAILABLE_KEY, None)
                datafile.note_update(info, record, refreshed=True, comments=datafile.refresh_saved(info, fresh))
                if (args.page is None or args.page["comments"] is None) \
                        and datafile.comment_status(fresh) == "limited":
                    common.log(f"  Comments refreshed up to the default limit of "
                               f"{common.DEFAULT_COMMENTS:,}; --page comments:all refreshes all "
                               f"of them.")
        whole, targets = ((False, []) if gone or args.page_kept   # (refresh:kept: as it is)
                          else datafile.missing_for_update(info, args))
        if whole or targets:
            fetching.taking(args, info.get("id"))
            datafile.note_update(info, record, update_transcript(info, args, whole, targets, fresh,
                                                                 started))
    for note in transcripts.resolve_versions(args.transcript, info.get(common.TRANSCRIPT_KEY))[1]:
        common.log(f"  Transcript: {note}.")
    for hint in transcripts.tracks_hints(args.transcript, info.get(common.TRANSCRIPT_KEY)):
        common.log(f"  Note: {hint}")
    # --json add with nothing missing in the data: a page that is there stays
    # as it is (with --video, unless files are added: then it is made again)
    idle = updating and not args.refresh_json and not (whole or targets) and not record
    # what was asked for did not come (a translation refused again, with its
    # note as it was): the data as they were read, so the page stays too (the
    # user, 11.12.2026; --json refresh always records its run, so never)
    same = updating and not idle and render.data_mark(datafile.data_text(info)) == read_mark
    idle = idle or same
    nothing = "Nothing new for the saved data" if same else "Nothing missing in the saved data"

    saved = info.get(common.TRANSCRIPT_KEY) or {}
    missing = transcripts.transcript_gaps(info)
    for written, source in (transcripts.resolve_versions(args.transcript, saved)[2]
                            if args.load_page and saved else []):
        # not there and never noted: the page is made without it, and says so
        # (review B10/D3, the user's decision of 07.12.2026)
        if not render.why_missing(missing, source or ""):
            common.log(f"  Note: no {written} in the saved data; the page is made without it.")

    # An existing page (possibly renamed by the user) keeps its name when it
    # is made again; otherwise the name follows yt-dlp's video file name.
    found = common.existing_page(output_dir, info.get("id"))
    if found and (skip_existing or (adding and not updating)):
        # The URL did not show the id (unusual form), the fetched data does.
        common.log(f"Skipped (page exists): {found}" + (datafile.skipped_srt_hint(args) if skip_existing
                                                        else ""))
        outcome["target"], outcome["id"] = found, info.get("id")
        return None
    if idle and found and getattr(args, "transcript_srt", False) and any(
            not common.file_by_suffix(output_dir, info.get("id"), transcripts.sub_suffix(code, kind), "subtitle files")
            for code, kind, _ in transcripts.srt_tracks(info, args.transcript)):
        idle = False   # an SRT file is missing: the page and its files are made again
    deferred = bool(idle and found)
    if deferred and args.video is None:
        # (the options of this command: --json use alone would leave them out;
        # the user, 30.12.2026)
        again = (f"yt2html {common.command_source(info.get('id') or '')}{folder_option(output_dir)}"
                 f" --json use" + kept_page({"page": render.format_page_spec(args.page), "transcript":
                                             render.format_transcript_spec(args.transcript or [])}))
        common.log(f"{nothing}; the page stays as it is: {found} "
                   f"(to make it again with these options: {again})")
        if not render.made_from(found, read_mark):
            common.log(render.PAGE_BEHIND_NOTE)
        outcome["target"] = found
        return None
    output_dir.mkdir(parents=True, exist_ok=True)
    target = found or videofile.output_path(info, output_dir)
    if args.video is not None:
        # what the saved data read now say about the files next to the page:
        # --video keeps what still holds (without --json, or with --page ovr,
        # saved data are not read: the files are only found next to the page)
        outcome["previous"] = (info.get(common.VIDEO_KEY) or {}) if data_path else {}
    # --page ovr --json add: the fresh data replace the saved ones, in their file
    replaced = (common.file_with_id(output_dir, info.get("id"), (".info.json",), "saved data files")
                if add_json and args.overwrite else None)

    if replaced:
        common.log(replaced_data_note(replaced, info, args.video is not None))
        old = readable_saved(replaced)
        if old is not None:
            carry_history(old, info)
    if not deferred and found and not args.load_page and not fetching.connected():
        raise fetching.NoConnection("the connection was lost before the page was made again")

    def shown(note: bool = False) -> dict:
        """What the page shows: from saved data, the comments narrowed by
        --page comments:no or comments:N and the cards left out with
        cards:no (the data keep all of them)."""
        if not data_path:
            return info
        view = dict(info)
        datafile.narrow_saved_comments(view, args, note)
        if args.no_cards:
            view.pop(common.CARDS_KEY, None)
        return view

    images = {}

    def without_avatars() -> bool:
        return page_without_avatars(shown(), args.no_avatars)

    def fetch_page_images() -> None:
        """The images the page embeds, once (not at all for a page left as it
        is). What the existing page has comes from it, without asking (review
        A5; the user, 25.11.2026: no needless requests, no placeholders for
        images once downloaded): the thumbnail and the cover unless --page
        ovr or --json refresh asks for them anew (their address stays when
        the channel changes the picture; a note says when it did), the other images by their address
        unless --page ovr (fetch_images()). What does not come is taken from
        it too."""
        if images:
            return
        kept = render.images_of_page(found)
        anew = args.overwrite or args.refresh_json
        thumbnail = None if anew else kept.get("thumbnail")
        cover = None if anew else kept.get("cover")
        if thumbnail and cover:
            common.log("Thumbnail and cover from the existing page.")
        else:
            common.log("Downloading thumbnail and cover...")
            thumbnail = thumbnail or fetching.fetch_thumbnail(info)
            cover = cover or fetching.fetch_image(fetching.cover_url(info))
            if not thumbnail:
                thumbnail = kept.get("thumbnail")
                common.log("  Thumbnail could not be downloaded" +
                           ("; kept from the existing page." if thumbnail else "."))
            if not cover:
                cover = kept.get("cover")
                common.log("  Cover could not be downloaded" +
                           ("; kept from the existing page." if cover else "."))
            # another picture under the same address (the user's choice 20.12.2026,
            # variant 3: say so; the one before is not kept, variant 4 maybe later)
            changed = [name for name, new in (("thumbnail", thumbnail), ("cover", cover))
                       if kept.get(name) and new != kept[name]]
            if changed:
                both = len(changed) == 2
                common.log(f"  {' and '.join(changed).capitalize()} changed on YouTube since the "
                           f"existing page; the page shows the new {'ones' if both else 'one'} "
                           f"(the {'ones' if both else 'one'} before {'are' if both else 'is'} "
                           f"not kept).")
        keyed, reuse = kept.get("keyed"), not args.overwrite
        view = shown(note=True)
        if args.no_avatars is None and without_avatars() and keyed:
            had = {fetching.image_key(url) for url in fetching.comment_avatar_urls(view)} & set(keyed)
            if had:
                common.log(f"  Note: the page has {common.plural(len(view.get('comments') or []), 'comment')}, "
                           f"more than {common.AVATARS_UP_TO}, so by default it is made without the "
                           f"comment avatars the existing page had; --page avatars:yes keeps them.")
        images.update(
            thumbnail=thumbnail, cover=cover,
            avatars=fetching.fetch_images(fetching.avatar_urls(view, comments=not without_avatars()),
                                          "avatar", resize=fetching.resize_avatar_url, kept=keyed, reuse=reuse),
            extra=fetching.fetch_images(fetching.extra_image_urls(shown()), "image (people, podcast, cards)",
                                        kept=keyed, reuse=reuse))
        # the channel avatar at full size: among the other images (not counted there)
        full = {fetching.full_avatar_url(url) for url in fetching.channel_avatar_urls(info)} - {None}
        images["extra"].update(fetching.fetch_images(full, "full-size channel avatar",
                                                     kept=keyed, reuse=reuse))

    try:
        archived = dt.date.fromisoformat(info.get(common.ARCHIVED_KEY) or "")
    except ValueError:
        archived = dt.date.today()  # older JSON files without the date
    if args.overwrite and args.video is None and not info.get(common.VIDEO_KEY) \
            and not common.files_with_id(output_dir, info.get("id"), (".info.json",)):
        render.note_undescribed_files(output_dir, info.get("id"))

    def page_html(mark: str | None) -> str:
        """The page, with its images (downloaded here) and the mark of the
        saved data it is made from."""
        fetch_page_images()
        video_files = videofile.video_files_for(info, output_dir)
        video_size = (output_dir / video_files[0]).stat().st_size if video_files else None
        audio_files = videofile.audio_files_for(info, output_dir)
        page = render.render_page(shown(), images["thumbnail"], images["avatars"], archived,
                                  cover=images["cover"],
                                  show_snapshot=not args.no_snapshot,
                                  theme=args.theme,
                                  transcript_spec=args.transcript,
                                  extra_images=images["extra"],
                                  no_avatars=without_avatars(), from_json=bool(data_path),
                                  video_files=video_files, video_size=video_size,
                                  audio_files=audio_files, data=mark,
                                  image_notes=render.page_image_notes(found), srt_folder=output_dir,
                                  page_options_text=render.format_page_spec(args.page),
                                  srt_written=(("srt", None) not in (args.transcript or [])
                                               or bool(getattr(args, "transcript_srt", False))))
        return page

    def save(verb: str) -> None:
        """The page made first, with everything it downloads; only then the
        data (with --json add or refresh) and at once the page, so an
        interrupted run or a lost connection leaves both as they were (review
        B1: the images were downloaded between the two)."""
        content, mark = None, read_mark   # --json use: the data read; else none
        if add_json or updating:
            content = datafile.data_text(info)
            mark = render.data_mark(content)
        page = page_html(mark)
        if content is not None:
            # adding to saved data: back into the file read, whatever its name
            json_path = data_path if updating else replaced or target.with_suffix(".info.json")
            common.write_atomically(json_path, content)
            common.log(f"{verb} metadata: {json_path}")
        common.write_atomically(target, page)
        if getattr(args, "transcript_srt", False):
            transcripts.write_srt_files(info, args.transcript, target)

    def rebuild() -> None:
        save("Updated")
        common.log(f"Updated page: {target}")

    if deferred:
        # --video may add files; the page and the data follow only then
        common.log(f"{nothing}; the page stays as it is unless --video adds files: {found}")
        if not render.made_from(found, read_mark):
            common.log(render.PAGE_BEHIND_NOTE)
        outcome.update(target=target, deferred=info, rebuild=rebuild, updating=True)
        return None
    save("Updated" if updating else "Saved")
    size_kb = target.stat().st_size / 1024
    common.log(f"{'Replaced' if found else 'Saved'} page: {target} ({size_kb:,.0f} KB, "
               f"{len(shown().get('comments') or [])} comments)")
    if transcripts.original_uncertain(info):
        common.log(render.uncertain_warning(info))
    outcome.update(target=target, info=info, rebuild=rebuild, updating=updating)
    if (not data_path or args.refresh_json) and datafile.comments_interrupted(info):
        common.log("  Comments were interrupted (Ctrl+C): the page has those fetched so far "
                   "and counts as finished; " + (
                       "use --json refresh again for this video to get the rest (--page ovr "
                       "would replace the saved comments)." if data_path else
                       "use --page ovr for this video to fetch them again."))
        raise datafile.CommentsInterrupted
    return target


# --------------------------------------------------------------------------
# The history of replaced data, the options of the command, the run
# --------------------------------------------------------------------------

def readable_saved(path: Path) -> dict | None:
    """Saved data in today's form (read_saved()), None when they cannot be read."""
    try:
        info = datafile.read_saved(path)
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) else None


def replaced_data_note(path: Path, fresh: dict, video: bool = False) -> str:
    """--page ovr --json add: the saved data at `path` are replaced by fresh
    ones; what only they had is lost and named (review A8; the user,
    27.11.2026), part by part in the order of ELEMENTS: the transcript or what
    the fresh one lacks, the comments and their history, the info cards, the
    record of the files still there (of a file deleted: nothing, the user's
    own decision), the notes of what did not come that this run does not ask
    for again (`video`: --video is given, so its own notes are made anew).
    The history of the changes on YouTube is not lost: carry_history()."""
    old = readable_saved(path)
    if old is None:
        return f"Replacing saved data that could not be read: {path}"
    lost = []
    transcript = old.get(common.TRANSCRIPT_KEY) or {}
    now = fresh.get(common.TRANSCRIPT_KEY) or {}
    if transcript and not now:
        lost += datafile.transcript_parts(transcript)
    elif transcript:
        own = sorted(transcripts.own_of(transcript))
        if own:
            lost.append(f"own translation{'s' if len(own) > 1 else ''} {', '.join(own)}")
        if (transcript.get("fixed") or {}).get("cues"):
            lost.append("own corrections of the transcript")
        youtube = sorted(set(transcripts.translations_of(transcript)) - set(transcripts.translations_of(now)))
        if youtube:
            lost.append(f"YouTube's translation{'s' if len(youtube) > 1 else ''} into "
                        f"{', '.join(youtube)}")
        tracks = sorted(set(transcript.get("tracks") or {}) - set(now.get("tracks") or {}))
        if tracks:
            lost.append(f"subtitles {', '.join(tracks)}")
    comments = old.get("comments") if isinstance(old.get("comments"), list) else []
    if comments and not isinstance(fresh.get("comments"), list):
        lost.append(common.plural(len(comments), "comment"))
    elif comments:
        gone = sum(1 for c in comments if c.get(common.MISSING_SINCE_KEY))
        if gone:
            lost.append(f"{common.plural(gone, 'comment')} no longer on YouTube")
        archived = old.get(common.ARCHIVED_KEY) or ""
        told = sum(1 for c in comments if not c.get(common.MISSING_SINCE_KEY) and (
            any(c.get(key) for key in (common.EDITS_KEY, common.MISSING_HISTORY_KEY))
            # added by a refresh, or an earlier, more exact time
            or (datafile.first_time(c).get("date") or archived) > archived
            or datafile.first_time(c).get("text", "") != (c.get("_time_text") or "")))
        if told:
            lost.append(f"the history of {common.plural(told, 'comment')}")
    if old.get(common.COMMENTS_CLOSED_KEY):
        lost.append("when the comments were turned off")
    if old.get(common.CARDS_KEY) and common.CARDS_KEY not in fresh:
        lost.append(common.plural(len(old[common.CARDS_KEY]), "info card"))
    folder, ident = path.parent, old.get("id") or fresh.get("id")
    record = old.get(common.VIDEO_KEY) or {}
    files = []
    if record.get("video") and videofile.video_files(folder, ident):
        image = record["video"]
        what = " ".join(str(v) for v in (image.get("quality"), image.get("codec")) if v)
        files.append("the video file" + (f" ({what})" if what else ""))
    tracks = [track["audio"] + (f" ({track['role']})" if track.get("role") else "")
              for track in record.get("extra_audio") or []
              if common.file_by_suffix(folder, ident, videofile.audio_suffix((track["audio"], track.get("role"))),
                                       "audio files")]
    if tracks:
        files.append(f"extra audio {', '.join(tracks)}")
    if files:
        lost.append("the record of " + " and of ".join(files))
    again = set(fresh.get(common.NOT_SAVED_KEY) or {})
    notes = sorted(key for key in old.get(common.NOT_SAVED_KEY) or {} if key not in again
                   and not (video and key.partition(" ")[0] in (common.VIDEO_GAP, "audio")))
    if notes:
        lost.append(f"the notes of what did not come: {', '.join(notes)}")
    try:
        since = f" from {common.format_date(old.get(common.ARCHIVED_KEY))}" if old.get(common.ARCHIVED_KEY) else ""
    except ValueError:
        since = ""
    return (f"Replacing the saved data{since}: {path}"
            + (f" (lost: {'; '.join(lost)})" if lost else ""))


def carry_history(old: dict, fresh: dict) -> None:
    """--page ovr --json add (the user, 27.11.2026): the history of the
    changes on YouTube goes into the fresh data, which YouTube cannot give
    again: the runs (UPDATES_KEY), with this one as the copy made again
    ("replaced": the day of the copy before), and the earlier titles and
    descriptions and timestamp lists (PREVIOUS_KEY), with the saved ones when
    the fresh differ."""
    now = dt.datetime.now()
    today = now.date().isoformat()
    previous = list(old.get(common.PREVIOUS_KEY) or [])
    for key in ("title", "description"):
        if old.get(key) is not None and fresh.get(key) is not None and old[key] != fresh[key]:
            previous.append({"until": today, key: old[key]})
    fetching.keep_earlier_markers(old, fresh.get(common.MARKERS_KEY), previous)
    if previous:
        fresh[common.PREVIOUS_KEY] = previous
    fresh[common.UPDATES_KEY] = list(old.get(common.UPDATES_KEY) or []) + [{
        "date": today, "time": now.strftime("%H:%M"), "yt2html": yt2html.__version__, "added": [],
        "replaced": old.get(common.ARCHIVED_KEY) or today}]


PAGE_SWITCHES = ("snap", "cards", "avatars")


def page_spec(value: str) -> dict:
    """Parse --page: "" (the option alone: the defaults) or comma-separated
    parameters: "ovr" (make the page again even if the video has one,
    everything from YouTube; a page made only from the saved data is --json
    use: --json keep until 0.15.2, --page load until 0.16.10),
    "comments:no|0|N|all" (no comments asked for; asked, none taken; at most
    N, replies counted; all), "snap:yes|no", "cards:yes|no", "avatars:yes|no",
    "theme:auto|light|dark"; any case of letters. Each parameter once.
    Raises ArgumentTypeError (before anything is fetched), also for an
    address taken as parameters ("--page URL")."""
    spec = {"ovr": False, "comments": None, "snap": True, "cards": True, "avatars": True,
            "theme": "auto", "given": set()}
    if not value.strip():
        return spec
    for item in (part.strip() for part in value.split(",")):
        if not item:
            raise argparse.ArgumentTypeError(f"empty item in '{value}' (check the commas)")
        key, colon, setting = (part.strip().lower() for part in item.partition(":"))
        name = key
        if name in spec["given"]:
            raise argparse.ArgumentTypeError(f"'{name}' is given more than once")
        if key == "ovr" and not colon:
            spec[key] = True
        elif key == "comments" and colon:
            if setting in ("no", "all"):
                spec["comments"] = setting
            elif setting.isdigit():
                spec["comments"] = int(setting)
            else:
                raise argparse.ArgumentTypeError(
                    f"'{item}': comments is no, a number (0 too) or all, e.g. comments:200")
        elif key in PAGE_SWITCHES and colon:
            if setting not in ("yes", "no"):
                raise argparse.ArgumentTypeError(f"'{item}': {key} is yes or no")
            spec[key] = setting == "yes"
        elif key == "theme" and colon:
            if setting not in render.THEMES:
                raise argparse.ArgumentTypeError(f"'{item}': theme is auto, light or dark")
            spec["theme"] = setting
        else:
            raise argparse.ArgumentTypeError(
                f"'{item}' is not a parameter (use ovr, comments:N, snap:no, cards:no, "
                f"avatars:no or theme:dark); the video's address goes before --page")
        spec["given"].add(name)
    return spec


ONCE_GIVEN = "_given_once"   # the options Once has seen in this command


class Once(argparse.Action):
    """An option that may be given only once: a second --page would silently
    replace the first (argparse keeps the last), so it is an error; all
    parameters go in one comma-separated value. What was given is kept apart
    (ONCE_GIVEN, removed after parsing), not read from the value: an option
    with a default (--transcript [], -o the current folder) counts too."""
    def __call__(self, parser, namespace, values, option_string=None):
        given = namespace.__dict__.setdefault(ONCE_GIVEN, set())
        if self.dest in given:
            parser.error(f"{option_string} is given more than once"
                         + ("; put all its parameters in one, comma-separated"
                            if self.dest in ("page", "transcript", "video") else ""))
        given.add(self.dest)
        setattr(namespace, self.dest, values)


JSON_PARAMETERS = ("add", "refresh", "merge", "use", "show")
# --json use:SOURCE and refresh:SOURCE, where the page's --page and
# --transcript come from: the command (given, the default) or the existing
# page (kept: the page keeps what it has, the mode brings only its own; the
# user, 28.12 and 29.12.2026)
PAGE_SOURCES = ("given", "kept")
KEPT_MODES = ("use", "refresh")

DEFAULT_TAKE = 100   # videos that ask YouTube, at most, in one run (--take)


def take_value(value: str) -> int | str:
    """--take N|all: a whole number, 1 or more, or "all" (any case). 0 and
    no are errors: in comments: "no" means none, and a run that takes no
    video would do nothing."""
    text = value.strip().lower()
    if text == "all":
        return text
    if not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError(
            f"'{value}': --take is how many videos a run takes from YouTube, 1 or more, "
            f"or all")
    return int(text)


def take_note(args: argparse.Namespace, left: int) -> str:
    """The run's end when --take left videos: how far it got, and how to go on."""
    taken = len(args.taken)
    total = taken + left
    text = (f"--take {args.take_limit}: {taken} of {total} videos that need YouTube were "
            f"taken; ")
    if args.overwrite or args.refresh_json:
        every = "--page ovr" if args.overwrite else "--json refresh"
        return text + (f"{every} asks YouTube for every video, so the same command would "
                       f"take the same ones again: give --take {total} or --take all.")
    return text + "run the same command again for the next ones."


def json_parameter(value: str) -> str:
    """--json: one of JSON_PARAMETERS, any case; show with a level after a
    colon (show:brief, show:standard, show:full; SHOW_LEVELS), use and refresh
    with where --page and --transcript come from (use:given, use:kept,
    refresh:given, refresh:kept; PAGE_SOURCES)."""
    text = value.strip().lower()
    name, colon, level = text.partition(":")
    if colon and name == "show":
        if level.strip() not in SHOW_LEVELS:
            raise argparse.ArgumentTypeError(
                f"'{value}': show takes brief, standard (the default) or full after the colon")
        return f"show:{level.strip()}"
    if colon and name in KEPT_MODES:
        if level.strip() not in PAGE_SOURCES:
            raise argparse.ArgumentTypeError(
                f"'{value}': {name} takes given (the default) or kept after the colon")
        return f"{name}:{level.strip()}"
    if text not in JSON_PARAMETERS:
        raise argparse.ArgumentTypeError(
            f"'{value}' is not a parameter (use add, refresh, merge, use or show); the "
            f"video's address goes before --json")
    return text


def apply_json_parameter(args: argparse.Namespace) -> None:
    """What --json PARAMETER asks for, as the attributes the program reads.
    Each parameter says what happens to the saved data, and the page follows
    them (the user, 30.11.2026): add adds to them what the options ask for and
    they lack (add_json): to the saved ones where there are any (update_json),
    else a download that saves them (an addition to nothing), or with --page
    ovr a download that replaces them. use makes the page only from them, as
    they are, asking YouTube nothing (load_page; the user, 27.12.2026: back
    among the parameters of the data, as --json keep was until 0.15.2; --page
    load until 0.16.10); use:kept and refresh:kept with the --page and
    --transcript of the page it replaces (kept_args())."""
    mode, _, level = (args.json or "").partition(":")
    args.json = mode or None
    args.show_level = (level or "standard") if mode == "show" else "standard"
    args.page_kept = mode in KEPT_MODES and level == "kept"
    args.add_json = mode == "add"
    args.update_json = mode == "add" and not args.overwrite
    args.refresh_json, args.merge_json, args.show_json = (
        mode == "refresh", mode == "merge", mode == "show")
    args.load_page = mode == "use"


def apply_page_spec(args: argparse.Namespace) -> None:
    """The settings --page gives (args.page; None without the option), as
    the attributes the rest of the program reads: overwrite, no_comments,
    max_comments (an explicit limit, which also narrows saved comments),
    comment_limit (the download's: DEFAULT_COMMENTS when not given, None for
    all), no_snapshot, no_cards, no_avatars (None when not given: by the
    number of comments on each page, page_without_avatars()), theme."""
    spec = args.page if args.page is not None else page_spec("")
    comments = spec["comments"]
    args.overwrite = spec["ovr"]
    args.no_comments = comments == "no"
    args.max_comments = comments if isinstance(comments, int) else None
    args.comment_limit = (common.DEFAULT_COMMENTS if comments is None else
                          None if comments in ("all", "no") else comments)
    args.no_snapshot, args.no_cards = not spec["snap"], not spec["cards"]
    args.no_avatars = not spec["avatars"] if "avatars" in spec["given"] else None
    args.theme = spec["theme"]


def page_without_avatars(info: dict, no_avatars: bool | None) -> bool:
    """Whether the page leaves out the comment authors' avatars: as --page
    avatars: says, else when it shows more than AVATARS_UP_TO comments,
    replies counted (the user, 27.12.2026: from the page's own comments, so
    the same data always give the same page)."""
    if no_avatars is not None:
        return no_avatars
    return len(info.get("comments") or []) > common.AVATARS_UP_TO


TRANSCRIPT_VERSIONS = ("plain", "timed", "dual")


def transcript_spec(value: str) -> list[tuple[str, str | None]]:
    """Parse --transcript: "" (the option alone: plain) or comma-separated
    versions, each with a language code or without one (the original):
    "plain,timed:pl,dual:de"; dual also with two, "dual:de+pl" (any two
    versions side by side; the user, 08-09.12.2026); "srt" (an SRT file for
    each of them, next to the page), "toc" (a table of contents of the
    sections under each heading; the user, 16.12.2026) and "ovr" (the saved transcript
    downloaded again, with --json). Without the option there is no
    transcript ([], the parser's default).

    Returns the versions in the given order as (version, language) pairs, a
    pair as "de+pl"; srt, toc and ovr as ("srt", None) etc. Any case
    of letters ("Plain", "dual:PT-br"). Raises ArgumentTypeError (before
    anything is fetched) only for what the words show: unknown versions
    ("none" too: without the option there is no transcript), also an address
    taken as versions ("--transcript URL"), dual without a language code, a
    pair with an empty side, more than two or the same twice, two versions
    in plain or timed, and a version given twice in the same words. Whether
    the data have it, and whether a pair's lines match, is told by notes
    (resolve_versions())."""
    if not value.strip():
        return [("plain", None)]
    items = [item.strip().lower() for item in value.split(",")]
    if any(not item for item in items):
        raise argparse.ArgumentTypeError(f"empty item in '{value}' (check the commas)")

    def column(token: str, item: str, version: str) -> str:
        code, dot, kind = token.partition(".")
        check_code(code, item)
        if dot and kind not in transcripts.SOURCE_KINDS + ("fixed",):
            raise argparse.ArgumentTypeError(
                f"'{item}': the kind after the code is one of "
                f"{', '.join(transcripts.SOURCE_KINDS + ('fixed',))}, e.g. {version}:{code}.author")
        return videofile.standard_code(code) + (f".{kind}" if kind else "")

    spec = []
    for item in items:
        version, colon, language = item.partition(":")
        if item in transcripts.TRANSCRIPT_SWITCHES:
            entry = (item, None)
        elif version not in TRANSCRIPT_VERSIONS:
            raise argparse.ArgumentTypeError(
                f"'{item}' is not a parameter (use plain, timed, dual:CODE, dual:CODE+CODE, srt, "
                f"toc or ovr, a version with :CODE for a language); the video's address goes "
                f"before --transcript")
        elif version == "dual" and not language:
            raise argparse.ArgumentTypeError("'dual' needs a language code, e.g. dual:pl")
        elif colon and not language:
            raise argparse.ArgumentTypeError(f"'{item}': a language code goes after the colon")
        elif "+" in language:
            sides = language.split("+")
            if version != "dual":
                raise argparse.ArgumentTypeError(
                    f"'{item}': only dual shows two versions side by side, e.g. dual:de+pl")
            if any(not side for side in sides):
                raise argparse.ArgumentTypeError(f"'{item}': a version on each side of the +, "
                                                 f"e.g. dual:de+pl")
            if len(sides) > 2:
                raise argparse.ArgumentTypeError(f"'{item}': dual shows two versions, not "
                                                 f"{len(sides)}")
            sides = [column(side, item, version) for side in sides]
            if sides[0] == sides[1]:
                raise argparse.ArgumentTypeError(f"'{item}': the same version on both sides; "
                                                 f"timed:{sides[0]} shows it once")
            entry = (version, "+".join(sides))
        else:
            entry = (version, column(language, item, version) if language else None)
        if entry in spec:
            raise argparse.ArgumentTypeError(f"'{item}' is given more than once")
        spec.append(entry)
    if all(version in transcripts.TRANSCRIPT_SWITCHES for version, _ in spec):
        spec.insert(0, ("plain", None))   # "ovr", "srt" or "toc" alone: with the option alone
    return spec


def olang_code(value: str) -> str:
    """--olang: a language code, written the usual way."""
    check_code(value.strip(), value.strip())
    return videofile.standard_code(value.strip())


def check_code(code: str, item: str) -> None:
    """A language code in a parameter must be one: written as a code and
    known to yt-dlp's ISO 639-1 table or of three letters ("jp" is not), so a
    mistyped language stops the run before anything is fetched. Whether the
    video has it is checked later."""
    if not common.LANGUAGE_CODE.fullmatch(code) or not videofile.recognised_code(code, set()):
        raise argparse.ArgumentTypeError(
            f"'{item}': '{code}' is not a language code (e.g. pl, en, pt-BR)")


VIDEO_QUALITY = re.compile(r"(\d+)p(\d+)?")


def video_spec(value: str) -> dict:
    """Parse --video: "" (the default), or comma-separated parameters: a
    quality as an upper limit ("720p": up to 720p at any frame rate;
    "720p30": up to 720p and 30 fps; at most 1080p), "ovr" (download the
    files that are there again) and extra audio tracks ("audio:pl",
    "audio:pl.auto-dubbed"), one item for each (the code is written the
    usual way); any case of letters; or "formats" alone (list the formats a
    download can take, download nothing, make no page: --video-formats until
    0.17.0, the user, 28.12.2026). Subtitles are not here: --transcript
    srt. Raises ArgumentTypeError (before anything is fetched), also for an
    address taken as parameters ("--video URL"), a code that is no language
    code, and a repeated item: the same one twice, or a language both alone
    and with a role: what was meant is not clear."""
    spec = {"height": None, "fps": None, "ovr": False, "audio": [], "formats": False,
            "text": value.strip().lower()}
    if not spec["text"]:
        return spec
    if spec["text"] == "formats":
        spec["formats"] = True
        return spec
    for item in (part.strip() for part in value.split(",")):
        if not item:
            raise argparse.ArgumentTypeError(f"empty item in '{value}' (check the commas)")
        quality = VIDEO_QUALITY.fullmatch(item.lower())
        kind, _, rest = item.partition(":")
        if kind.lower() == "audio" and rest:
            # audio:CODE or audio:CODE.ROLE (split at the first dot: codes have
            # none, roles may have a hyphen); checked against the video later
            code, _, role = rest.partition(".")
            if not common.LANGUAGE_CODE.fullmatch(code) or (role and not re.fullmatch(r"[a-z-]+", role.lower())):
                raise argparse.ArgumentTypeError(
                    f"'{item}': write audio:CODE or audio:CODE.ROLE, e.g. audio:pl or "
                    f"audio:pl.auto-dubbed")
            check_code(code, item)
            add_once(spec["audio"], (videofile.standard_code(code), role.lower() or None, item))
        elif item.lower() == "ovr":
            if spec["ovr"]:
                raise argparse.ArgumentTypeError("'ovr' is given more than once")
            spec["ovr"] = True
        elif quality and int(quality.group(1)) in videofile.QUALITY_LADDER:
            height, fps = int(quality.group(1)), quality.group(2)
            if height > videofile.DEFAULT_MAX_HEIGHT:
                raise argparse.ArgumentTypeError(
                    f"'{item}' is above {videofile.DEFAULT_MAX_HEIGHT}p; yt2html downloads up to "
                    f"{videofile.DEFAULT_MAX_HEIGHT}p")
            if spec["height"] is not None:
                raise argparse.ArgumentTypeError("give one quality only")
            if fps is not None and not 1 <= int(fps) <= 120:
                raise argparse.ArgumentTypeError(f"'{item}': no such frame rate")
            spec["height"], spec["fps"] = height, int(fps) if fps else None
        elif item.lower() == "formats":
            raise argparse.ArgumentTypeError("'formats' lists the formats and downloads "
                                             "nothing, so it goes alone: --video formats")
        else:
            raise argparse.ArgumentTypeError(
                f"'{item}' is not a parameter (use a quality such as 720p or 720p30, "
                f"audio:CODE, ovr or formats; subtitles: --transcript srt); the video's "
                f"address goes before --video")
    return spec


def add_once(items: list, new: tuple) -> None:
    """Add (code, role, text) to the audio: items, refusing the same one
    twice and a code both alone and with a role."""
    for code, sort, text in items:
        if code == new[0] and sort == new[1]:
            raise argparse.ArgumentTypeError(f"'{new[2]}' is given more than once")
        if code == new[0] and (sort is None or new[1] is None):
            raise argparse.ArgumentTypeError(
                f"'{text}' and '{new[2]}': give the language alone or with a role each "
                f"time, not both")
    items.append(new)


def with_scheme(text: str) -> str:
    """A YouTube address copied without "https://" (a "/" after the host:
    "YouTube.Rewind.2018.mp4" is a file name, review C3) gets it; anything
    else stays as it is. In the command and in a list file alike (review D5)."""
    if "://" not in text and text.lower().startswith(common.YOUTUBE_HOSTS) and "/" in text:
        return "https://" + text
    return text


def folder_option(folder: Path) -> str:
    """` -o "FOLDER"` for a command shown to the user, when the files are
    not in the current folder."""
    return "" if folder == Path(common.DEFAULT_OUTPUT_DIR) else f' -o "{folder}"'


def has_wildcards(text: str) -> bool:
    return "*" in text or "?" in text


def not_a_page(source: str) -> str | None:
    """Why an .html file that is there cannot be a video's page, for --json
    use, add, refresh and show (the user, 30.12.2026: "*.html" in a folder
    with an index): an index made by this program (its INDEX_TAG, whatever
    its name), or a name without a video's id (how pages, data and files are
    found). None for a page, and for anything that is not such a file."""
    path = Path(source)
    if "://" in source or path.suffix.lower() != ".html" or not path.is_file():
        return None
    if render.INDEX_TAG in render.read_page_metadata(path):
        return "an index, not a video's page"
    if not common.id_in_name(path.name, playlists=False):
        return "not a video's page: no [VIDEO_ID] in its name"
    return None


def expand_pattern(source: str) -> list[str]:
    """--json use paths with * or ?, expanded by the program (Windows shells
    pass them on as they are), sorted. Square brackets stay literal, since
    every page name ends with "[VIDEO_ID]". A pattern without matches is kept;
    saved_data_path() reports it."""
    if not has_wildcards(source):
        return [source]
    pattern = re.sub(r"[][]", lambda m: f"[{m.group(0)}]", source)
    return sorted(glob.glob(pattern)) or [source]


def saved_data_path(source: str, output_dir: Path) -> Path:
    """The .info.json file for a --json use source: an existing file; else a
    video id, or any file name with "[ID]" (a page, a video, saved data),
    looked up in the output folder as a ".info.json" file with "[ID]" in its
    name. Raises ValueError with what was looked for."""
    path = Path(source)
    if path.is_file() and path.name.lower().endswith(".json"):   # (else a name with the id)
        return path
    other = not_a_page(source)
    if other:
        raise ValueError(other)
    if "://" in source:   # an address: its video's id, as with --json add (review D6)
        video_id = common.video_id_from_url(source)
        if not video_id:
            raise ValueError(f"not the address of a YouTube video: {source}")
    elif has_wildcards(source):
        raise ValueError(f"no file matches {source}")
    else:
        video_id = (source if common.VIDEO_ID.fullmatch(source)
                    else common.id_in_name(source, playlists=False))
    if not video_id:
        raise ValueError(f"no such file: {source}")
    found = common.file_with_id(output_dir, video_id, (".info.json",), "saved data files")
    if not found:
        raise ValueError(f"no saved data for {video_id} in {output_dir} "
                         f"(looked for *[{video_id}]*.info.json)")
    return found


def update_source(source: str) -> str:
    """A --json add source: a saved data file stays a file (it may lie
    outside the output folder), any other name with an id becomes its URL."""
    if source.lower().endswith(".json") and Path(source).is_file():
        return source
    return common.source_from_page_name(source)


def same_folder(a: Path, b: Path) -> bool:
    """Whether two folders are the same one (relative or absolute, any case
    on Windows, "." and ".." resolved)."""
    try:
        return os.path.samefile(a, b)
    except OSError:   # one of them does not exist (yet)
        return (os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b)))


def placed_source(source: str, output_dir: str) -> str:
    """A source that names a file (not an address or an id) belongs to the
    output folder: a bare name is taken there; a path elsewhere is an error,
    so that a video's page, data and files never split between two folders.
    Raises ValueError with the -o that would fit."""
    if ("://" in source or common.video_id_from_url(source) or common.playlist_id_from_url(source)
            or common.is_channel_url(source)):
        return source
    path = Path(source)
    # ".\\Name" (Tab in PowerShell) and "./Name" are in the current folder,
    # a bare name in the output folder (review B9)
    if path.parent == Path(".") and not source.startswith(("./", ".\\")):
        return source if output_dir == common.DEFAULT_OUTPUT_DIR else str(Path(output_dir) / source)
    if not same_folder(path.parent, Path(output_dir)):
        raise ValueError(f"{source} is not in the output folder ({output_dir}); the pages, "
                         f"their data and files stay in one folder: add -o \"{path.parent}\" "
                         "or give the name only")
    return source


def data_file_key(source: str, output_dir: Path) -> str:
    """What a --json use or --json show source stands for, so that the files
    of one video given together (its page, data, video and SRT files, e.g.
    all of them by "*") count once (the user, 07.12.2026): the data file it
    leads to; without one, its video id (one FAILED for each video); else the
    source itself."""
    try:
        return str(saved_data_path(source, output_dir).resolve())
    except ValueError:
        video_id = (None if has_wildcards(source)
                    else common.video_id_from_url(source) if "://" in source
                    else source if common.VIDEO_ID.fullmatch(source)
                    else common.id_in_name(source, playlists=False))
        return f"[{video_id}]" if video_id else source


def collect_sources(args: argparse.Namespace) -> list[str]:
    """The sources given in the command, each video only once.

    Two URLs are the same video if they have the same video id (e.g.
    youtu.be/ID and watch?v=ID); anything else (playlist URLs) must match
    exactly. Files of --json use and --json show are the same if they lead
    to the same data (data_file_key()); SRT files of --json merge only if
    their names match. Raises ValueError if there is nothing to do.
    """
    files = args.load_page or args.merge_json or args.show_json   # file names as they are
    what = "file" if files else "URL"
    seen = set()
    args.sources = [placed_source(with_scheme(source), args.output_dir)
                    for source in args.sources]
    passed = []

    def pages(source: str) -> list[str]:
        """A pattern's files without the .html ones that are not a video's
        page (an index next to the pages: not_a_page()), each said once; a
        file named as it is fails for the same reason later."""
        found = expand_pattern(source)
        if not has_wildcards(source) or args.merge_json:
            return found
        for path in found:
            other = not_a_page(path)
            if other:
                common.log(f"Skipped ({other}): {path}")
                passed.append(path)
        return [path for path in found if path not in passed]

    if files:
        args.sources = [path for source in args.sources for path in pages(source)]
    else:
        adding = args.update_json or args.refresh_json
        args.sources = [update_source(path) if adding else common.source_from_page_name(path)
                        for source in args.sources
                        for path in (pages(source)
                                     if adding and "://" not in source else [source])]

    def new(source: str) -> bool:
        key = (source if args.merge_json   # (two SRT files of one video: both merged)
               else data_file_key(source, Path(args.output_dir)) if files
               else (common.source_video_id(source) or source))
        if key in seen:
            return False
        seen.add(key)
        return True

    sources = [source for source in args.sources if new(source)]
    if len(sources) < len(args.sources):
        common.log(f"Ignored {common.plural(len(args.sources) - len(sources), 'duplicate ' + what)} "
                   f"given on the command line.")
    if not sources and passed:
        raise ValueError("nothing to do: none of the files given is a video's page")
    if not sources:   # (merge and --video formats do not take --index: review D7)
        raise ValueError('give the SRT files to merge, e.g. "Title [ID].pl.own.srt"'
                         if args.merge_json else "give at least one URL or video id"
                         if args.video_formats else
                         "give at least one URL, or a list file with --index FILE")
    return sources


# Options --index-only refuses: they download or shape the video pages,
# and it only makes the index from what is in the folder.
INDEX_ONLY_REFUSES = (("--video", "video"), ("--transcript", "transcript"),
                      ("--json", "json"), ("--page", "page"), ("--olang", "olang"),
                      ("--take", "take"))


def channel_values(values: list[str], parser: argparse.ArgumentParser) -> None:
    """--channel's three values, before anything else is said about them: an
    option among them (argparse takes "--take" as a value when a word went
    missing) or a list's name and a period where the channel and the list's
    name should be mean that the channel is missing; in PowerShell, @name
    unquoted is a variable and disappears (the user, 01.12.2026)."""
    from yt2html import index   # (here: that module imports this one)

    def fits(check, text):
        try:
            check(text)
            return True
        except index.ListFileError:
            return False
    if any(value.startswith("-") for value in values) or (
            not fits(index.channel_videos_url, values[0])
            and fits(index.channel_choice, values[1])):
        parser.error(f"--channel takes three values: the channel, the list file and the "
                     f"period (here: {' '.join(values)}); in PowerShell put @name in quotes "
                     f"('@name'), or give the channel's address")


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="yt2html",
        description="Save a YouTube video page (metadata, description, chapters, "
                    "transcript, comments) as a single offline HTML file.",
    )
    parser.add_argument("--version", action="version",
                        version=f"%(prog)s {yt2html.__version__} (yt-dlp {yt_dlp.version.__version__})")
    parser.add_argument("sources", nargs="*", metavar="URL",
                        help="video or playlist URL(s) or id(s), or the name of a page "
                             "made by yt2html ('Title [ID].html'); a playlist archives all its "
                             "videos. With --json use or show: .info.json file(s), also as patterns "
                             "with * or ?, or video id(s) or page names, looked up in the "
                             "output folder (-o). With --json merge: SRT files of your own "
                             "translations or corrections. Not with --index / --index-only (the videos "
                             "then come from the list file)")
    parser.add_argument("-o", "--output-dir", default=common.DEFAULT_OUTPUT_DIR, action=Once,
                        help="folder for the generated pages, their saved data and files "
                             "(default: the current folder); a file given by its name is "
                             "taken there, one given with a path elsewhere is an error")
    parser.add_argument(
        "--page", nargs="?", const="", type=page_spec, default=None, action=Once,
        metavar="PARAMETERS",
        help="the page, with comma-separated parameters: ovr (make it again even if the "
             "video already has one in the output folder, recognised by '[VIDEO_ID]' in "
             "the .html file's name, everything from YouTube; such videos are skipped by "
             "default; the page from the saved data: --json use), comments:no|0|N|all "
             f"(default {common.DEFAULT_COMMENTS}; with saved data: fewer of the saved ones), "
             "snap:yes|no (the grey 'Snapshot' date tile), cards:yes|no (the author's info "
             "cards), avatars:yes|no (comment authors' avatars, letters instead; by "
             f"default with up to {common.AVATARS_UP_TO} comments on the page), "
             "theme:auto|light|dark; e.g. --page ovr,comments:200,theme:dark")
    parser.add_argument(
        "--transcript", nargs="?", const="", type=transcript_spec, default=[], action=Once,
        metavar="VERSIONS",
        help="also add the transcript (without this option the page has none): alone, "
             "as continuous text in the original language; or versions, comma-separated, "
             "shown in this order: plain (continuous text), timed (one line per caption), "
             "dual:CODE (timed, with the translation into that language beside it), "
             "dual:LEFT+RIGHT (any two versions side by side, e.g. dual:de+pl), each "
             "with :CODE for a language (plain:pl, timed:de: your own translation, else "
             "YouTube's; .own, .translated, .author (the author's subtitles) or "
             ".auto-generated (the automatic ones of a dub) after the code chooses one; "
             ".fixed: the original with your own corrections) or "
             "without, for "
             "the original; srt (each version's subtitles also as an SRT file next to the page); "
             "toc (with several versions, the titles of all of them under each heading, as "
             "links); ovr (with --json: the saved transcript downloaded again). What YouTube has not or "
             "refuses is left out with a note. Write the address first: yt2html URL "
             "--transcript plain,dual:pl")
    parser.add_argument(
        "--olang", type=olang_code, default=None, action=Once, metavar="CODE",
        help="the video's original language, when you know it better than YouTube shows it: "
             "the transcript is in it, the video's main audio and the Languages table follow it")
    parser.add_argument(
        "--json", type=json_parameter, default=None, action=Once, metavar="PARAMETER",
        help="the saved data next to the page ('Title [ID].info.json': yt-dlp's data and what "
             "yt2html adds); each parameter says what happens to them, and the page follows "
             "them: add (add to them what the options ask for: a new video is downloaded and "
             "saved with the page; for a "
             "video whose page and data are there, add only what the options ask for and the data "
             "lack: the transcript, translations YouTube refused before, --video files; "
             "nothing missing leaves the page as it is; with --page ovr everything is "
             "downloaded again and replaces them), refresh (as add, and also refresh what "
             "changes: the counts, title and description, the comments merged with the saved "
             "ones, those YouTube no longer has kept and marked; a video gone from YouTube is "
             "recorded; refresh:kept refreshes only the top of the page, without the comments "
             "or the transcript, with the --page and --transcript the page was made with), merge (add a translation of your own, SRT files 'Title [ID].CODE.own.srt', "
             "or your corrections of the transcript, 'Title [ID].CODE.fixed.srt' in its "
             "language, each with the lines and times of the transcript, merged into the data "
             "with the same id; with --transcript also the page from them, as use makes it), "
             "use (make the page only from them, as they are, without YouTube: .info.json "
             "files, also as patterns with * or ?, or video ids and page names looked up in "
             "-o; with --page for what it holds, not ovr; use:kept makes the page again with "
             "the --page and --transcript it was made with, writing no SRT files) or show (list what "
             "the saved data hold and what they lack, without YouTube: each part of the copy "
             "with its state, the versions --json use can show, the files next to them; "
             "sources as for use, or --index FILE; show:brief a line for each video with only "
             "what is missing, show:full also what no command asked for and the video "
             "formats as saved)")
    parser.add_argument("--cookies", metavar="BROWSER", type=render.cookies_argument, action=Once,
                        help="use cookies from a browser (firefox, chrome, edge, ...) "
                             "when YouTube asks to sign in; a profile after a colon: "
                             "\"firefox:PROFILE_FOLDER\" (its folder name or path)")
    parser.add_argument("--index", metavar="FILE", action=Once,
                        help="archive the videos of a list file (UTF-8 text: video and "
                             "playlist addresses or ids, page names, video files of your own; "
                             "a '# Title', '## Chapter' to '#### Chapter', '> notes', "
                             "'= Title' above a line, '// comments', settings such as "
                             "'!numbers: no', '!dates: no', '!layout: cards', '!theme: dark') "
                             "and make its index page in the output folder, "
                             "named after the file ('series.txt' -> 'series.html'): built from "
                             "the pages and video files in the folder; playlists are read from "
                             "YouTube each time (the index keeps their lists for when YouTube "
                             "cannot be reached). With --json use, add or refresh: "
                             "those, then the index")
    parser.add_argument("--index-only", metavar="FILE", action=Once,
                        help="only make the index page of a list file from what is in the "
                             "output folder, downloading nothing (playlists: only their lists "
                             "are read); with -o and --cookies only")
    parser.add_argument("--video", nargs="?", const="", type=video_spec, action=Once,
                        metavar="PARAMETERS",
                        help="also download the video itself, after its page, as an mp4 "
                             "named like the page (needs ffmpeg): the best quality up to "
                             "1080p in AV1, else H.264, with the original audio; then the "
                             "page is updated. Parameters, comma-separated: a quality as an "
                             "upper limit (720p, or 720p30 to limit the frame rate too), "
                             "audio:CODE for an extra audio track as a separate m4a (e.g. "
                             "audio:pl: a dub by the author, else YouTube's; audio:pl.auto-dubbed "
                             "for that one; repeat for more) and ovr (download again the "
                             "files that are already there); subtitles as SRT files: "
                             "--transcript srt. Alone, formats only lists, for each video, "
                             "the qualities a download can take (with the parameter that "
                             "chooses each, the codec and the size) and the audio tracks it "
                             "can add; nothing is downloaded and no page is made. "
                             "Write the address first: yt2html URL --video 720p30")
    # unofficial (the user's, 20.11.2026): --reverse INDEX LIST [details:...], the
    # videos of an index page written to a list file; not in --help
    # (index.reverse_index()); details:title,date,lang (22.11.2026, one
    # option since 24.11.2026): each video's title, date and language on "=" lines
    parser.add_argument("--reverse", nargs="+", action=Once, metavar="VALUE",
                        help=argparse.SUPPRESS)
    # unofficial (the user's, 22.11.2026): --channel CHANNEL LIST PERIOD, some
    # videos of a channel, by their dates or the newest N, written to a list
    # file (index.channel_list()); at most --take of them
    parser.add_argument("--channel", nargs=3, action=Once, metavar=("CHANNEL", "LIST", "PERIOD"),
                        help=argparse.SUPPRESS)
    parser.add_argument(
        "--take", type=take_value, default=None, action=Once, metavar="N",
        help=f"the number of videos a run takes from YouTube, at most (default "
             f"{DEFAULT_TAKE}), or all; only those that need it count: a video whose page "
             f"and files are there is skipped without it. A playlist longer than that is "
             f"done in parts: run the same command again for the next ones")
    args = parser.parse_args(argv)
    # --video formats: a listing, not a download (the user, 28.12.2026)
    args.video_formats = bool(args.video and args.video["formats"])
    if args.video_formats:
        args.video = None
    vars(args).pop(ONCE_GIVEN, None)
    args.take_limit = (DEFAULT_TAKE if args.take is None else
                       None if args.take == "all" else args.take)
    args.taken = set()   # the videos that asked YouTube in this run (taking())
    apply_page_spec(args)
    apply_json_parameter(args)
    args.transcript_ovr = ("ovr", None) in args.transcript
    args.transcript_srt = ("srt", None) in args.transcript
    args.transcript = [entry for entry in args.transcript if entry[0] != "ovr"]   # srt stays
    # the options that only write a list file: (what they do, what may go with them)
    alone = {"reverse": ("only writes the list of an index page", ()),
             "channel": ("only writes a list of a channel's videos", ("cookies", "take"))}
    special = next((dest for dest in alone if getattr(args, dest) is not None), None)
    if special:
        option = "--" + special
        what, allowed = alone[special]
        if special == "channel":
            channel_values(args.channel, parser)
        used = [action.option_strings[0] if action.option_strings else "a URL"
                for action in parser._actions
                if action.dest not in ("help", "version", special, *allowed)
                and getattr(args, action.dest) not in (action.default, [])]
        if used:
            parser.error(f"{option} {what}, so it cannot be used with {', '.join(used)}")
        from yt2html import index   # (here: that module imports this one)
        try:
            if special == "channel":
                channel, name, period = args.channel
                choice = index.channel_choice(period)
                if isinstance(choice, int) and args.take_limit is not None \
                        and choice > args.take_limit:
                    raise index.ListFileError(
                        f"--channel: last:{choice} puts {choice} videos in the list, more than "
                        f"--take {args.take_limit}{' (the default)' if args.take is None else ''};"
                        f" give --take {choice} or --take all")
                args.channel_job = (index.channel_videos_url(channel), choice,
                                    *index.list_target(name))
            else:
                args.reversed = index.reverse_index(*args.reverse)
        except index.ListFileError as error:
            parser.error(str(error))
        return args
    if args.show_json:
        used = [name for name, on in (("--page", args.page is not None),
                                      ("--transcript", bool(args.transcript) or args.transcript_ovr),
                                      ("--video", args.video is not None),
                                      ("--video formats", args.video_formats),
                                      ("--olang", bool(args.olang)),
                                      ("--take", args.take is not None)) if on]
        if used:
            parser.error(f"--json show only shows what the saved data hold, so it cannot be "
                         f"used with {', '.join(used)}")
    if args.page_kept and (args.page is not None or args.transcript or args.transcript_ovr):
        parser.error(f"--json {args.json}:kept takes --page and --transcript from the existing "
                     "page; leave them out")
    if args.page_kept and args.refresh_json and (args.video is not None or args.olang):
        parser.error("--json refresh:kept refreshes only the top of the page, so it cannot be "
                     "used with --video or --olang (they go with --json refresh)")
    if args.load_page and args.overwrite:
        parser.error("--page ovr downloads everything again from YouTube and --json use "
                     "makes the page from the saved data; use one of them")
    # what asks YouTube for nothing: the page from the data, or a merge
    offline = "--json use" if args.load_page else "--json merge" if args.merge_json else None
    if args.take is not None and offline:
        parser.error(f"--take counts the videos that need YouTube, and {offline} "
                     f"asks YouTube for nothing; leave --take out")
    if args.transcript_ovr and args.json not in ("add", "refresh"):
        parser.error("--transcript ovr downloads the saved transcript again, so it needs "
                     "--json add or --json refresh (without saved data the transcript is "
                     "downloaded anyway)")
    def own_kind(kind: str) -> list[str]:   # each side of a pair too
        return [transcripts.version_text(version, token) for version, token in args.transcript
                if token and any(transcripts.split_code(side)[1] == kind for side in token.split("+"))]
    own, fixed = own_kind("own"), own_kind("fixed")
    if (own or fixed) and args.json is None:   # (--json use is load_page too)
        # one's own translations and corrections are only in the saved data
        # (--json merge; .fixed as .own since 29.12.2026, the user)
        parts = ([f"{', '.join(own)} {'is a translation' if len(own) == 1 else 'are translations'}"
                  " of your own"] if own else []) + (
                 [f"{', '.join(fixed)} {'shows' if len(fixed) == 1 else 'show'} corrections of "
                  "your own"] if fixed else [])
        parser.error(f"{' and '.join(parts)}, kept only in saved data: "
                     f"use --json add (or --json use)")
    if args.olang and offline:
        parser.error(f"--olang chooses what is downloaded, so it cannot be used with "
                     f"{offline}; use --json add --transcript ovr to download the "
                     f"transcript again in that language")
    # A version that --olang makes the original itself (dual:pl, plain beside
    # plain:pl with --olang pl) is a note from the data, as without --olang
    # (resolve_versions(); the user, 08.12.2026): the saved transcript may
    # still be in another language, where dual:pl is a translation.
    if args.video_formats:
        used = [name for name, on in (
            ("--page", args.page is not None), ("--index", args.index is not None),
            ("--index-only", args.index_only is not None),
            (f"--json {args.json}", args.json is not None),
            ("--transcript", bool(args.transcript))) if on]
        if used:
            parser.error(f"--video formats makes no page, so it cannot be used with "
                         f"{', '.join(used)}")
    if args.merge_json:
        # with --transcript the page is made from the merged data, as --json use
        # makes it (the user, 27.12.2026: one command instead of merge, then use)
        used = [name for name, on in (("--video", args.video is not None),
                                      ("--page ovr", args.overwrite),
                                      ("--index", args.index is not None),
                                      ("--index-only", args.index_only is not None)) if on]
        if used:
            parser.error(f"--json merge only merges SRT files into the saved data (and with "
                         f"--transcript makes the page from them), so it cannot be used with "
                         f"{', '.join(used)}")
        if args.page is not None and not args.transcript:
            parser.error("--json merge makes a page only with --transcript (the versions it "
                         "shows); give --transcript too, or leave --page out")
    if args.overwrite and args.refresh_json:
        parser.error("--page ovr downloads everything again from YouTube and --json "
                     "refresh uses the saved data; use one of them")
    if args.video is not None and args.load_page:
        parser.error("--video needs YouTube, so it cannot be used with --json use; "
                     "give the URL instead")
    list_file = args.index if args.index is not None else args.index_only
    if args.index is not None and args.index_only is not None:
        parser.error("--index downloads and makes the index, --index-only only makes it; "
                     "use one of them")
    if args.index_only is not None:
        used = [name for name, key in INDEX_ONLY_REFUSES
                if getattr(args, key) is not None and getattr(args, key) is not False
                and getattr(args, key) != []]
        if used:
            parser.error(f"--index-only downloads nothing and only makes the index, so it "
                         f"cannot be used with {', '.join(used)} (use --index FILE for that)")
    if list_file is not None:
        if args.sources:
            parser.error(f"--index{'-only' if args.index is None else ''} takes the videos "
                         f"from the list file; add {args.sources[0]} to the file instead of "
                         "giving it in the command")
        from yt2html import index   # (here: that module imports this one)
        try:
            args.list = index.read_list_file(list_file)
            index.settle_own_files(args.list, Path(args.output_dir))
            if args.json != "show":          # (show writes no index)
                index.check_index_target(list_file, Path(args.output_dir))
        except index.ListFileError as error:
            parser.error(str(error))
        return args
    if (args.load_page or args.merge_json or args.show_json) and args.cookies:
        common.log(f"Note: --cookies has no effect with "
                   f"--json {args.json} "
                   f"(nothing is downloaded).")
    try:
        args.sources = collect_sources(args)
    except ValueError as error:
        parser.error(str(error))
    return args


def readable_output() -> None:
    """Characters the output cannot encode become "?" instead of stopping
    the run. On Windows, output sent to a file or a pipe (`> log.txt`,
    `| Tee-Object`) uses the system's code page, which lacks e.g. the
    full-width `｜` and `：` that yt-dlp puts in file names for `|` and `:`."""
    for stream in (sys.stdout, sys.stderr):   # yt-dlp writes to both
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(errors="replace")


# Service mode (temporary and hidden, like --reverse; the user, 20.12.2026):
# with the environment variable YT2HTML_LOG naming a folder, everything a run
# prints, yt2html's lines and yt-dlp's, is added to yt2html-YYYY-MM.log there
# (UTF-8, a heading with the time, version, folder and command, and the exit
# code at the end), for Claude to read on request and find the rare cases
# (refusals, dead servers, changed thumbnails, yt-dlp's warnings). The console
# stays as it is; the log never stops a run.
SERVICE_LOG_ENV = "YT2HTML_LOG"
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


class LoggedStream:
    """A console stream that also writes each finished line to the service
    log: what is left after the last carriage return (a progress line the
    console writes over shows only as it ended), without colours. It has no
    `buffer`, so yt-dlp's write_string() writes text through it too."""

    def __init__(self, stream, log_file):
        self._stream, self._log, self._line = stream, log_file, ""

    def write(self, text: str) -> int:
        written = self._stream.write(text)
        self._line += text
        *done, self._line = self._line.split("\n")
        for line in done:
            self._keep(line)
        return written

    def _keep(self, line: str) -> None:
        try:
            self._log.write(ANSI_RE.sub("", line.rstrip("\r").rsplit("\r", 1)[-1]) + "\n")
            self._log.flush()
        except (OSError, ValueError):
            pass

    def finish(self) -> None:
        if self._line.strip("\r"):
            self._keep(self._line)
        self._line = ""

    def flush(self) -> None:
        self._stream.flush()

    def __getattr__(self, name):
        if name == "buffer":
            raise AttributeError(name)
        return getattr(self._stream, name)


@contextlib.contextmanager
def service_log(argv):
    """The service mode round one run (see SERVICE_LOG_ENV); the run sets
    record["code"]. Nothing when the variable is not set."""
    record = {}
    folder = os.environ.get(SERVICE_LOG_ENV, "").strip()
    if not folder:
        yield record
        return
    now = dt.datetime.now().astimezone()
    try:
        Path(folder).mkdir(parents=True, exist_ok=True)
        log_file = open(Path(folder) / f"yt2html-{now:%Y-%m}.log", "a", encoding="utf-8",
                        errors="replace", newline="")
    except OSError as error:
        common.log(f"Note: {SERVICE_LOG_ENV}: no log can be written in {folder} "
                   f"({fetching.error_line(error)}); this run is not logged.")
        yield record
        return
    command = subprocess.list2cmdline(["yt2html", *(sys.argv[1:] if argv is None else argv)])
    with log_file:
        try:
            log_file.write(f"===== {now.isoformat(timespec='seconds')} · yt2html {yt2html.__version__} "
                           f"· {os.getcwd()}\n$ {command}\n")
        except OSError:
            pass
        streams = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = (LoggedStream(stream, log_file) for stream in streams)
        try:
            yield record
        except SystemExit as stop:
            record["code"] = stop.code if isinstance(stop.code, int) else 1
            raise
        except KeyboardInterrupt:
            record["code"] = "stopped (Ctrl+C)"
            raise
        except BaseException as error:
            record["code"] = f"error: {fetching.error_line(error)}"
            raise
        finally:
            for stream in (sys.stdout, sys.stderr):
                stream.finish()
            sys.stdout, sys.stderr = streams
            try:
                log_file.write(f"===== exit {record.get('code', '?')}\n\n")
            except OSError:
                pass


def main(argv=None) -> int:
    readable_output()
    with service_log(argv) as record:
        record["code"] = code = run_command(argv)
        return code


def run_command(argv=None) -> int:
    """One run of the program: what main() does, inside the service log."""
    args = parse_args(argv)
    if getattr(args, "channel_job", None):
        from yt2html import index
        return index.channel_list(args)
    if getattr(args, "reversed", None):
        from yt2html import index
        return index.write_reverse(*args.reversed)
    counts = {"saved": 0, "skipped": 0, "failed": 0, "left": 0, "unchanged": 0}
    without_data = []   # --json use --index: videos of the list without saved data
    videos = {"downloaded": 0, "skipped": 0, "failed": 0}
    notes = set()   # --video: notes told once, and whether YouTube was asked
    transcripts.caption_cache.clear()   # caption tracks: once per run
    datafile.run_entries.clear()     # the runs of UPDATES_KEY: one per video per command

    run = Run()

    def attempt(source: str, action):
        """Run one step; a failure is reported and counted, the run goes on."""
        try:
            return action()
        except fetching.TakeReached:
            left_for_next_run()
            return None
        except fetching.NoConnection:
            counts["failed"] += 1
            raise
        except yt_dlp.utils.DownloadError as error:
            if fetching.no_connection(error):
                counts["failed"] += 1
                raise fetching.NoConnection(fetching.failure_reason(error)) from error
            common.log(f"FAILED: {source}")  # yt-dlp has already printed the reason
        except Exception as error:
            if fetching.no_connection(error):
                counts["failed"] += 1
                raise fetching.NoConnection(fetching.failure_reason(error)) from error
            common.log(f"FAILED: {source}: {error}")
            if fetching.bot_refusal(error):
                counts["failed"] += 1
                refused[0] += 1
                if refused[0] >= fetching.BOT_STOP_AFTER:
                    raise fetching.BotStop() from error
                return None
        counts["failed"] += 1
        refused[0] = 0   # a failure of another kind: no longer in a row
        return None

    def left_for_next_run():
        """A video --take leaves (it would ask YouTube): counted; said once."""
        if not counts["left"]:
            common.log(f"--take {args.take_limit} reached: the other videos that need YouTube are "
                       f"left for the next run (those that do not are still done).")
        counts["left"] += 1

    refused = [0]   # videos refused with "not a bot" in a row, in this run only

    def archive_video(source: str, playlist: dict | None = None):
        if args.video is not None and "requested" in notes and not fetching.take_exhausted(args):
            # a moment between videos that asked YouTube for a video file
            notes.discard("requested")
            seconds = random.uniform(*videofile.PAUSE_SECONDS)
            common.log(f"Waiting {seconds:.0f} s before the next video...")
            time.sleep(seconds)
        outcome = {}
        try:
            result = attempt(source, lambda: archive(source, args, playlist, outcome)
                             or "skipped")
        except datafile.CommentsInterrupted:
            counts["saved"] += 1  # the page was made, then the run stops
            raise
        if result:   # (unchanged: an SRT file merged before, same_merge())
            counts["skipped" if result == "skipped" else
                   "unchanged" if outcome.get("unchanged") else "saved"] += 1
        if result and result != "skipped":   # (a page there: YouTube was not asked)
            refused[0] = 0
        if args.video is not None and result and outcome.get("target"):
            take_video(source, outcome)

    def take_video(source: str, outcome: dict):
        """--video after the page: the video file, then the page again (when it
        was made now) with the fresh list of formats and the result. A lost
        connection after files were downloaded: they are recorded too (the
        page and the data), then the run stops (review A4)."""
        lost = None
        try:
            # the saved data put aside (--json add with nothing missing) carry the
            # page's choices too: --olang, the original track (review B7)
            page_info = (outcome.get("info") if outcome.get("deferred") is None
                         else outcome["deferred"])
            result, formats, new = videofile.download_video(
                source, args, outcome["target"], notes, page_info, outcome.get("previous"),
                page_made=page_info is not None and outcome.get("deferred") is None)
        except videofile.PartlyDownloaded as part:
            result, formats, new, lost = part.result, part.formats, True, part.cause
            left = [key for key, entry in result["_gaps"].items()
                    if entry and entry["reason"] == "no connection"]
            common.log("Video: the connection was lost; saved what was downloaded: "
                       + ", ".join(datafile.video_added(result, outcome.get("previous") or {}))
                       + "; not downloaded: " + ", ".join(left) + ".")
            result["_failures"] = 1
        except fetching.TakeReached:
            left_for_next_run()
            return
        except videofile.VideoSkipped as reason:
            common.log(f"Video skipped{', ' if reason.comma else ': '}{reason}")
            videos["skipped"] += 1
            changes = {}
            for key in reason.keys:   # what it asked for, noted (the first sentence)
                fetching.note_gap(changes, key, reason.note or str(reason).split(". ")[0].rstrip("."),
                                  reason.again)
            note_skipped(outcome, changes)
            return
        except Exception as error:
            videos["failed"] += 1
            if fetching.no_connection(error):
                raise fetching.NoConnection(fetching.failure_reason(error)) from error
            common.log(f"Video FAILED: "
                       f"{fetching.failure_reason(error) if isinstance(error, yt_dlp.utils.DownloadError) else error}"
                       ". The page is saved; run the same command again to retry.")
            return
        videos["failed" if result.pop("_failures", 0) else "downloaded" if new
               else "skipped"] += 1
        changes = result.pop("_gaps", {})
        image_new = result.pop("_image_new", False)
        if outcome.get("deferred") is not None:   # --json add, nothing missing in the data
            known = outcome["deferred"].get(common.NOT_SAVED_KEY) or {}
            if not new and videofile.video_gaps(known, changes, args.video["ovr"]) == known:
                return   # nothing added or noted: the page and the data stay as they are
            outcome["info"] = outcome["deferred"]
        if new and not outcome.get("rebuild"):   # a page that was there and is left as it is
            common.log(datafile.left_as_it_is_warning(bool(result.get("extra_audio")), bool(
                outcome.get("id") and common.file_with_id(outcome["target"].parent, outcome["id"],
                                                          (".info.json",), "saved data files"))))
        if outcome.get("rebuild"):   # a page made now describes the files, downloaded or found
            info = outcome["info"]
            previous = outcome.get("previous") or {}
            record = datafile.merge_video_record(previous, result, image_new)
            gaps = videofile.video_gaps(info.get(common.NOT_SAVED_KEY) or {}, changes, args.video["ovr"])
            if not new and gaps == (info.get(common.NOT_SAVED_KEY) or {}) and (
                    datafile.without_run_date(record) == datafile.without_run_date(previous)):
                # nothing downloaded, the files as the saved data describe them:
                # the page made now stays, with the day of the earlier run (the
                # user, 11.12.2026: no second page after "Video skipped (file exists)")
                return
            if formats:
                info["formats"] = formats   # the list the video was chosen from
                info.pop(fetching.NO_FORMATS_KEY, None)
            info[common.VIDEO_KEY] = record
            fetching.set_gaps(info, gaps)
            if outcome.get("updating"):
                datafile.note_update(info, outcome["record"],
                                     datafile.video_added(result, outcome.get("previous") or {}))
            outcome["rebuild"]()
        if lost is not None:
            raise fetching.NoConnection(fetching.failure_reason(lost), partly=bool(outcome.get("rebuild")))

    def note_skipped(outcome: dict, changes: dict):
        """--video took nothing (VideoSkipped): with saved data, what it asked
        for noted, and the page and the data made again when the notes change
        (no requests: the images from the page)."""
        info = (outcome["deferred"] if outcome.get("deferred") is not None
                else outcome.get("info"))
        if not changes or info is None or not outcome.get("rebuild") or not (
                args.add_json or args.refresh_json):
            return
        known = info.get(common.NOT_SAVED_KEY) or {}
        gaps = videofile.video_gaps(known, changes, args.video["ovr"])
        if gaps == known:
            return
        fetching.set_gaps(info, gaps)
        outcome["info"] = info
        outcome["rebuild"]()

    def archive_list(videos: list[tuple[str, str | None]]):
        """--index: each video of the list (with its playlist, if from one)."""
        for url, playlist_id in videos:
            if args.load_page:
                url = common.video_id_from_url(url)   # looked up in the output folder
                if not common.file_with_id(Path(args.output_dir), url, (".info.json",),
                                           "saved data files"):
                    common.log(f"No saved data for {url}; skipped.")
                    without_data.append(url)
                    continue
            archive_video(url, playlist_context(run, playlist_id, url) if playlist_id else None)

    if args.video_formats:
        return list_formats(args)
    if args.show_json:
        return show_saved(args)
    listing = args.index is not None or args.index_only is not None
    if listing:
        from yt2html import index   # (here: that module imports this one)
        try:
            lists, unread = index.start(args, run)   # the playlists, before any download
        except KeyboardInterrupt:
            common.log("Interrupted (Ctrl+C) while reading the playlists: nothing was downloaded "
                       "and the index was not changed.")
            return 130
        if args.index_only is not None:
            return 0 if index.write_index(args, lists) and not unread else 1
        counts["failed"] += unread
    seen = set()  # video ids handled in this run
    playlists = 0
    interrupted = offline = blocked = False
    try:
        if listing:
            archive_list(index.videos_to_download(args.list, run))
        # the playlists first (--take counts from the whole list), then the videos
        queue = []   # (video, the playlist it comes from, or None)
        for source in [] if listing else args.sources:
            if not args.load_page and common.playlist_id_from_url(source):
                playlists += 1
                queue += [(url, source) for url in attempt(
                    source, lambda: playlist_videos(source, args, seen, run)) or []]
                continue
            video_id = None if args.load_page else common.source_video_id(source)
            if video_id in seen:
                common.log(f"Ignored duplicate: {source} (already in a playlist above)")
                continue
            if video_id:
                seen.add(video_id)
            queue.append((source, None))
        for source, playlist in queue:
            archive_video(source, playlist_context(run, playlist, source) if playlist else None)
    except KeyboardInterrupt:
        interrupted = True
        common.log("Interrupted (Ctrl+C). Run the same command again to continue: "
                   "videos with a page are skipped.")
    except fetching.NoConnection as error:
        offline = True
        common.log(f"FAILED: no connection to YouTube ({error}). The run stops here: "
                   + ("this video is saved as far as it got, the ones after it are as they were"
                      if error.partly else "this video and the ones after it are as they were")
                   + ". Run the same command again when the connection is back.")
    except fetching.BotStop:
        blocked = True
        what, _ = fetching.bot_check(["not a bot"], args)
        common.log(f"FAILED: {what}, for {fetching.BOT_STOP_AFTER} videos in a row. The run stops here: the "
                   f"videos after them are as they were. Run the same command again later"
                   + (" or with --cookies BROWSER." if not args.cookies else "."))
    index_failed = listing and not index.write_index(args, lists)
    if sum(counts.values()) > 1 or playlists or listing or interrupted or offline or blocked:
        # --json merge counts files, not pages (the user, 30.12.2026)
        done = (f"{counts['saved']} merged"
                + (f", {counts['unchanged']} unchanged" if counts["unchanged"] else "")
                if args.merge_json else
                f"{counts['saved']} saved, {counts['skipped']} skipped (page exists)")
        common.log(f"Done: {done}, {counts['failed']} failed"
                   + (f", {len(without_data)} without saved data" if without_data else "")
                   + (f", {counts['left']} left for the next run" if counts["left"] else "")
                   + (", stopped: no connection" if offline else "")
                   + (", stopped: not a bot" if blocked else "") + "."
                   + (f" Videos: {videos['downloaded']} downloaded, {videos['skipped']} skipped, "
                      f"{videos['failed']} failed." if args.video is not None else ""))
    if counts["left"]:
        common.log(take_note(args, counts["left"]))
    if interrupted:
        return 130  # the usual exit code after Ctrl+C
    return 1 if counts["failed"] or videos["failed"] or index_failed else 0
