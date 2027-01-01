"""--json show: what the saved data of a video hold, in words: the contents
part by part (ELEMENTS, in the order of the rows of About this copy), the
versions of the transcript, the files beside the data, hints for the next
command; a video's block and the summary of several.

Of the program's modules it imports common, fetching, transcripts, datafile,
videofile and render.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from pathlib import Path

from yt2html import common, datafile, fetching, render, transcripts, videofile


# --------------------------------------------------------------------------
# The contents of a copy, part by part
# --------------------------------------------------------------------------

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
                                         "(--json refresh --page comments:all asks again)"])]
    saved = info["comments"]
    count_text, _ = fetching.youtube_comment_count(info)
    text = common.format_int(len(saved)) + (f" of {count_text}" if count_text else "")
    text += {"complete": "", "interrupted": ", interrupted (Ctrl+C)",
             "limited": f", limited to {common.format_int(info.get(common.LIMIT_KEY))}"}[status]
    if empty := render.empty_threads(saved):
        text += f", replies of {common.plural(empty, 'thread')} not received"
    gone = sum(1 for c in saved if c.get(common.MISSING_SINCE_KEY))
    if gone:
        text += f", {common.format_int(gone)} not on YouTube"
    texts = [text + (day if status == "interrupted" else "")]
    if status == "interrupted":
        texts.append("(--json refresh --page comments:all gets the rest)")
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


# --------------------------------------------------------------------------
# The transcript's versions, the files, the hints
# --------------------------------------------------------------------------

def show_versions(transcript: dict) -> list[str]:
    """The --transcript versions --json use can show from the data: plain
    and timed, then for each source the shortest version that takes it
    (dual for a translation, plain for subtitles of their own)."""
    if not transcript.get("cues"):
        return []
    versions = ["plain", "timed"]
    if transcripts.has_fixes(transcript):   # the corrected original, and YouTube's text beside it
        language = transcript.get("language") or "und"
        versions += [f"timed:{language}.fixed",
                     f"timed:{language}.{transcripts.original_kind(transcript)}"]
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


def show_hints(info: dict, folder: Path = Path(common.DEFAULT_OUTPUT_DIR),
               page: Path | None = None) -> list[str]:
    """The commands that ask again for what is noted with `again`, for data
    in `folder` (review D1: with its -o, and an id starting with "-" as an
    address). --json add alone asks for what the `page` next to them was
    asked for, and a version given is added to it; without a page the version
    stands beside the original. A translation into a language of one's own
    translation is named `.translated`: without a kind the version takes
    one's own (source_keys()). Each command once: a page that asks for both
    of two refused translations gives the same one for each (the user,
    30.12.2026)."""
    hints = []
    video = common.command_source(info.get("id") or "") + common.folder_option(folder)
    transcript = info.get(common.TRANSCRIPT_KEY) or {}
    own = transcripts.own_of(transcript)
    options = render.read_page_options(page)
    asked = transcripts.source_keys(
        [(version, token or None) for version, _, token in
         (item.partition(":") for item in ((options or {}).get("transcript") or "").split(","))],
        transcript.get("language"), set(own))
    for key, entry in sorted((info.get(common.NOT_SAVED_KEY) or {}).items()):
        kind, _, source = key.partition(" ")
        if entry.get("again") and source and kind == "transcript":
            version = (f"plain:{source}" if "." in source else
                       f"dual:{source}.translated" if source in own else f"dual:{source}")
            hints.append(f"to try again: yt2html {video} --json add"
                         + ("" if source in asked else
                            f" --transcript {'plain,' if options is None else ''}{version}"))
        elif entry.get("again") and kind == "audio":
            hints.append(f"to try again: yt2html {video} --json add --video audio:{source}")
        elif entry.get("again") and key == common.VIDEO_GAP:
            parameters = render.video_parameters(info)
            hints.append(f"to try again: yt2html {video} --json add --video"
                         + (f" {parameters}" if parameters else ""))
    return list(dict.fromkeys(hints))


# --json show (the user's decisions, 25.11.2026): what the saved data hold,
# by the four options, with the files next to them; read only, without YouTube.

SRT_KIND = re.compile(rf"\.({common.LANGUAGE_CODE_PATTERN})\."
                      r"(author|auto-generated|translated|own|fixed)\.srt$", re.IGNORECASE)


def show_files(info: dict, folder: Path, mark: str | None = None) -> tuple[list[str], dict]:
    """The Next to it part: the page (whether it was made from these data,
    `mark`: made_from(), and with which options), the video files (whether the data describe them:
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
    options = render.read_page_options(pages[0] if pages else None)
    if options is not None:
        # all it remembers, as the options give it: for --json use:given without
        # one of them (the user, 01.01.2027: Command leaves out one's own
        # versions and those YouTube refused)
        made = [f"--{name} {options[name]}" for name in ("page", "transcript") if options.get(name)]
        lines.append(f"page made with: {' '.join(made) or 'the defaults'}")
    if missing:
        lines.append("missing: " + ", ".join(missing))
    found["missing"] = bool(missing)
    return lines, found


# --------------------------------------------------------------------------
# A video's block, and the summary of several
# --------------------------------------------------------------------------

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
            common.format_date(info[common.ARCHIVED_KEY])
            if info.get(common.ARCHIVED_KEY) else "date unknown")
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
                 transcript=bool(record.get("cues")),
                 youtube=sorted(transcripts.translations_of(record)),
                 own=bool(transcripts.own_of(record)),
                 fixed=bool((record.get("fixed") or {}).get("cues")),
                 quality=video.get("quality") if info.get(common.VIDEO_KEY) else None,
                 video=bool(videofile.video_files(data_path.parent, info.get("id"))))
    if level == "brief":
        return [f"{head}  {show_brief(rows, found)}"], found
    if level != "full":
        rows = [row for row in rows if row[1] != NOT_ASKED]
    hints = show_hints(info, data_path.parent, pages[0] if pages else None)
    if not found["page"] or found["behind"]:   # a page there: again as it is
        hints.append(f'to make the page{" from these data" if found["page"] else ""}: '
                     f'yt2html "{data_path.name}"{common.folder_option(data_path.parent)}'
                     + common.again_as_it_is(pages[0] if pages else None))
    transcript = show_transcript(info)
    # show:full: what --video could take, as YouTube offered it then (the
    # user, 16.12.2026; --video formats asks YouTube now)
    day = videofile.formats_day(info)
    formats = ([f"as on YouTube on {common.format_date(day)} (saved data):" if day
                else "as on YouTube when saved:"] + videofile.format_list(info, saved=True)[1:]
               if level == "full" else [])
    lines = ([f"{head}  ({data_path.name}, {size_text})"]
             + show_lines("Data", show_data(info, level))
             + show_lines("Contents", contents_lines(rows))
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
