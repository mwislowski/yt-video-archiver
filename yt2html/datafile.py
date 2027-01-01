"""The saved data of a video (its .info.json file): the form they are saved
in (what the program uses of yt-dlp's data and its own keys; no addresses
that expire, no IP address), reading and writing the file, what a later run
does to them (--json add, --json refresh: the comments merged, the record of
the video file), and how the download of the comments ended.

Of the program's modules it imports common, fetching and transcripts.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from collections import defaultdict
from pathlib import Path

import yt2html
from yt2html import common, fetching, transcripts


# --------------------------------------------------------------------------
# The data file: yt2html's own format, under yt-dlp's names
# --------------------------------------------------------------------------
# The data file keeps what the program uses, under yt-dlp's names and in its
# shapes (one code reads fresh data and saved data), and every key of the
# program's own (yt2html_*); nothing else (the user, 27.11.2026: our format
# for our needs, yt-dlp is a tool; no download addresses, no IP address). A
# caption list keeps its languages and their names: the transcript and its
# translations are the program's own key, and caption and format addresses
# expire within hours, so whatever downloads takes them from fresh data.
SAVED_FIELDS = (
    "id", "title", "description", "webpage_url", "_type", "_version", "epoch",
    "timestamp", "release_timestamp", "upload_date", "release_date", "duration",
    "language", "license", "tags", "categories", "availability", "age_limit", "live_status",
    "view_count", "like_count", "comment_count", "channel_follower_count",
    "channel", "channel_id", "channel_url", "channel_is_verified",
    "uploader", "uploader_id", "uploader_url",
    "thumbnail", "thumbnails", "chapters", "subtitles", "automatic_captions",
    "formats", "comments")
FORMAT_FIELDS = ("format_id", "format_note", "protocol", "vcodec", "acodec", "width", "height",
                 "fps", "dynamic_range", "tbr", "filesize", "filesize_approx", "language",
                 "language_preference")
# (no author_url: the handle as an address, sent only without cookies; the
# page links by author_id, and author is the handle: the user, 14.12.2026)
COMMENT_FIELDS = ("id", "parent", "author", "author_id", "author_thumbnail",
                  "author_is_uploader", "author_is_verified", "text", "timestamp",
                  "_time_text", "like_count", "is_pinned", "is_favorited")
THUMBNAIL_FIELDS = ("url", "width", "height", "preference")
CHAPTER_FIELDS = ("start_time", "end_time", "title")
OWN_PREFIX = "yt2html_"
# An address with the computer's IP address in it (googlevideo: "ip=1.2.3.4"
# in the query, "/ip/1.2.3.4/" in HLS paths): never in the data file.
IP_ADDRESS = re.compile(r"(?:[?&]ip=|/ip/)[0-9A-Fa-f.:%]+", re.IGNORECASE)
WHOLE_URL = re.compile(r"https?://\S+")
FREE_TEXT = ("text", "description", "title")   # what people wrote, never an address


def kept_fields(item: dict, fields: tuple) -> dict:
    """The listed fields of `item` and the program's own keys, in its order."""
    return {key: value for key, value in item.items()
            if key in fields or key.startswith(OWN_PREFIX)}


def saved_format(fmt: dict) -> dict:
    """A format as the data file keeps it: what the Video formats table and
    --video's choice read, the kind of an audio track taken from its address
    (AUDIO_KIND_KEY), and no address."""
    kept = kept_fields(fmt, FORMAT_FIELDS)
    kind = fetching.audio_kind(fmt)
    if kind:
        kept[common.AUDIO_KIND_KEY] = kind
    return kept


def has_codec(fmt: dict) -> bool:
    """A format with image or sound (storyboards have neither)."""
    return any(fmt.get(key) not in (None, "none") for key in ("vcodec", "acodec"))


def saved_captions(tracks) -> dict:
    """A caption list (subtitles, automatic_captions): each language with its
    name, without the formats and their addresses: [{"name": ...}]. A
    language without formats is left out (the program reads it as absent)."""
    if not isinstance(tracks, dict):
        return tracks
    kept = {}
    for code, formats in tracks.items():
        if not formats:
            continue
        name = next((f.get("name") for f in formats if isinstance(f, dict) and f.get("name")),
                    None)
        kept[code] = [{"name": name} if name else {}]
    return kept


def each_dict(value, change):
    """`change` applied to every dict of a list (a list that is None stays)."""
    return [change(item) if isinstance(item, dict) else item for item in value] \
        if isinstance(value, list) else value


def saved_form(info: dict, note: bool = True) -> dict:
    """The data as the data file keeps them (SAVED_FIELDS and the program's
    own keys), with no address that has an IP address in it (named in a
    note: yt-dlp or YouTube put one where none was before)."""
    kept = kept_fields(info, SAVED_FIELDS)
    for key, change in (("formats", saved_format),
                        ("comments", lambda c: kept_fields(c, COMMENT_FIELDS)),
                        ("thumbnails", lambda t: kept_fields(t, THUMBNAIL_FIELDS)),
                        ("chapters", lambda c: kept_fields(c, CHAPTER_FIELDS))):
        if key in kept:
            kept[key] = each_dict(kept[key], change)
    if isinstance(kept.get("formats"), list):
        kept["formats"] = [f for f in kept["formats"] if not isinstance(f, dict) or has_codec(f)]
    for key in ("subtitles", "automatic_captions"):
        if key in kept:
            kept[key] = saved_captions(kept[key])
    left_out = []
    kept = without_ip_addresses(kept, "", left_out)
    if left_out and note:
        common.log(f"  Note: left out of the saved data, as they hold an IP address: "
                   f"{', '.join(dict.fromkeys(left_out))}")
    return kept


def without_ip_addresses(value, where: str, left_out: list):
    """`value` without the addresses that hold an IP address (IP_ADDRESS),
    wherever they are; what people wrote (FREE_TEXT) stays as it is.
    `left_out` gets where each was."""
    def holds_ip(key, item) -> bool:
        return (key not in FREE_TEXT and isinstance(item, str) and WHOLE_URL.fullmatch(item)
                and IP_ADDRESS.search(item) is not None)
    if isinstance(value, dict):
        kept = {}
        for key, item in value.items():
            if holds_ip(key, item):
                left_out.append(where + key)
            else:
                kept[key] = without_ip_addresses(item, f"{where}{key}.", left_out)
        return kept
    if isinstance(value, list):
        kept = []
        for item in value:
            if holds_ip(None, item):
                left_out.append(where.rstrip(".") + "[]")
            else:
                kept.append(without_ip_addresses(item, where.rstrip(".") + "[].", left_out))
        return kept
    return value


def read_saved(path: Path) -> dict:
    """Saved data from their file; ValueError when the file holds JSON that
    is no saved data (review C4: null, a list)."""
    info = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(info, dict):
        raise ValueError(f"not saved data of yt2html (a JSON {type(info).__name__}, "
                         f"not an object): {path}")
    return info


def readable_saved(path: Path) -> dict | None:
    """Saved data in today's form (read_saved()), None when they cannot be read."""
    try:
        info = read_saved(path)
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) else None


def data_text(info: dict) -> bytes:
    """The data file's content: saved_form(), as JSON."""
    return common.utf8(json.dumps(saved_form(info), ensure_ascii=False, indent=1))


# --------------------------------------------------------------------------
# What a later run does to the saved data (--json add, --json refresh)
# --------------------------------------------------------------------------

def skipped_srt_hint(args: argparse.Namespace) -> str:
    """What a skipped page says when --transcript srt was asked: the SRT files
    are made with the page; the ways to make it, the cheapest first (--page
    load asks YouTube nothing; --json add asks for the player data, as a
    missing SRT file is something missing; --page ovr asks for everything)."""
    return ("; SRT files are made with the page (--json use:given with saved data, --json add, "
            "or --page ovr)" if getattr(args, "transcript_srt", False) else "")


def narrow_saved_comments(info: dict, args: argparse.Namespace) -> None:
    """--page comments:no and comments:N with saved data: they can only narrow
    the saved comments, as if the download had used them. The first N are
    kept, in the saved (yt-dlp's) order, replies counted: the comments a
    download with that limit gets. Only the page shows the result (`info`
    is a copy for it)."""
    if args.no_comments:
        info.pop("comments", None)
        return
    comments = info.get("comments")
    limit = args.max_comments
    if limit is None or not isinstance(comments, list):
        return
    info[common.BUILD_LIMIT_KEY] = limit   # for the Command row, also when nothing is cut
    if len(comments) > limit:
        info["comments"] = comments[:limit]
        info[common.LIMIT_KEY] = limit
        info["comment_count"] = limit  # cut by the limit, not by Ctrl+C any more


def note_what_only_refresh_brings(info: dict, args: argparse.Namespace) -> None:
    """Comments (comments:N or all) and info cards (cards:yes) the command
    names and the saved data do not hold: --json add and use cannot bring
    them, --json refresh does (the user, 01.01.2027)."""
    saved = len(info.get("comments") or [])
    if (args.comments_named and not args.no_comments
            and (args.comment_limit is None or args.comment_limit > saved)
            and comment_status(info) in ("not-downloaded", "limited", "interrupted")):
        count = fetching.youtube_comment_count(info)[1]
        common.log(f"  The saved data have {common.format_int(saved)}"
                   + (f" of {common.format_int(count)}" if count else "")
                   + " comments; --json refresh --page comments:all gets the rest.")
    if args.cards_named and common.CARDS_KEY not in info:
        common.log("  The saved data have no info cards; --json refresh gets them.")


def left_as_it_is_warning(audio: bool, saved: bool) -> str:
    """--video at a page left as it is (no --json): what the page lacks and the
    command that adds it, which finds the files and downloads none again. With
    saved data these are left as they are too, so which YouTube formats the
    files came from is lost: --json add later describes them by name and size
    (described() takes the rest only from data that recorded the download; the
    user, 07.12.2026 and 01.01.2027)."""
    lacks = ("  Warning: the page was not made again, so its Video file row does not list the "
             "new files" + (" and the player has no switch for the new audio tracks"
                            if audio else ""))
    if not saved:
        return (lacks + ". To add them: --page ovr with the same --video (the page again from "
                "YouTube, the files as they are).")
    return (lacks + ". To add them: the same command with --json add (nothing is downloaded "
            "again, but their quality is no longer known). Next time, give --json add with "
            "--video.")


def missing_for_update(info: dict, args: argparse.Namespace) -> tuple[bool, list[str]]:
    """What --transcript asks for and the saved data lack: (the transcript
    itself, the languages of the translations to fetch). What NOT_SAVED_KEY
    notes with `again` (YouTube refused it) is asked for again; what YouTube
    did not have only by --json refresh, which reads the video's data anyway
    and gets here only what the command names (the user, 01.01.2027)."""
    if not args.transcript:
        return False, []
    saved = info.get(common.TRANSCRIPT_KEY) or {}
    own = set(transcripts.own_of(saved))
    if getattr(args, "transcript_ovr", False):   # downloaded again, whatever is saved
        # (one's own versions are dropped, drop_own_versions(): YouTube's are
        # fetched for them; the original's language is left out once the
        # transcript is known)
        return True, transcripts.source_keys(args.transcript, None)
    if common.TRANSCRIPT_KEY not in info:
        note = transcripts.transcript_gap(info)
        if note and not note.get("again") and not args.refresh_json:
            common.log(f"No transcript in the saved data ({note.get('reason') or 'none'}); not "
                       "asked for again (--json refresh --transcript plain asks).")
            return False, []
        return True, transcripts.source_keys(args.transcript, None)
    wanted = transcripts.source_keys(args.transcript, saved.get("language"), own)
    transcript = info[common.TRANSCRIPT_KEY]
    missing = transcripts.transcript_gaps(info)

    def wanted_now(key):   # not in the data, and not noted as not on YouTube
        entry = missing.get(key)
        if transcripts.available(transcript, key):
            return False
        if entry and not entry.get("again") and not args.refresh_json:
            what, version = ((f"subtitles {key}", "plain") if "." in key else
                             (f"translation into '{key}'", "dual"))
            common.log(f"No {what} in the saved data ({entry['reason']}); not asked for again "
                       f"(--json refresh --transcript {version}:{key} asks).")
            return False
        return True

    return False, [key for key in wanted if wanted_now(key)]


def transcript_parts(transcript: dict) -> list[str]:
    """What a saved transcript holds, for a message when it is dropped: the
    transcript, YouTube's translations, one's own (with their files, to merge
    again), corrections, other subtitles."""
    parts = [f"the transcript in '{transcript.get('language')}'"]
    youtube = sorted(transcripts.translations_of(transcript))
    if youtube:
        parts.append(f"YouTube's translation{'s' if len(youtube) > 1 else ''} into "
                     f"{', '.join(youtube)}")
    for language, entry in sorted(transcripts.own_of(transcript).items()):
        file = (entry.get("own") or {}).get("file")
        parts.append(f"own translation {language}" + (f" ({file})" if file else ""))
    fixed = transcript.get("fixed") or {}
    if fixed.get("cues"):
        parts.append("own corrections" + (f" ({fixed['file']})" if fixed.get("file") else ""))
    tracks = sorted(transcript.get("tracks") or {})
    if tracks:
        parts.append(f"subtitles {', '.join(tracks)}")
    return parts


# Each video's entry of UPDATES_KEY made in this run (a command): a second file
# of the same video (--json merge of two files) adds to it, so one command is one
# run (the user, 05.12.2026); emptied when a run starts.
run_entries: dict = {}


def note_update(info: dict, record: dict, added: list[str] = (), refreshed: bool = False,
                comments: dict | None = None, unavailable: bool = False) -> None:
    """Record what this run of --json add or --json refresh did in its own
    entry of UPDATES_KEY (`record`, empty until something happens): what was
    added, whether the data were refreshed, what changed in the comments,
    whether the video was found no longer on YouTube."""
    if not added and not refreshed and not unavailable:
        return
    if not record:   # this run's entry for the video, when it has one (several files)
        record.update(run_entries.get(info.get("id")) or {})
        if record and (info.get(common.UPDATES_KEY) or [{}])[-1] == record:
            info[common.UPDATES_KEY][-1] = record
        else:
            record.clear()
    if not record:
        now = dt.datetime.now()
        record.update(date=now.date().isoformat(), time=now.strftime("%H:%M"),
                      timestamp=int(now.timestamp()), yt2html=yt2html.__version__, added=[])
        info.setdefault(common.UPDATES_KEY, []).append(record)
    record["added"] += [item for item in added if item not in record["added"]]
    run_entries[info.get("id")] = record
    if refreshed:
        record["refreshed"] = True
    if unavailable:
        record["unavailable"] = True
    if comments is not None:
        record["comments"] = comments


def merge_comments(saved: list[dict], fresh: list[dict], complete: bool,
                   today: str, saved_day: str | None = None) -> tuple[list[dict], dict]:
    """--json refresh: the saved comments with the fresh ones, by id. A fresh
    comment replaces its saved self (the old text kept in EDITS_KEY when it
    changed; one missing before comes back, noted in MISSING_HISTORY_KEY),
    keeping the time it came with the first time (TIME_KEY, seen today; its
    REPLIES_MISSING_KEY from the fresh download, set or not), a new one is
    added with today's, and a saved one YouTube did not send stays, marked with
    the day (MISSING_SINCE_KEY), but only when the fresh download is complete
    (with a limit or after Ctrl+C a missing comment proves nothing, nor a reply
    of a thread YouTube sent empty). `saved_day` is the day of the saved
    comments, for those saved without TIME_KEY (comment_time()).
    The saved ones keep their place after their neighbours, in yt-dlp's
    order, which breaks ties of the coarse times; with none in common (a
    limit, as many new ones), after the fresh ones, which are newer
    (comment_sort=new). Returns the comments and {new, gone, back}."""
    saved_day = saved_day or today
    fresh_ids = {c.get("id") for c in fresh}
    # replies YouTube sent empty this time prove nothing (REPLIES_MISSING_KEY)
    empty = {c.get("id") for c in fresh if c.get(common.REPLIES_MISSING_KEY)}
    saved = [{**{k: v for k, v in old.items() if k != common.FIRST_SEEN_KEY},
              common.TIME_KEY: comment_time(old, saved_day)} for old in saved]
    saved_by_id = {c.get("id"): c for c in saved}
    stats = {"new": 0, "gone": 0, "back": 0}
    after = defaultdict(list)       # fresh id (None: the start) -> saved ones gone after it
    anchor = None
    for old in saved:
        if old.get("id") in fresh_ids:
            anchor = old.get("id")
            continue
        if (complete and not old.get(common.MISSING_SINCE_KEY)
                and fetching.thread_of(old, saved_by_id).get("id") not in empty):
            old = {**old, common.MISSING_SINCE_KEY: today}
            stats["gone"] += 1
        after[anchor].append(old)
    in_common = anchor is not None
    merged = list(after[None]) if in_common else []
    for new in fresh:
        old = saved_by_id.get(new.get("id"))
        comment = dict(new)
        comment[common.TIME_KEY] = comment_time(new, today)
        if old is None:
            stats["new"] += 1
        else:
            comment[common.TIME_KEY] = {"first": old[common.TIME_KEY]["first"], "seen": today}
            history = list(old.get(common.MISSING_HISTORY_KEY) or [])
            if old.get(common.MISSING_SINCE_KEY):
                history.append({"from": old[common.MISSING_SINCE_KEY], "until": today})
                stats["back"] += 1
            edits = list(old.get(common.EDITS_KEY) or [])
            if (old.get("text") or "") != (new.get("text") or ""):
                edits.append({"text": old.get("text"), "until": today})
            if history:
                comment[common.MISSING_HISTORY_KEY] = history
            if edits:
                comment[common.EDITS_KEY] = edits
        merged.append(comment)
        merged += after[new.get("id")]
    if not in_common:
        merged += after[None]
    return merged, stats


def refresh_saved(info: dict, fresh: dict) -> dict | None:
    """--json refresh: the counts from fresh data; the title, description and
    state on YouTube (STATUS_KEYS; the earlier ones kept in PREVIOUS_KEY, a
    state the saved data did not hold taken without one) and the timestamp lists made from
    them; of a watch page read now WATCH_PAGE_REFRESHED, the channel's avatar and
    the cards; and the comments merged (merge_comments()). Comments not downloaded
    now (--page comments:no) leave the saved ones; comments turned off on YouTube
    since leave them too, noted in COMMENTS_CLOSED_KEY. Returns what changed
    in the comments, or None when they were not refreshed."""
    today = dt.date.today().isoformat()
    for key in common.REFRESHED_KEYS:
        if fresh.get(key) is not None:
            info[key] = fresh[key]
    for key in ("title", "description") + common.STATUS_KEYS:
        if fresh.get(key) is not None and fresh[key] != info.get(key):
            if key in info:
                info.setdefault(common.PREVIOUS_KEY, []).append({"until": today,
                                                                 key: info.get(key)})
            info[key] = fresh[key]
    if fresh.get(common.MARKERS_KEY) is not None:   # None: the watch page not read now
        for key in common.WATCH_PAGE_REFRESHED:
            info[key] = fresh.get(key)
        info[common.CHANNEL_AVATAR_KEY] = (fresh.get(common.CHANNEL_AVATAR_KEY)
                                           or info.get(common.CHANNEL_AVATAR_KEY))
        if common.CARDS_KEY in fresh:   # asked for now, and read
            info[common.CARDS_KEY] = fresh[common.CARDS_KEY]
            fetching.set_gaps(info,
                              {key: entry
                               for key, entry in (info.get(common.NOT_SAVED_KEY) or {}).items()
                               if key != common.CARDS_GAP})
        fetching.set_collaborators(info, fresh.get(common.COLLABORATORS_KEY))
        previous = info.get(common.PREVIOUS_KEY) or []
        fetching.keep_earlier_markers(info, fresh[common.MARKERS_KEY], previous)
        if previous:
            info[common.PREVIOUS_KEY] = previous
        info[common.MARKERS_KEY] = fresh[common.MARKERS_KEY]
    closed = info.get(common.COMMENTS_CLOSED_KEY) or []
    off_now = bool(closed) and "until" not in closed[-1]
    if "comments" in fresh and fresh["comments"] is None:   # turned off, or not shown
        if info.get("comments") and not off_now:
            info[common.COMMENTS_CLOSED_KEY] = closed + [
                {"from": today, "turned_off": bool(fresh.get(common.COMMENTS_MESSAGE_KEY))}]
        return None
    if fresh.get("comments") is None:
        return None
    if off_now:
        closed[-1]["until"] = today
    saved = info.get("comments") if isinstance(info.get("comments"), list) else []
    try:
        archived = dt.date.fromisoformat(info.get(common.ARCHIVED_KEY) or "")
    except ValueError:
        archived = dt.date.today()
    merged, stats = merge_comments(saved, fresh["comments"], comment_status(fresh) == "complete",
                                   dt.date.today().isoformat(),
                                   comments_date(info, archived).isoformat())
    info["comments"] = merged
    # None (Ctrl+C) as yt-dlp leaves it; else the number kept, as for a download
    info["comment_count"] = None if fresh.get("comment_count") is None else len(merged)
    # the wider limit stays: a smaller one adds the newest and keeps the rest,
    # which the page then narrows (narrow_saved_comments(); review B13, the
    # user, 07.12.2026: the data said "limited to 2" with hundreds)
    limits = [(fresh.get(common.LIMIT_KEY), fresh.get(common.LIMIT_GIVEN_KEY, True))]
    if common.LIMIT_KEY in info:
        limits.append((info[common.LIMIT_KEY], info.get(common.LIMIT_GIVEN_KEY, True)))
    info[common.LIMIT_KEY] = wider_limit(info.get(common.LIMIT_KEY, fresh.get(common.LIMIT_KEY)),
                                         fresh.get(common.LIMIT_KEY))
    # given when the limit that stays was given (either of two equal ones)
    info[common.LIMIT_GIVEN_KEY] = any(given for limit, given in limits
                                       if limit == info[common.LIMIT_KEY])
    note_comments(info)   # the rest came, or Ctrl+C again
    return stats


def wider_limit(a: int | None, b: int | None) -> int | None:
    """The wider of two comment limits; None is no limit."""
    return None if a is None or b is None else max(a, b)


def merge_video_record(previous: dict, result: dict, image_new: bool) -> dict:
    """VIDEO_KEY after a run of --video: what the run found or downloaded
    (`result`) over the saved record (`previous`), file by file (review A3:
    the record was replaced by the run's, so audio:de after audio:pl lost pl,
    and --json refresh --video every track). The video file: the run's, else
    the saved one; the extra tracks by (audio, role), the run's over the
    saved, the others kept in their order, also for a file no longer there
    (the user, 25.11.2026: its data stay; the page greys out its switch until
    the file is back). "parameters": those of the image from
    the run that downloaded it (`image_new`), else the saved ones, with the
    audio: items of both."""
    if not previous:
        return result
    merged = {**previous, **{key: value for key, value in result.items()
                             if key != "extra_audio"}}
    tracks = {(e.get("audio"), e.get("role")): e for e in previous.get("extra_audio") or []}
    tracks.update(((e.get("audio"), e.get("role")), e) for e in result.get("extra_audio") or [])
    if tracks:
        merged["extra_audio"] = list(tracks.values())

    def items(record: dict) -> list[str]:
        return [item.strip() for item in (record.get("parameters") or "").split(",")
                if item.strip()]

    def audio(item: str) -> bool:   # (the parameters are kept in lower case: video_spec())
        return item.startswith("audio:")

    image = [item for item in items(result if image_new else previous) if not audio(item)]
    seen, extra = set(), []
    for item in filter(audio, items(previous) + items(result)):
        if item not in seen:
            seen.add(item)
            extra.append(item)
    merged["parameters"] = ",".join(image + extra)
    return merged


def without_run_date(record: dict) -> dict:
    """VIDEO_KEY without the day of the run of --video that made it (each run
    dates it, also one that downloads nothing)."""
    return {key: value for key, value in record.items() if key != "date"}


def video_added(result: dict, previous: dict) -> list[str]:
    """The files this run of --video downloaded, for UPDATES_KEY: dated today
    and not so in the saved data (`previous`, their VIDEO_KEY) already."""
    def dated(entries: list) -> set:
        return {(e.get("file"), e.get("date")) for e in entries if e}

    known = dated([previous.get("video")] + (previous.get("extra_audio") or []))
    today = dt.date.today().isoformat()

    def new(entry: dict | None) -> bool:
        return (bool(entry) and entry.get("date") == today
                and (entry.get("file"), today) not in known)

    added = ["video"] if new(result.get("video")) else []
    added += [f"extra audio {e['audio']}" + (f" ({e['role']})" if e.get("role") else "")
              for e in result.get("extra_audio") or [] if new(e)]
    return added


def copy_runs(info: dict) -> tuple[list[dict], list[dict], str | None]:
    """The runs of this copy, those of the copies before it and the day the
    first copy was downloaded (UPDATES_KEY, split at the last run that made
    the copy again with --page ovr, which is this copy's download itself)."""
    updates = info.get(common.UPDATES_KEY) or []
    made_again = [i for i, u in enumerate(updates) if u.get("replaced")]
    if not made_again:
        return updates, [], None
    return (updates[made_again[-1] + 1:], updates[:made_again[-1]],
            updates[made_again[0]]["replaced"])


def run_event(update: dict) -> str:
    """A run of UPDATES_KEY as a word: what it did to the data."""
    return ("downloaded again" if update.get("replaced") else
            "no longer on YouTube" if update.get("unavailable") else
            "refreshed" if update.get("refreshed") else "updated")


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


# --------------------------------------------------------------------------
# The comments in the data: how their download ended, their times
# --------------------------------------------------------------------------

class CommentsInterrupted(KeyboardInterrupt):
    """Ctrl+C while yt-dlp downloaded the comments: yt-dlp stops only the
    comments, the page is made from those fetched so far, then the run stops."""


def comments_interrupted(info: dict) -> bool:
    """yt-dlp keeps the comments fetched before Ctrl+C but sets
    comment_count to None (it is also None when comments are disabled, but
    then there is no comment list)."""
    return isinstance(info.get("comments"), list) and info.get("comment_count") is None


def comment_status(info: dict) -> str:
    """How the comment download ended, for the page's metadata and the index:
    complete, limited (the comment limit reached), interrupted (Ctrl+C),
    not-downloaded (--page comments:no), turned-off (YouTube's message in place
    of the comments) or unavailable (no comments, reason unknown)."""
    if "comments" not in info:
        return "not-downloaded"
    if info.get("comments") is None:
        return "turned-off" if info.get(common.COMMENTS_MESSAGE_KEY) else "unavailable"
    if comments_interrupted(info):
        return "interrupted"
    downloaded = len(info["comments"])
    expected = fetching.youtube_comment_count(info)[1]
    limit = info.get(common.LIMIT_KEY)
    if limit is not None and downloaded >= limit and (expected is None or expected > downloaded):
        return "limited"
    return "complete"


def comments_gap_reason(info: dict) -> str | None:
    """Why the comments asked for are not all there, by yt-dlp's fields as it
    gave them (comment_status(); they stay as they are, the user, 26.11.2026):
    YouTube's message when it turned them off, none came, or Ctrl+C; None
    when they came (or were not asked for)."""
    status = comment_status(info)
    if status == "turned-off":
        return info.get(common.COMMENTS_MESSAGE_KEY)
    return {"unavailable": "none came, reason unknown",
            "interrupted": "interrupted (Ctrl+C)"}.get(status)


def note_comments(info: dict) -> None:
    """COMMENTS_GAP as the comments are now: made when they did not all
    come (with the first day of the same reason), gone when they came."""
    gaps = dict(info.get(common.NOT_SAVED_KEY) or {})
    reason = comments_gap_reason(info)
    if reason is None:
        gaps.pop(common.COMMENTS_GAP, None)
    elif (gaps.get(common.COMMENTS_GAP) or {}).get("reason") != reason:
        fetching.note_gap(gaps, common.COMMENTS_GAP, reason,
                          again=comment_status(info) == "interrupted")
    fetching.set_gaps(info, gaps)


def comment_time(c: dict, day: str) -> dict:
    """The comment's TIME_KEY; one saved without it (before 0.15.8) has its
    time as it is, counted from `day` (the day of the saved comments)."""
    return c.get(common.TIME_KEY) or {"first": {"text": c.get("_time_text") or "", "date": day,
                                                "timestamp": c.get("timestamp")},
                                      "seen": day}


def stamp_comment_times(comments, day: str) -> None:
    """Fresh comments from yt-dlp: each one's TIME_KEY, come on `day`."""
    for c in comments if isinstance(comments, list) else []:
        if isinstance(c, dict):
            c[common.TIME_KEY] = comment_time(
                {k: v for k, v in c.items() if k != common.TIME_KEY}, day)


def last_refresh(info: dict, comments: bool = False) -> dt.date | None:
    """The day of the last --json refresh (that refreshed the comments)."""
    days = [u["date"] for u in info.get(common.UPDATES_KEY) or []
            if u.get("refreshed") and (not comments or "comments" in u)]
    return dt.date.fromisoformat(days[-1]) if days else None


def comments_date(info: dict, archived: dt.date) -> dt.date:
    """The day the comment times ("2 days ago") count from."""
    return last_refresh(info, comments=True) or archived


# --------------------------------------------------------------------------
# The comments as a tree
# --------------------------------------------------------------------------

def chronological(items: list[dict]) -> list[dict]:
    """Stable sort by (estimated) timestamp, keeping the given order on ties.

    YouTube only provides relative times ("2 years ago"), so timestamps are
    coarse. The input order is already correct in most cases; the sort only
    moves items whose coarse time clearly disagrees (e.g. a pinned comment,
    which build_comment_tree() then puts first).
    Missing timestamps inherit the previous item's value.
    """
    keyed = []
    last = float("-inf")
    for item in items:
        ts = first_time(item).get("timestamp")
        if ts is not None:
            last = ts
        keyed.append((last, item))
    keyed.sort(key=lambda pair: pair[0])
    return [item for _, item in keyed]


def first_time(c: dict) -> dict:
    """The time the comment came with the first time: {text, date?, timestamp}
    (its time as it is when saved without TIME_KEY)."""
    return (c.get(common.TIME_KEY) or {}).get("first") or {"text": c.get("_time_text") or "",
                                                           "timestamp": c.get("timestamp")}


def build_comment_tree(comments: list[dict]) -> tuple[list[dict], dict[str, list[dict]]]:
    """Return (top-level comments oldest first, the pinned one first, as on
    YouTube; {parent_id: replies oldest first}). A pinned comment YouTube no
    longer sends (MISSING_SINCE_KEY, after --json refresh) stays in its place
    in time, its mark a trace of the past (the user, 20.11.2026)."""
    ids = {c.get("id") for c in comments}
    roots, children = [], defaultdict(list)
    for c in comments:
        parent = c.get("parent") or "root"
        if parent == "root" or parent not in ids:
            roots.append(c)
        else:
            children[parent].append(c)
    # Top level arrives newest first (comment_sort=new): reverse it.
    roots = chronological(list(reversed(roots)))
    roots.sort(key=lambda c: not (c.get("is_pinned") and not c.get(common.MISSING_SINCE_KEY)))
    # Replies arrive in YouTube's thread order, which is oldest first.
    children = {pid: chronological(items) for pid, items in children.items()}
    return roots, children
