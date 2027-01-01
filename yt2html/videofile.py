"""The video file (--video): the formats YouTube offers and the choice among
them (the quality as an upper limit, the audio tracks), the formats in words
(--video formats), the names of the files beside the page, and the download
itself with the extra audio tracks and the subtitle files.

Of the program's modules it imports common, fetching and transcripts.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
from pathlib import Path

import yt_dlp
from yt_dlp.utils import ISO639Utils

from yt2html import common, fetching, transcripts


# --------------------------------------------------------------------------
# The formats YouTube offers, and the choice among them
# --------------------------------------------------------------------------

VIDEO_CODECS = (("avc1", "h264"), ("av01", "av1"), ("vp09", "vp9"), ("vp9", "vp9"),
                ("hev1", "h265"), ("hvc1", "h265"))
AUDIO_CODECS = (("mp4a", "aac"), ("opus", "opus"))


def codec_name(codec: str | None, names: tuple) -> str | None:
    """'avc1.640028' -> 'h264'; None for 'none' or no codec."""
    codec = (codec or "none").lower()
    if codec == "none":
        return None
    return next((name for prefix, name in names if codec.startswith(prefix)), codec.split(".")[0])


def format_size(info: dict, fmt: dict) -> int | None:
    """Bytes: exact, YouTube's estimate, or from the bitrate and the duration."""
    size = fmt.get("filesize") or fmt.get("filesize_approx")
    if not size and fmt.get("tbr") and info.get("duration"):
        size = fmt["tbr"] * 1000 / 8 * info["duration"]
    return int(size) if size else None


def human_size(size: int | None) -> str:
    """Approximate: "~1.2 GB", "~609 MB", "<1 MB" below one megabyte."""
    if not size:
        return "size unknown"
    if size < 1e6:
        return "<1 MB"
    return f"~{size / 1e9:.1f} GB" if size >= 1e9 else f"~{size / 1e6:.0f} MB"


def video_formats(info: dict) -> tuple[list[dict], list[dict]]:
    """(video-only, audio-only) formats; no DRC (quieter audio) variants.
    Storyboards have neither codec, so they drop out. Combined formats (old
    low-quality mp4) count only when nothing else exists. Premium formats
    (signed in with YouTube Premium) stay; the row marks them."""
    usable = [f for f in info.get("formats") or []
              if "drc" not in str(f.get("format_id") or "")]
    has = lambda f, kind: codec_name(f.get(kind),
                                     VIDEO_CODECS if kind == "vcodec" else AUDIO_CODECS)
    video = [f for f in usable if has(f, "vcodec") and not has(f, "acodec") and f.get("height")]
    audio = [f for f in usable if has(f, "acodec") and not has(f, "vcodec")]
    if not video:
        video = [f for f in usable if has(f, "vcodec") and f.get("height")]
    return video, audio


UNKNOWN_LANGUAGE = "?"   # the key of a track without a language in the data


def audio_language(fmt: dict) -> str:
    return fmt.get("language") or UNKNOWN_LANGUAGE


def track_text(code: str, codec: str | None = None) -> str:
    """A track for a text: "en aac", or only "aac" when the language is unknown."""
    return " ".join(part for part in (None if code == UNKNOWN_LANGUAGE else common.esc(code), codec)
                    if part)


def is_hls(fmt: dict) -> bool:
    """HLS: the video cut into short pieces listed in a playlist (iPhone, Safari).
    It gives no file size, only a declared bitrate, which proved far too high
    (12 times the real average in a test), so the row shows no size for it."""
    return str(fmt.get("protocol") or "").startswith("m3u8")


# The kind of an audio track, as YouTube writes it into each format's address
# ("xtags=acont%3Ddubbed-auto%3Alang%3Dpl"): the names the row shows, in the
# order of its rows. A kind not listed here is shown as YouTube names it.
AUDIO_KINDS = {"original": "original", "dubbed": "dubbed", "dubbed-auto": "auto-dubbed",
               "descriptive": "descriptive"}
AUDIO_ROLES = tuple(AUDIO_KINDS.values())
# A download goes up to this height; the planned default is the best quality
# up to it. Codecs a download takes, in this order (not Premium).
DEFAULT_MAX_HEIGHT = 1080
RULE = (("av1", False), ("h264", False))


def is_premium(fmt: dict) -> bool:
    """Formats YouTube gives only to Premium accounts (e.g. 1080p with a higher
    bitrate); yt-dlp says "Premium" in the format note."""
    return "premium" in (fmt.get("format_note") or "").lower()


def video_key(fmt: dict) -> tuple[str | None, bool]:
    """A video format's column: (codec, Premium)."""
    return codec_name(fmt.get("vcodec"), VIDEO_CODECS), is_premium(fmt)


def track_order(key: tuple) -> tuple:
    """Audio tracks by role (known ones first, in their order), then language."""
    language, role = key
    rank = AUDIO_ROLES.index(role) if role in AUDIO_ROLES else len(AUDIO_ROLES) + (role is None)
    return rank, role or "", language


class FormatChoice:
    """What a download can take from the formats in the data, without any
    presentation: the audio tracks (language, role), the main audio (the
    track that goes into the video), the qualities as YouTube names them,
    and the variants a download can choose (up to DEFAULT_MAX_HEIGHT, the
    first codec of RULE there), best first; the first is the planned
    default. Video formats shows it, --video will take from it."""

    def __init__(self, info: dict):
        self.info = info
        video, audio = video_formats(info)
        # Sizes, the main audio and the variants come from formats with a
        # real size (DASH: one file each); HLS formats are only named.
        self.hls = [f for f in video if is_hls(f)]
        self.video = [f for f in video if not is_hls(f)]
        self.audio = [f for f in audio if not is_hls(f)] or audio
        # A video with a single language has nothing to mark its tracks by:
        # that is the original.
        self._single = len({audio_language(f) for f in self.audio}) == 1
        # No language in the audio formats (a single track): the original
        # language as the transcript knows it (the watch page's default
        # captions for that track), the same guess the Transcript row shows.
        self._inferred = (transcripts.transcript_language(info)
                          if self.audio and all(not f.get("language") for f in self.audio)
                          else None)
        self._has_original = any(fetching.audio_kind(f) == "original"
                                 or f.get("language_preference") == 10 for f in self.audio)
        self.original = next((self.track(f) for f in self.audio
                              if self.role_of(f) == "original"), None)
        if info.get(common.OLANG_KEY):   # --olang: the track in that language is the original
            self.original = next(
                (self.track(f) for f in self.audio
                 if (transcripts.base_language(audio_language(f))
                     == transcripts.base_language(info[common.OLANG_KEY]))
                 and self.role_of(f) != "descriptive"),
                self.original)
        # The main audio: the original (aac, else any codec); else an ordinary
        # track, an audio description only when there is nothing else; never
        # a Premium format.
        regular = [f for f in self.audio if not is_premium(f)]
        first = self.original or (self.track(self.audio[0]) if self.audio else None)
        spoken = [f for f in regular if self.role_of(f) != "descriptive"] or regular
        self.main_audio = (self.audio_for(first, "aac") or self.audio_for(first)
                           or (self.best(spoken) if spoken else None))
        self._audio_bytes = format_size(info, self.main_audio) if self.main_audio else 0
        # Tracks by role (known ones first, in their order), then language;
        # the ones a download can add: an ordinary aac format (m4a), not the
        # track already in the video.
        self.tracks = sorted(set(map(self.track, self.audio)), key=track_order)
        self.in_video = self.track(self.main_audio) if self.main_audio else None
        self.extra = [key for key in self.tracks
                      if key != self.in_video and self.audio_for(key, "aac")]
        # The quality as YouTube names it ("1080p" also for 1920x804 or 1080x1920)
        self._qualities = youtube_qualities(self.video + self.hls)
        self.variants = []
        for height in sorted({self.quality(f) for f in self.video}, reverse=True):
            if height > DEFAULT_MAX_HEIGHT:
                continue
            for fps in sorted({f.get("fps") or 0 for f in self.video
                               if self.quality(f) == height}, reverse=True):
                for key in RULE:
                    pool = [f for f in self.video if self.quality(f) == height
                            and video_key(f) == key and (f.get("fps") or 0) == fps]
                    if pool:
                        fmt = self.best(pool)
                        self.variants.append({
                            "height": height, "fps": fps, "format": fmt, "codec": key[0],
                            "quality": quality_label(height, fps),
                            "parameter": quality_parameter(height, fps),
                            "size": self.with_audio(fmt)})
                        break

    def role_of(self, fmt: dict) -> str | None:
        """YouTube's kind of track; without it, yt-dlp's language preference:
        10 the original, -10 an audio description, the rest dubbed when an
        original is known."""
        kind = fetching.audio_kind(fmt)
        if kind:
            return AUDIO_KINDS.get(kind, kind)
        if fmt.get("language_preference") == 10:
            return "original"
        if fmt.get("language_preference") == -10:
            return "descriptive"
        if self._single:
            return "original"
        return "dubbed" if self._has_original else None

    def track(self, fmt: dict) -> tuple[str, str | None]:
        """An audio format's track: (language, role)."""
        return fmt.get("language") or self._inferred or UNKNOWN_LANGUAGE, self.role_of(fmt)

    def best(self, formats: list[dict]) -> dict:
        """The best of alike formats: the highest frame rate, then the largest."""
        return max(formats, key=lambda f: (f.get("fps") or 0, format_size(self.info, f) or 0))

    def audio_for(self, key, codec: str | None = None, premium: bool = False) -> dict | None:
        """The best format of an audio track, in a codec if given."""
        pool = [f for f in self.audio if self.track(f) == key and is_premium(f) == premium
                and (codec is None or codec_name(f.get("acodec"), AUDIO_CODECS) == codec)]
        return self.best(pool) if pool else None

    def quality(self, fmt: dict) -> int:
        return self._qualities[id(fmt)]

    def with_audio(self, fmt: dict) -> str:
        """The size of a video format together with the main audio."""
        size = format_size(self.info, fmt)
        return human_size(size + (self._audio_bytes or 0) if size else None)


def video_choice(info: dict) -> FormatChoice | None:
    """What a download can take; None when the data has no video or audio formats."""
    video, audio = video_formats(info)
    return FormatChoice(info) if video or audio else None


def video_overview(info: dict) -> dict | None:
    """The formats YouTube offers for this video, as tables: image (quality,
    i.e. height and frame rate, × codecs; sizes with the main audio) and
    languages (audio tracks with the subtitles in their language); the
    planned default (FormatChoice) marked in them; a short summary; whether
    yt-dlp had Deno (a JavaScript runtime) for the full list and was signed
    in. None when there are no formats."""
    choice = video_choice(info)
    if choice is None:
        return None
    downloaded = info.get(common.VIDEO_KEY) or {}   # what --video took: marked yellow
    video, hls, audio = choice.video, choice.hls, choice.audio
    track, best, audio_for, quality = choice.track, choice.best, choice.audio_for, choice.quality
    original, main_audio, with_audio = choice.original, choice.main_audio, choice.with_audio
    known = [(codec, premium) for codec in ("h264", "av1", "vp9", "h265")
             for premium in (False, True)]

    def label(key):
        return common.esc(key[0]) + (" Premium" if key[1] else "")

    def hdr(f):
        return ([common.esc(f["dynamic_range"])]
                if f.get("dynamic_range") not in (None, "SDR") else [])

    def extras(f):  # HLS names: no rows of their own, so the frame rate goes with the name
        return [f"{f['fps']:g} fps"] * ((f.get("fps") or 0) > 30) + hdr(f)

    def ordered(keys):
        return [k for k in known if k in keys] + [k for k in keys if k not in known]

    columns = ordered(list(dict.fromkeys(video_key(f) for f in video)))
    rows, row_of = [], {}   # row_of: (quality, fps) -> row index, DASH rows
    for height in sorted({quality(f) for f in video + hls}, reverse=True):
        # one row per frame rate at this quality (most often just one)
        rates = sorted({f.get("fps") or 0 for f in video if quality(f) == height},
                       reverse=True) or [None]
        for i, fps in enumerate(rates):
            cells, formats = [], {}
            for key in columns:
                pool = [f for f in video if quality(f) == height and video_key(f) == key
                        and (f.get("fps") or 0) == fps]
                if not pool:
                    cells.append(None)
                    continue
                f = formats[key] = best(pool)
                cells.append(", ".join([common.esc(with_audio(f))] + hdr(f)))   # "<1 MB" in HTML
            if hls:
                named = []
                for key in ordered(list(dict.fromkeys(
                        video_key(f) for f in hls if quality(f) == height))):
                    f = best([g for g in hls if quality(g) == height and video_key(g) == key])
                    named.append(" ".join([label(key)] + extras(f)))
                # HLS once per height, in its first row
                cells.append((", ".join(named) or None) if i == 0 else None)
            # the real size of the image: of the row's single-file formats, else HLS
            sized = [f for f in video if quality(f) == height and (f.get("fps") or 0) == fps
                     ] or [f for f in hls if quality(f) == height]
            resolution = ", ".join(dict.fromkeys(f"{f['width']}×{f['height']}" for f in sized
                                                 if f.get("width"))) or None
            selectable = height <= DEFAULT_MAX_HEIGHT and any(k in formats for k in RULE)
            row_of[height, fps] = len(rows)
            rows.append((quality_label(height, fps, selectable), resolution, cells))
    # The variants with their place in the image table; the first is marked.
    variants = [dict(v, row=row_of[v["height"], v["fps"]],
                     column=columns.index((v["codec"], False)))
                for v in choice.variants]
    picks = [(variants[0]["row"], variants[0]["column"])] if variants and main_audio else []
    # What --video downloaded (yellow): its image cell and its audio's cell.
    chosen = [(v["row"], v["column"]) for v in variants
              if (v["format"].get("format_id")
                  == (downloaded.get("video") or {}).get("video_format"))]
    image = {"columns": [label(k) for k in columns] + (["HLS (sizes unknown)"] if hls else []),
             "rows": rows, "picks": picks, "chosen": chosen,
             "audio": (track_text(track(main_audio)[0],
                              codec_name(main_audio.get("acodec"), AUDIO_CODECS))
                       if main_audio else None)}

    tracks = choice.tracks
    audio_keys = [(codec, premium) for premium in (False, True) for codec in ("aac", "opus")
                  if any(audio_for(key, codec, premium) for key in tracks)]

    # The languages table: one row per audio track, with the subtitles joined
    # to it by language; subtitles without a matching audio track get rows of
    # their own. The author's subtitles belong to the video: the row of the
    # same code, else the only row of the same language (an audio description
    # only when nothing else). Automatic ones are made from one audio track's
    # speech ("-orig"): its row by language, the only track of an unknown
    # language, else a row of their own.
    manual = [lang for lang, fmts in (info.get("subtitles") or {}).items()
              if fmts and lang != "live_chat"]
    auto = [lang for lang, fmts in (info.get("automatic_captions") or {}).items() if fmts]
    origs = [lang.removesuffix("-orig") for lang in auto if lang.endswith("-orig")]
    rows_of = [{"key": key, "author": [], "auto": []} for key in tracks]

    def joined(code, unknown_too=False):
        exact = [r for r in rows_of if r["key"][0].lower() == code.lower()]
        same = exact or [
            r for r in rows_of
            if transcripts.base_language(r["key"][0]) == transcripts.base_language(code)]
        found = [r for r in same if r["key"][1] != "descriptive"] or same
        if not found and unknown_too and [r["key"][0] for r in rows_of] == [UNKNOWN_LANGUAGE]:
            found = rows_of
        return found[0] if len(found) == 1 else None

    alone = {}   # subtitle code -> its own row
    for kind, codes in (("author", manual), ("auto", origs)):
        for code in codes:
            row = joined(code, unknown_too=kind == "auto") or alone.setdefault(
                code, {"key": (code, None), "author": [], "auto": [], "alone": True})
            row[kind].append(code)
    with_audio_languages = {transcripts.base_language(r["key"][0]) for r in rows_of}
    original_base = transcripts.base_language(original[0]) if original else None

    def language_order(row):  # languages with audio first (the original's first), then without
        code, role = row["key"]
        base = transcripts.base_language(code)
        rank = (len(AUDIO_ROLES) + 2 if row.get("alone") else
                AUDIO_ROLES.index(role) if role in AUDIO_ROLES else
                len(AUDIO_ROLES) + (role is None))
        return base not in with_audio_languages, base != original_base, base, rank, code

    table_rows = sorted(rows_of + list(alone.values()), key=language_order)
    # subtitles this copy holds (yellow; the user, 29.11.2026): (kind of cell,
    # code) of those the transcript was made from and of the subtitles of
    # their own in its data
    transcript = info.get(common.TRANSCRIPT_KEY) or {}
    taken_subs = set()
    if transcript.get("language") and transcript.get("cues"):
        taken_subs.add(("auto" if transcript.get("kind") == "auto" else "author",
                        transcript["language"]))
    for key, saved_track in (transcript.get("tracks") or {}).items():
        code, kind = transcripts.split_code(key)
        if saved_track.get("cues"):
            taken_subs.add(("author" if kind == "author" else "auto",
                            saved_track.get("language") or code))

    def codes_cell(row, kind):
        return ", ".join(f'<span class="chosen">{common.esc(code)}</span>'
                         if (kind, code) in taken_subs
                         else common.esc(code) for code in row[kind]) or None

    language_rows = []
    for row in table_rows:
        code, role = row["key"]
        known = code != UNKNOWN_LANGUAGE   # unknown: no code, the name "unknown"
        if row.get("alone"):
            cells = [None] * len(audio_keys)
            name = language_name(info, [], code)
        else:
            cells = [
                common.esc(human_size(format_size(info, audio_for(row["key"], codec, premium))))
                if audio_for(row["key"], codec, premium) else None
                for codec, premium in audio_keys]
            name = (language_name(info, [f for f in audio if track(f) == row["key"]], code)
                    if known else "unknown")
        language_rows.append([common.esc(code) if known else None, common.esc(name),
                              common.esc(role) if role else None, *cells,
                              codes_cell(row, "author"), codes_cell(row, "auto")])
    audio_picks = []
    if main_audio:
        key = (codec_name(main_audio.get("acodec"), AUDIO_CODECS), False)
        if key in audio_keys:
            audio_picks.append((table_rows.index(rows_of[tracks.index(track(main_audio))]),
                                audio_keys.index(key)))
    # Machine translation: YouTube's list of target languages from the watch
    # page (given only when the video has subtitles; else yt-dlp's translation
    # entries), but the source language. Without a number, why: no subtitles,
    # YouTube's empty list (nothing to do about it), or no list read (try later).
    listed = info.get(common.TRANSLATIONS_KEY)
    targets = len(listed or [lang for lang in auto if not lang.endswith("-orig")])
    translated = max(targets - 1, 0)
    translation = "machine-translated subtitles: " + (
        f"possible in {translated} other languages for each row with subtitles" if translated
        else "none (no subtitles to translate)" if not (manual or auto)
        else "unknown (not read from YouTube; make the page again later)" if listed is None
        else "unknown (YouTube listed no translation languages)")
    # YouTube's translations in the data (yellow, as one's own below)
    saved = [code for code, entry in transcripts.translations_of(transcript).items()
             if entry.get("cues")]
    if saved:
        translation += "; saved: " + ", ".join(f'<span class="chosen">{common.esc(code)}</span>'
                                               for code in saved)
    # the track in the video and the extra tracks: by their format when the
    # data say which, else (a file only found) the track's aac, as --video takes it
    extra = downloaded.get("extra_audio") or []
    taken = ({(downloaded.get("video") or {}).get("audio_format")}
             | {a.get("audio_format") for a in extra})
    found = {(a["audio"], a.get("role")) for a in extra if not a.get("audio_format")}
    audio_chosen = []
    for f in audio:
        key = (codec_name(f.get("acodec"), AUDIO_CODECS), is_premium(f))
        if ((f.get("format_id") in taken or (track(f) in found and key == ("aac", False)))
                and key in audio_keys):
            audio_chosen.append((table_rows.index(rows_of[tracks.index(track(f))]),
                                 audio_keys.index(key)))
    languages_table = {"columns": [codec + (" Premium" if premium else "")
                                   for codec, premium in audio_keys],
                       "rows": language_rows, "picks": audio_picks, "chosen": audio_chosen,
                       "translation": translation}

    # The summary, short on purpose: the top quality and the original audio's
    # language (the tables tell the rest).
    summary = []
    if video or hls:
        top = max(map(quality, video + hls))
        fps = max((f.get("fps") or 0 for f in video + hls if quality(f) == top), default=0)
        summary.append(f"up to {top}p" + (f", {fps:g} fps" if fps else ""))
    if original and original[0] != UNKNOWN_LANGUAGE:
        summary.append(f"original audio: {common.esc(original[0])}")

    download = info.get(common.DOWNLOAD_KEY) or {}
    deno = download.get("deno")
    # The track in the video (the main audio) and the ones a download can add
    # (aac, m4a), by role, for the console list.
    in_video, extra = choice.in_video, choice.extra
    known = sorted(filter(None, (format_size(info, audio_for(key, "aac")) for key in extra)))
    extra_sizes = list(dict.fromkeys(map(human_size, known)))   # smallest to largest
    return {"image": image, "languages": languages_table,
            "variants": variants, "in_video": in_video,
            "in_video_codec": codec_name(main_audio.get("acodec"), AUDIO_CODECS) if main_audio
            else None,
            "extra_audio": [(key[0], key[1]) for key in extra], "extra_sizes": extra_sizes,
            "subtitles": subtitle_tracks(info),
            "summary": " · ".join(summary),
            "deno": ("yes" if deno else
                     "unknown (data saved by an older version)" if deno is None else
                     "no, so YouTube may have offered more formats than listed"),
            "signed_in": bool(download.get("signed_in"))}


QUALITY_LADDER = (144, 240, 360, 480, 720, 1080, 1440, 2160, 4320)


def quality_from_size(width: int, height: int) -> int:
    """YouTube's name for an image size when no format says it: the shorter
    side, or 9/16 of the longer one when that is more (a frame wider than
    16:9 is named after its width, as YouTube does: 1920x804 is "1080p", and
    so is 1080x1920), to the nearest step of the ladder."""
    size = max(min(width, height), max(width, height) * 9 / 16)
    return min(QUALITY_LADDER, key=lambda step: abs(step - size))


def youtube_qualities(formats: list[dict]) -> dict[int, int]:
    """{id(format): quality}: YouTube's own name from the format note
    ("1080p", "720p60", "1080p Premium"), else the name another format of the
    same size has (HLS formats have no note), else from the size, else the
    height."""
    def noted(f):
        found = re.match(r"(\d{3,4})p", f.get("format_note") or "")
        return int(found.group(1)) if found else None

    by_size = {(f.get("width"), f.get("height")): noted(f) for f in formats if noted(f)}
    result = {}
    for f in formats:
        size = (f.get("width"), f.get("height"))
        result[id(f)] = (noted(f) or by_size.get(size)
                         or (quality_from_size(*size) if all(size) else f["height"]))
    return result


def player_qualities(info: dict) -> dict[str, str]:
    """{"1920x1080": "1080p", ...}: YouTube's names of the image sizes in the
    data, for the player tile (the script reads the size of the video file)."""
    video, _ = video_formats(info)
    qualities = youtube_qualities(video)
    return {f"{f['width']}x{f['height']}": f"{qualities[id(f)]}p"
            for f in video if f.get("width")}   # video formats always have a height


def quality_parameter(height: int, fps: float | None) -> str:
    """The parameter that will choose a quality: "1080p30" ("720p" without
    a frame rate in the data)."""
    return f"{height}p" + (f"{fps:g}" if fps else "")


def quality_label(height: int, fps: float | None, selectable: bool = False) -> str:
    """The quality of a row of the image table ("1080p, 30 fps"), with the
    parameter that will choose it when a download can ("1080p, 30 fps
    (1080p30)"): up to 1080p, with AV1 or H.264. A height offered only as
    HLS (fps None, never selectable) shows alone."""
    label = f"{height}p" + (f", {fps:g} fps" if fps else "")
    return label + (f" ({quality_parameter(height, fps)})" if selectable else "")


QUALITY_WORDS = {"ultralow", "low", "medium", "high"}


def language_name(info: dict, formats: list[dict], code: str) -> str:
    """The English name of an audio track's language: from yt-dlp's format
    note of a single-file format ("English (US) original (default), medium"
    -> "English (US)"; HLS notes are in the track's own language, so not
    used), else from the name of the author's subtitles in that code
    ("Portuguese (Brazil)"), else from YouTube's list of translation
    languages (full code, then the language alone), else the code."""
    for f in formats:
        if is_hls(f):
            continue
        name = re.sub(r"\s+(original|descriptive)\b.*$|\s+\(default\)$", "",
                      (f.get("format_note") or "").split(",")[0]).strip()
        if name and name != code and name.lower() not in QUALITY_WORDS:
            return name
    for f in (info.get("subtitles") or {}).get(code) or []:
        if f.get("name"):
            return f["name"]
    names = info.get(common.TRANSLATIONS_KEY) or {}
    return names.get(code) or names.get(code.split("-")[0]) or code


# --------------------------------------------------------------------------
# The formats in words (--video formats, the notes of a download)
# --------------------------------------------------------------------------

def named_code(code: str) -> str:
    return "unknown language" if code == UNKNOWN_LANGUAGE else code


def formats_day(info: dict) -> str | None:
    """The day saved data got their formats: the last run of --video (it
    saves the list the video was chosen from, with the run's day in
    VIDEO_KEY), else the download."""
    return (info.get(common.VIDEO_KEY) or {}).get("date") or info.get(common.ARCHIVED_KEY)


def format_list(info: dict, saved: bool = False) -> list[str]:
    """The lines --video formats prints for one video: the qualities a
    download can choose (one per line: quality, parameter, codec, size with
    the original audio, the default marked), then the audio: the track in
    the video and those a download can add (m4a, aac), by role. `saved`: the
    data comes from a saved file (--json show:full, which names the day:
    formats_day())."""
    lines = [f"{info.get('title') or info.get('id')} [{info.get('id')}]"]
    overview = video_overview(info)
    if overview is None:
        return lines + [fetching.no_formats_text(info, console=not saved)]
    variants = overview["variants"]
    if variants:
        audio = overview["image"]["audio"]
        lines.append("image (mp4, AV1 else H.264" + (f"; sizes include the audio: {audio}" if audio
                                                     else "") + "):")
        widths = [max(len(v[key]) for v in variants) for key in ("quality", "parameter",
                                                                  "codec", "size")]
        for i, v in enumerate(variants):
            default = "  (default)" if i == 0 and overview["image"]["picks"] else ""
            lines.append(f"  {v['quality']:<{widths[0]}}  "
                         f"{'(' + v['parameter'] + ')':<{widths[1] + 2}}  "
                         f"{v['codec']:<{widths[2]}}  {v['size']:>{widths[3]}}{default}")
    else:
        lines.append("image: nothing a download can take (no av1 or h264 up to 1080p)")
    lines += audio_lines(overview) if overview["in_video"] else ["audio: none"]
    tracks = overview["subtitles"]
    if not tracks["author"] and not tracks["auto-generated"]:
        return lines + ["subtitles: none"]
    return lines + ["subtitles (srt):"] + [f"  {SUB_KIND_TEXT[kind]}: {', '.join(tracks[kind])}"
                                           for kind in ("author", "auto-generated") if tracks[kind]]


def audio_lines(overview: dict) -> list[str]:
    """The audio block of --video formats: the track in the video and those
    a download can add (with a main audio only)."""
    in_video, extra, sizes = overview["in_video"], overview["extra_audio"], overview["extra_sizes"]
    lines = []
    each = None
    if sizes:  # one size, or a range: "~60–70 MB", "~900 MB–1.1 GB"
        low, high = sizes[0], sizes[-1]
        same_unit = low.split()[-1] == high.split()[-1]
        each = low if low == high else (
            f"{low.split()[0] if same_unit else low}–{high.lstrip('~')}")
    # Like the image: container and codec of what is in the video, then after
    # a semicolon the extra tracks a download can add (m4a, aac), if any. A
    # track a download can add is an ordinary one, so there is a main audio.
    header = f"mp4, {overview['in_video_codec']}"
    if extra:
        header += "; extra tracks m4a, aac" + (f", {each} each" if each else "")
    lines.append(f"audio ({header}):")
    lines.append(f"  in the video: {named_code(in_video[0])}"
                 + (f" ({in_video[1]})" if in_video[1] else ""))
    return lines + [f"  {line}" for line in extra_track_lines(extra)]


def extra_track_lines(extra: list) -> list[str]:
    """The tracks a download can add, one line per role: "auto-dubbed: ar, bn, …"."""
    return [f"{role or 'tracks'}: " + ", ".join(named_code(code) for code, r in extra if r == role)
            for role in dict.fromkeys(role for _, role in extra)]


# --------------------------------------------------------------------------
# The files beside the page, by their names
# --------------------------------------------------------------------------

VIDEO_FILE_EXTENSIONS = tuple(f".{ext}" for ext in common.VIDEO_EXTENSIONS)


# "Title [id].f399.mp4": one format of an unfinished --video download;
# "Title [id].temp.mp4" (or ".pl.dubbed.temp.m4a"): yt-dlp's file of a
# merge or fix-up that did not finish (prepend_extension(…, "temp"); left
# behind on Ctrl+C or a full disk, cut short). Neither is a finished file.
FORMAT_PART_RE = re.compile(r"\.(f[0-9][^.]*|temp)\.[^.]+$")


def video_files(folder: Path, ident: str | None) -> list[Path]:
    """The finished video files with the video's id in their name, sorted by
    name (files_with_id()): not the formats or the temporary file of an
    unfinished --video download (FORMAT_PART_RE).
    The page and the index take the same files."""
    return [p for p in common.files_with_id(folder, ident, VIDEO_FILE_EXTENSIONS)
            if not FORMAT_PART_RE.search(p.name)]


def video_files_for(info: dict, folder: Path) -> list[str]:
    """Video files next to the page with the video's id in their name, found
    when the page is built: the page tries them first, so a renamed video is
    found too (the browser itself cannot look into the folder)."""
    files = video_files(folder, info.get("id"))
    if len(files) > 1:
        common.log(f"Note: several videos for [{info.get('id')}] in {folder}: "
                   + ", ".join(p.name for p in files) + f"; the page tries {files[0].name} first")
    return [p.name for p in files]


def audio_suffix(key: tuple) -> str:
    """The ending of an extra track's file: ".pl.dubbed.m4a" (code and role,
    so a language with two versions gives two files; without a role only the
    code)."""
    code, role = key
    return f".{code}{'.' + role if role else ''}.m4a"


def audio_files_for(info: dict, folder: Path) -> dict:
    """The files of the extra tracks in the data, found next to the page
    when it is built: {(code, role): file name}."""
    found = {}
    for track in (info.get(common.VIDEO_KEY) or {}).get("extra_audio") or []:
        key = (track["audio"], track.get("role"))
        path = common.file_by_suffix(folder, info.get("id"), audio_suffix(key), "audio files")
        if path:
            found[key] = path.name
    return found


_NAMING_YDL = None  # one quiet instance, only for building file names


def output_path(info: dict, output_dir: Path) -> Path:
    """File name built by yt-dlp's own sanitizer, so it matches the video file."""
    global _NAMING_YDL
    if _NAMING_YDL is None:
        _NAMING_YDL = yt_dlp.YoutubeDL({"quiet": True})
    name = _NAMING_YDL.prepare_filename({**info, "ext": "html"}, outtmpl=common.OUTPUT_TEMPLATE)
    return output_dir / Path(name).name


def video_names(info: dict) -> list[str]:
    """Base names a downloaded video file may have, besides the page's own:
    yt-dlp's default name "Title [id]" (as the page was named originally)."""
    try:
        return [Path(output_path(info, Path("."))).stem]
    except Exception:
        return []


# --------------------------------------------------------------------------
# The video file itself: the formats fetched, the download
# --------------------------------------------------------------------------

def note_no_formats(info: dict, said: list[str]) -> None:
    """Fetched data without video or audio formats: YouTube's reason and the
    day (NO_FORMATS_KEY)."""
    if video_choice(info) is None:
        reason = next((text for text in said if text), None)   # (yt-dlp says one)
        info[fetching.NO_FORMATS_KEY] = {"date": dt.date.today().isoformat(),
                                         **({"message": reason} if reason else {})}


def fetch_formats(url: str, args: argparse.Namespace) -> dict:
    """Only the video's data, for --video formats: no comments, no watch page.
    Notes, like fetch_info(), whether Deno was there and whether signed in."""
    opts = {"skip_download": True, "noplaylist": True, "extract_flat": "in_playlist",
            "ignore_no_formats_error": True, "noprogress": True, "quiet": True,
            "format": fetching.NO_MERGE_FORMAT}
    if args.cookies:
        opts["cookiesfrombrowser"] = fetching.cookies_spec(args.cookies)
    with yt_dlp.YoutubeDL(opts) as ydl:
        seen, said = fetching.watch_bot_check(ydl), fetching.watch_no_formats(ydl)
        info = ydl.sanitize_info(ydl.extract_info(url, download=False))
        download = fetching.download_record(ydl, args)
    fetching.note_bot_check(info, seen, args)
    note_no_formats(info, said)
    if getattr(args, "olang", None):
        info[common.OLANG_KEY] = args.olang
    info[common.DOWNLOAD_KEY] = download
    return info


class VideoSkipped(Exception):
    """The video cannot be taken (no ffmpeg, no formats, nothing in the
    limit): the page stays, the reason is told, the run goes on. `keys`:
    what --video asked for and does not get ("video", "audio de"), noted in
    NOT_SAVED_KEY when the data are saved; `again`: whether the same command
    may get it later."""

    def __init__(self, message: str, keys: tuple = (), again: bool = True,
                 note: str | None = None, comma: bool = False):
        super().__init__(message)
        self.keys, self.again = tuple(keys), again
        # the note's words (else the first sentence), and whether the console
        # joins it with a comma ("Video skipped, YouTube sent no …: …")
        self.note, self.comma = note, comma


class PartlyDownloaded(Exception):
    """The connection was lost after --video downloaded something for the
    video: `result`, `formats` and `cause` for take_video(), which records
    what is there before the run stops (review A4)."""

    def __init__(self, result: dict, formats: list | None, cause: Exception):
        super().__init__(str(cause))
        self.result, self.formats, self.cause = result, formats, cause


def audio_gap_key(code: str, role: str | None) -> str:
    """The key in NOT_SAVED_KEY of an extra audio track asked for, in the
    words of --video ("audio pl", "audio pl.dubbed")."""
    return f"audio {code}" + (f".{role}" if role else "")


def video_gaps(gaps: dict, changes: dict, ovr: bool) -> dict:
    """NOT_SAVED_KEY after a run of --video: `changes` (download_video()'s
    "_gaps") applied to `gaps`; with "ovr" (all downloaded anew) the old
    notes of --video go first. A note given again with the same reason
    keeps its first day."""
    gaps = {key: entry for key, entry in gaps.items()
            if not (ovr and key.partition(" ")[0] in ("video", "audio"))}
    for key, entry in changes.items():
        if entry is None:
            gaps.pop(key, None)
        elif (gaps.get(key) or {}).get("reason") != entry["reason"]:
            gaps[key] = entry
    return gaps


# How to install what --video needs, per system.
INSTALL_HINTS = {
    "ffmpeg": {"win32": "winget install --id Gyan.FFmpeg -e, then open a new terminal",
               "darwin": "brew install ffmpeg",
               "linux": "your package manager, e.g. sudo apt install ffmpeg"},
    "deno": {"win32": "winget install DenoLand.Deno", "darwin": "brew install deno",
             "linux": "curl -fsSL https://deno.land/install.sh | sh"},
}
YT_DLP_MAX_AGE_DAYS = 60     # older: a note before the download
PAUSE_SECONDS = (5, 15)      # between videos of a run, chosen at random


def install_hint(program: str) -> str:
    hints = INSTALL_HINTS[program]
    return hints.get(sys.platform, hints["linux"])


def yt_dlp_age(version: str, today: dt.date | None = None) -> int | None:
    """Days since the yt-dlp release (its version is a date, "2026.10.26",
    sometimes with a fourth part); None if the version is not a date."""
    try:
        released = dt.date(*map(int, version.split(".")[:3]))
    except (TypeError, ValueError):
        return None
    return ((today or dt.date.today()) - released).days


def yt_download(info: dict, opts: dict) -> None:
    """Let yt-dlp download (and merge) the formats `opts` names, from data
    fetched seconds before (as yt-dlp does with --load-info-json)."""
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.process_ie_result(json.loads(json.dumps(info)), download=True)


def choose_variant(choice: FormatChoice, spec: dict) -> dict | None:
    """The best variant within the --video limit (height, and frame rate if
    given); the limit is an upper bound, not an exact match."""
    return next((v for v in choice.variants
                 if (spec["height"] is None or v["height"] <= spec["height"])
                 and (spec["fps"] is None or v["fps"] <= spec["fps"])), None)


def limit_text(spec: dict) -> str:
    if spec["height"] is None:
        return f"{DEFAULT_MAX_HEIGHT}p"
    return f"{spec['height']}p" + (str(spec["fps"]) if spec["fps"] else "")


def described(entry: dict, earlier: list, *same: str) -> dict:
    """A file found next to the page, with what earlier saved data say about
    it (when it was downloaded, from which format) if they describe the same
    file: the same size and the same `same` fields (code and role, code and
    kind). Its name is the current one."""
    for old in earlier:
        if (old.get("date") and old.get("size") == entry["size"]
                and all(old.get(key) == entry.get(key) for key in same)):
            return {**old, **entry}
    return entry


def download_video(source: str, args: argparse.Namespace, page: Path,
                   notes: set, page_info: dict | None = None,
                   previous: dict | None = None,
                   page_made: bool = False) -> tuple[dict, list | None, bool]:
    """--video for one video whose page is `page`: a fresh list of formats
    (the addresses in older data expire), the variant within the limit
    (FormatChoice), checks, then yt-dlp downloads and merges it into an mp4
    named like the page; then the extra audio tracks. Files already
    next to the page (by the video's id and their ending, whatever the rest
    of the name) are kept, unless `again`, and described too, with the
    details `previous` (the saved data's VIDEO_KEY) gives for the same file.
    Returns the result (VIDEO_KEY), the fresh list of formats (None when none
    was needed) and whether anything was downloaded; the result's "_gaps"
    (not saved as it is) are the changes to NOT_SAVED_KEY: a track not
    offered or not downloaded noted ({reason, date, again}), one there now
    None (its note goes). A track that fails is told and the others go on
    (review A4: one failure lost the record of all). Raises VideoSkipped
    when the video cannot be taken, PartlyDownloaded when the connection is
    lost after something was downloaded; yt-dlp's other errors pass on.
    `notes` keeps the notes told once per run. `page_made`: whether the page
    is made now (saved data put aside by --json add with nothing missing are
    `page_info` for a page left as it is)."""
    spec = {**args.video, "audio": tracks_to_ask(args, page_info)}
    folder = page.parent
    ident = common.video_id_from_url(source) or source_id(page)
    previous = previous or {}
    today = dt.date.today().isoformat()
    result = {"date": today, "parameters": spec["text"]}
    new = False
    existing = video_files_for({"id": ident}, folder)
    take_image = not existing or spec["ovr"]
    if not take_image:
        common.log(f"Video skipped (file exists): {folder / existing[0]}. "
                   'Add "ovr" to --video to download it again.')
        old = previous.get("video")
        result["video"] = described({"file": existing[0],
                                     "size": (folder / existing[0]).stat().st_size},
                                    [old] if old else [])
        if not spec["audio"]:
            result["_gaps"] = {common.VIDEO_GAP: None}   # the file is there: its note goes
            return result, None, False
        # a page left as it is (not made now; also --json add with nothing
        # missing in the data, until 0.16.8 asked for every video's formats)
        # with every track asked for already here too: nothing to ask YouTube,
        # so the next video need not wait either (a page made now takes the
        # fresh list, which tells which formats the files came from)
        audio_files = files_at_hand(folder, ident, spec) if not page_made else None
        if audio_files is not None:
            for (code, role), path in audio_files:
                common.log(f'Audio skipped (file exists): {path}. Add "ovr" to --video to download '
                           'it again.')
            result["_gaps"] = {common.VIDEO_GAP: None, **{audio_gap_key(code, role): None
                                                          for code, role, _ in spec["audio"]}}
            result["extra_audio"] = [
                described({"audio": code, "role": role, "file": path.name,
                           "size": path.stat().st_size},
                          previous.get("extra_audio") or [], "audio", "role")
                for (code, role), path in audio_files]
            return result, None, False
    # what this run asks for, noted when it cannot be taken (VideoSkipped)
    asked_keys = (((common.VIDEO_GAP,) if take_image else ())
                  + tuple(audio_gap_key(code, role) for code, role, _ in spec["audio"]))
    # ffmpeg joins image and sound and fixes m4a
    if (take_image or spec["audio"]) and not shutil.which("ffmpeg"):
        raise VideoSkipped(f"ffmpeg not found (it joins image and sound). "
                           f"Install it: {install_hint('ffmpeg')}.", asked_keys)
    if "deno" not in notes and not shutil.which("deno"):
        notes.add("deno")
        common.log("Note: no JavaScript runtime (Deno) found, so YouTube may offer fewer formats. "
                   f"Install it: {install_hint('deno')}")
    age = yt_dlp_age(yt_dlp.version.__version__)
    if "yt-dlp" not in notes and age is not None and age > YT_DLP_MAX_AGE_DAYS:
        notes.add("yt-dlp")
        common.log(f"Note: yt-dlp {yt_dlp.version.__version__} is {age} days old; if the download "
                   "fails, update: uv tool upgrade yt-video-archiver")
    fetching.taking(args, ident)
    common.log("Video: fetching the current list of formats...")
    notes.add("requested")   # the next video waits a moment first
    # by the id: the source may be a saved data file (--json add)
    fresh = fetch_formats(f"{common.YOUTUBE}/watch?v={ident}", args)
    # the page's data (made now) knows the transcript's track and YouTube's
    # translation languages; the fresh list has neither
    data = transcripts.with_page_choices(fresh, page_info)
    choice = video_choice(data)
    if choice is not None and data.get(common.OLANG_KEY) and transcripts.base_language(
            (choice.original or ("",))[0]) != transcripts.base_language(data[common.OLANG_KEY]):
        common.log(f"  Note: no audio track in '{data[common.OLANG_KEY]}' (--olang); the video's "
                   "own audio is taken.")
    if choice is None:   # (the saved data keep their formats, and their reason)
        said = fetching.no_formats_text(fresh, console=True)
        raise VideoSkipped(said, asked_keys, note=said.split(". This usually")[0], comma=True)
    variant = choose_variant(choice, spec)
    audio = choice.main_audio
    if take_image and (not variant or not audio):
        raise VideoSkipped(f"no AV1 or H.264 image up to {limit_text(spec)} "
                           "(see Video formats on the page)." if not variant else
                           "no audio track in the list.", asked_keys, again=variant is not None)

    def options(fmt: str, name: str) -> dict:
        opts = {"format": fmt, "merge_output_format": "mp4",
                "outtmpl": {"default": str(folder / name.replace("%", "%%")) + ".%(ext)s"},
                "overwrites": spec["ovr"], "noplaylist": True,
                "quiet": True, "noprogress": False}
        if args.cookies:
            opts["cookiesfrombrowser"] = fetching.cookies_spec(args.cookies)
        return opts

    failures = 0
    image_failure = None
    if take_image:
        audio_codec = codec_name(audio.get("acodec"), AUDIO_CODECS)
        audio_code = choice.track(audio)[0]
        common.log(f"Video: {variant['quality']} {variant['codec']} + "
                   f"{track_text(audio_code, audio_codec)}, mp4, {variant['size']}")
        # ovr: into the mp4 that is there, whatever its name (the parameter "ovr")
        target = next((folder / name for name in existing if name.lower().endswith(".mp4")),
                      folder / f"{page.stem}.mp4")
        try:
            yt_download(fresh, options(f"{variant['format']['format_id']}+{audio['format_id']}",
                                       target.stem))
            into_name(target)
        except Exception as error:
            missing = fetching.server_not_found(error)   # one server, not the connection
            if missing is None and fetching.no_connection(error):
                raise   # nothing new yet: the video and the files after it as they were
            # the video file did not come: noted, the extra tracks go on
            image_failure = missing or (fetching.failure_reason(error) if isinstance(
                error, yt_dlp.utils.DownloadError) else fetching.error_line(error))
            common.log(f"Video FAILED: {image_failure}. "
                       + ("The extra audio tracks go on; run" if spec["audio"] else
                          "The page is saved; run") + " the same command again to retry.")
            failures += 1
        else:
            size = target.stat().st_size
            common.log(f"Saved video: {target} ({human_size(size).lstrip('~')})")
            result["_image_new"] = True   # told to take_video(), not saved
            result["video"] = {"file": target.name, "size": size, "date": today,
                               "quality": variant["quality"], "codec": variant["codec"],
                               "video_format": variant["format"]["format_id"],
                               "audio": None if audio_code == UNKNOWN_LANGUAGE else audio_code,
                               "audio_codec": audio_codec, "audio_format": audio["format_id"]}
            image_failure = None
            new = True
    # The extra audio tracks: separate m4a files, each on its own.
    wanted, messages, asked, absent = resolve_audio(choice, spec["audio"])
    if messages:
        common.log("Audio: " + "; ".join(messages) + ".")
        common.log("  Tracks to add: " + ("; ".join(extra_track_lines(choice.extra)) or "none"))
    gaps = result["_gaps"] = {key: None for key in asked.values()}   # there unless told
    gaps[common.VIDEO_GAP] = None   # the video file there (downloaded now, or before)
    if image_failure:
        fetching.note_gap(gaps, common.VIDEO_GAP, image_failure, again=True)
    for key in absent:
        fetching.note_gap(gaps, key, "YouTube offers no such audio track", again=False)
    extra = []
    for number, key in enumerate(wanted):
        fmt = choice.audio_for(key, "aac")
        there = common.file_by_suffix(folder, ident, audio_suffix(key), "audio files")
        name = there or audio_name(page, key)
        entry = {"audio": key[0], "role": key[1], "file": name.name}
        if there and not spec["ovr"]:
            common.log(f'Audio skipped (file exists): {name}. Add "ovr" to --video to download '
                       'it again.')
            extra.append(described({**entry, "size": name.stat().st_size},
                                   previous.get("extra_audio") or [], "audio", "role"))
            continue
        common.log(f"Audio: {key[0]}" + (f" ({key[1]})" if key[1] else "")
                   + f", m4a, {human_size(format_size(fresh, fmt))}")
        try:
            yt_download(fresh, options(fmt["format_id"], name.stem))
            into_name(name)
        except Exception as error:
            missing = fetching.server_not_found(error)   # one server, not the connection
            reason = missing or fetching.failure_reason(error)
            if missing is None and fetching.no_connection(error):
                for left in wanted[number:]:   # this one and those after it
                    fetching.note_gap(gaps, asked[left], "no connection", again=True)
                if extra:
                    result["extra_audio"] = extra
                if not new:
                    raise
                raise PartlyDownloaded(result, fresh.get("formats"), error) from error
            common.log(f"Audio FAILED: {key[0]}" + (f" ({key[1]})" if key[1] else "")
                       + f": {reason}. The other files go on; run the same command again to retry.")
            fetching.note_gap(gaps, asked[key], reason, again=True)
            failures += 1
            continue
        size = name.stat().st_size
        common.log(f"Saved audio: {name} ({human_size(size).lstrip('~')})")
        extra.append({**entry, "size": size, "date": today, "audio_format": fmt["format_id"]})
        new = True
    if extra:
        result["extra_audio"] = extra
    if failures:
        result["_failures"] = failures   # told to the run, not saved
    return result, fresh.get("formats"), new


def into_name(target: Path) -> None:
    """yt-dlp writes the ending in lower case; where the system tells case
    apart, the new file takes the name of the one that was there
    ("Film [id].MP4"), so it replaces it (review F1)."""
    written = target.with_suffix(target.suffix.lower())
    # (the same file where case does not count, as on Windows: nothing to do)
    if written.is_file() and not (target.is_file() and os.path.samefile(written, target)):
        os.replace(written, target)


AUDIO_PRIORITY = ("dubbed", "auto-dubbed")   # audio:CODE without a role, in this order


def audio_rank(key: tuple) -> tuple:
    """audio:CODE without a role: the order of the tracks that fit (code,
    role): dubbed, then auto-dubbed, then other kinds; a regional variant each
    time by code. The same in the list of formats and in the folder."""
    code, role = key[0], key[1]
    return (AUDIO_PRIORITY.index(role) if role in AUDIO_PRIORITY else len(AUDIO_PRIORITY),
            code)


def recognised_code(code: str, known: set) -> bool:
    """A language code that exists: one in the video's data, an ISO 639-1
    code (yt-dlp's table: "pl", "iw"; not "jp"), or any three-letter one
    ("fil", "yue": too many to check)."""
    base = transcripts.base_language(code)
    return (base in {transcripts.base_language(k) for k in known} or len(base) == 3
            or ISO639Utils.short2long(base) is not None)


def resolve_audio(choice: FormatChoice, requests: list) -> tuple[list, list[str], dict, list]:
    """The extra tracks the audio: parameters ask for, messages for the rest,
    the key in NOT_SAVED_KEY of the request behind each track found or already
    in the video ({track: key}), and those of the tracks not offered. A code
    matches exactly, else by language when it has no region ("de" finds
    "de-DE"; "de-AT" does not); without a role: dubbed, then auto-dubbed, then
    other kinds, never an audio description (a regional variant each time: the
    first by role, then code); with a role exactly that one (the four known
    ones, or a kind this video has). Only tracks with an ordinary aac format
    can be added; each once."""
    roles = set(AUDIO_ROLES) | {role for _, role in choice.tracks if role}
    found, messages, asked, keys, absent = [], [], {}, {}, []
    for code, role, text in requests:
        # the code is written the usual way (standard_code()), as in the data;
        # a code with a region never equals a bare language, so "de-AT" stays
        same = ([key for key in choice.tracks if key[0] == code]
                or [key for key in choice.tracks if transcripts.base_language(key[0]) == code])
        if role and role not in roles:
            messages.append(f'"{text}" not recognised')
            continue
        if role:
            fits = [key for key in same if key[1] == role]
        else:
            fits = sorted((key for key in same if key[1] != "descriptive"), key=audio_rank)
        if fits and fits[0] == choice.in_video:
            messages.append(f'"{text}" is already in the video')
            keys.setdefault(fits[0], audio_gap_key(code, role))
        elif not fits or fits[0] not in choice.extra:
            messages.append(f'"{text}" not available')
            absent.append(audio_gap_key(code, role))
        elif fits[0] in asked:   # "de" and "de-DE": one track
            messages.append(f'"{text}" gives the same track as "{asked[fits[0]]}"; taken once')
        else:
            found.append(fits[0])
            asked[fits[0]] = text
            keys[fits[0]] = audio_gap_key(code, role)
    return found, messages, keys, absent


# The video's own subtitles as --video formats lists them (what --transcript
# CODE.author and CODE.auto-generated take).
SUB_KIND_TEXT = {"author": "by the author", "auto-generated": "auto-generated"}


def timedtext_url(formats: list[dict]) -> str | None:
    """A subtitles track's address on YouTube's subtitles service (fetched as
    json3, and the SRT file made from it). Entries that are HLS playlists
    (yt-dlp lists some as automatic captions) are left out."""
    for fmt in formats:
        if "/api/timedtext" in str(fmt.get("url") or ""):
            return fmt["url"]
    return None


def subtitle_tracks(info: dict) -> dict:
    """The subtitles a download can take: {"author": {code: url},
    "auto-generated": {code: url}} (automatic ones: yt-dlp's "-orig" tracks,
    made from one audio track's speech), SRT addresses only, by code."""
    # (live chat replays have no subtitles address, so they drop out too)
    author = {code: timedtext_url(fmts) for code, fmts in (info.get("subtitles") or {}).items()
              if fmts}
    auto = {code.removesuffix("-orig"): timedtext_url(fmts)
            for code, fmts in (info.get("automatic_captions") or {}).items()
            if code.endswith("-orig") and fmts}
    return {"author": {c: u for c, u in sorted(author.items()) if u},
            "auto-generated": {c: u for c, u in sorted(auto.items()) if u}}


def tracks_to_ask(args: argparse.Namespace, page_info: dict | None) -> list:
    """The audio: parameters of --video without the tracks the saved data note
    as not on YouTube: --json add does not ask for them again, as for captions
    (the user, 01.01.2027; until 0.18.1 it asked each time); --json refresh
    and ovr do."""
    gaps = (page_info or {}).get(common.NOT_SAVED_KEY) or {}
    asked = []
    for code, role, text in args.video["audio"]:
        key = audio_gap_key(code, role)
        entry = gaps.get(key)
        if (entry and not entry.get("again") and not args.video["ovr"]
                and not args.refresh_json):
            track = key.partition(" ")[2]
            common.log(f"No extra audio {track} ({entry['reason']}); not asked for again "
                       f"(--json refresh --video audio:{track} asks).")
        else:
            asked.append((code, role, text))
    return asked


def files_at_hand(folder: Path, ident: str | None, spec: dict) -> list | None:
    """The files next to the page for every audio: parameter, found without
    the list of formats: [((code, role), path)], or None when one is missing
    (then the list decides). A file counts by its ending after "[id]"
    ("[id].pl.dubbed.m4a"): its code as resolve_audio() matches it (exact,
    else a bare language finds a regional code), its role as asked; without
    one, any track but an audio description."""
    def endings(extension: str) -> list[tuple[str, str | None, Path]]:
        found = []
        for path in common.files_with_id(folder, ident, (extension,)):
            if FORMAT_PART_RE.search(path.name):   # a part of an unfinished download
                continue
            parts = path.name[path.name.rindex(f"[{ident}]") + len(ident) + 2:].split(".")
            if len(parts) in (3, 4) and common.LANGUAGE_CODE.fullmatch(parts[1]):
                found.append((parts[1], parts[2] if len(parts) == 4 else None, path))
        return found

    def first(found, code, fits):
        same = ([f for f in found if f[0] == code]
                or [f for f in found if transcripts.base_language(f[0]) == code])
        # in resolve_audio()'s order (by name, ".auto-dubbed" came before ".dubbed")
        same = sorted((f for f in same if fits(f[1])), key=audio_rank)
        return same[0] if same else None

    audio = []
    tracks = endings(".m4a")
    for code, role, _ in spec["audio"]:
        hit = first(tracks, code, (lambda r: r == role) if role else
                    (lambda r: r != "descriptive"))
        if not hit:
            return None
        if hit[2] not in [path for _, path in audio]:
            audio.append(((hit[0], hit[1]), hit[2]))
    return audio


def audio_name(page: Path, key: tuple) -> Path:
    """An extra track's file: "Title [id].pl.auto-dubbed.m4a"."""
    return page.parent / (page.stem + audio_suffix(key))


def source_id(page: Path) -> str | None:
    """The video id in a page's name ("Title [ID].html")."""
    found = re.search(r"\[([A-Za-z0-9_-]{11})\]", page.name)
    return found.group(1) if found else None


def standard_code(code: str) -> str:
    """A language code in the usual notation, as YouTube writes it: "PT-br"
    -> "pt-BR", "zh-hans" -> "zh-Hans" (language lower case, region upper
    case, script capitalised). Option values ignore the case of letters."""
    language, *rest = code.split("-")
    return "-".join([language.lower()] + [part.upper() if len(part) == 2 else
                                          part.capitalize() for part in rest])
