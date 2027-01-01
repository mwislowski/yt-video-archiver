"""The transcript of a video: the caption track it is taken from and the
original language, the captions as downloaded (the original, translations,
subtitles of their own), the sources a command names and the versions a page
shows of them, the notes of what YouTube kept back.

Of the program's modules it imports common and fetching.
"""

from __future__ import annotations

import json
import random
import re
import time
import urllib.parse
from pathlib import Path

import yt_dlp

from yt2html import common, fetching


# --------------------------------------------------------------------------
# The caption track and the original language
# --------------------------------------------------------------------------

def base_language(code: str | None) -> str:
    """'en-US' -> 'en'; also strips yt-dlp's '-orig' suffix."""
    return (code or "").removesuffix("-orig").split("-")[0].lower()


# What the watch page tells about the transcript's track and languages; a
# fresh list of formats (yt-dlp alone) has none of it.
PAGE_CHOICE_KEYS = (common.CAPTION_KEY, common.ORIGINAL_AUDIO_KEY, common.TRANSLATIONS_KEY,
                    common.OLANG_KEY)


def with_page_choices(fresh: dict, page: dict | None) -> dict:
    """Fresh yt-dlp data with the watch page's PAGE_CHOICE_KEYS from `page`
    (saved data, or the page's data made now), for choosing the transcript's
    track and language as the page did."""
    data = {**fresh, **{key: (page or {}).get(key) for key in PAGE_CHOICE_KEYS}}
    # --olang now wins
    data[common.OLANG_KEY] = fresh.get(common.OLANG_KEY) or (page or {}).get(common.OLANG_KEY)
    if not data[common.OLANG_KEY]:
        del data[common.OLANG_KEY]
    return data


def marked_original_language(info: dict) -> str | None:
    """The language of the audio marked as the original: in yt-dlp's formats
    (language preference 10, or YouTube's kind in the format's address,
    audio_kind()), else on the watch page (ORIGINAL_AUDIO_KEY: yt-dlp can get
    no audio tracks at all, e.g. when YouTube asks to confirm one is not a
    bot, imRB4Y2ShoM 23.11.2026). A video with one audio language has no
    such mark."""
    for fmt in info.get("formats") or []:
        if fmt.get("language") and (fmt.get("language_preference") == 10
                                    or fetching.audio_kind(fmt) == "original"):
            return fmt["language"]
    return info.get(common.ORIGINAL_AUDIO_KEY)


def original_uncertain(info: dict) -> bool:
    """Whether the original language is a guess that may be a dub's: no audio
    is marked as the original (marked_original_language()), and YouTube
    recognised speech in more than one language (several "-orig" automatic
    captions: the video has dubs). Then the transcript's language is that of
    the captions the watch page opens with, which may be a dub's."""
    if info.get(common.OLANG_KEY):   # set with --olang: no guess
        return False
    origs = [lang for lang, fmts in (info.get("automatic_captions") or {}).items()
             if fmts and lang.endswith("-orig")]
    return len(origs) > 1 and not marked_original_language(info)


def original_audio_language(info: dict) -> str | None:
    """Original audio language (the audio marked "original" in the formats or
    on the watch page, else yt-dlp's language of the video)."""
    return marked_original_language(info) or info.get("language")


def transcript_language(info: dict) -> str | None:
    """The video's original language for the transcript: the watch page's
    default track, else yt-dlp's original audio, else a single "-orig" track.
    The page's default follows the audio it starts with, which for a viewer
    in another language can be a dub (8etkFuBLGZ0, 20.11.2026: Polish
    original, an English auto-dub, the English one's captions as default for
    yt-dlp's English request); so an audio marked as the original in another
    language wins (marked in yt-dlp's formats, else on the watch page)."""
    if info.get(common.OLANG_KEY):   # --olang: the user knows best
        return info[common.OLANG_KEY]
    auto = [lang for lang, fmts in (info.get("automatic_captions") or {}).items() if fmts]
    origs = [lang for lang in auto if lang.endswith("-orig")]
    default = (info.get(common.CAPTION_KEY) or {}).get("language")
    marked = marked_original_language(info)
    if marked and base_language(default) != base_language(marked):
        return marked
    return (default or original_audio_language(info)
            or (origs[0].removesuffix("-orig") if len(origs) == 1 else None))


def choose_caption_track(info: dict) -> tuple[str, str, list[dict]] | None:
    """Pick the track YouTube's transcript panel shows by default.

    Preferred: the track the watch page names as default for the original
    audio (see default_caption_track). Otherwise: author subtitles in the
    original audio language, then automatic captions of that language, then
    any author subtitles. Without page data or yt-dlp's audio languages, a
    single "-orig" track gives the language. Auto-dubbed videos have
    automatic captions for every dubbed language, each marked "-orig" by
    yt-dlp, so the language must come from the original audio, not from the
    "-orig" mark.
    Returns (kind, language code, formats) or None.
    """
    manual = {lang: fmts for lang, fmts in (info.get("subtitles") or {}).items()
              if lang != "live_chat" and fmts}
    auto = {lang: fmts for lang, fmts in (info.get("automatic_captions") or {}).items() if fmts}

    def find_manual(language):
        exact = [lang for lang in manual if lang.lower() == language.lower()]
        same = [lang for lang in manual if base_language(lang) == base_language(language)]
        lang = (exact or same or [None])[0]
        return ("manual", lang, manual[lang]) if lang else None

    def find_auto(language):
        for lang in (f"{language}-orig", f"{base_language(language)}-orig",
                     language, base_language(language)):
            if auto.get(lang):
                return ("auto", lang.removesuffix("-orig"), auto[lang])
        return None

    default = info.get(common.CAPTION_KEY) or {}
    language = transcript_language(info)
    if language:
        # the page's kind of track only for the language it names (not when
        # the original wins over a dub's default, transcript_language())
        if (default.get("kind") == "asr"
                and base_language(default.get("language")) == base_language(language)):
            order = (find_auto, find_manual)
        else:
            order = (find_manual, find_auto)
        for find in order:
            found = find(language)
            if found:
                return found
        if info.get(common.OLANG_KEY):   # --olang: that language or none
            return None
    # Last resort (original language unknown): any author subtitles.
    if manual:
        lang = next(iter(manual))
        return "manual", lang, manual[lang]
    return None


# --------------------------------------------------------------------------
# Downloading captions
# --------------------------------------------------------------------------

def parse_json3_captions(data: dict) -> list[dict]:
    """Caption cues from YouTube's json3 format: [{start (s), end (s), text}].

    Line breaks inside a cue become spaces; events that hold only a line
    break (used by automatic captions) are skipped. The end (start and
    duration) is for the SRT files (--transcript srt); data saved before it
    have none (cues_srt() takes the next line's start).
    """
    cues = []
    for event in data.get("events") or []:
        segs = event.get("segs")
        if not segs:
            continue
        text = " ".join("".join(seg.get("utf8", "") for seg in segs).split())
        if text:
            start = event.get("tStartMs") or 0
            cue = {"start": round(start / 1000, 3), "text": text}
            if event.get("dDurationMs") is not None:   # (0 too: as YouTube's SRT)
                cue["end"] = round((start + event["dDurationMs"]) / 1000, 3)
            cues.append(cue)
    return cues


class TranscriptError(Exception):
    """The requested transcript could not be downloaded (a
    failure that may pass); nothing is saved, so the next run tries again."""


class TranslationUnavailable(Exception):
    """YouTube has no such translation of the transcript (it will not come
    by trying again): the page is made without it, with a note."""


def connection_lost(error: BaseException) -> bool:
    """Whether a failed caption download was a lost connection: its error
    says so (no_connection()), or, for any failure but a refusal (HTTP 429),
    YouTube's name no longer resolves. A network gone in the middle of a
    request may give only "connection reset" (the user's run of 14.12.2026),
    which a server may give too, so the words alone do not tell."""
    return fetching.no_connection(error) or (not is_too_many_requests(error)
                                             and not fetching.connected())


class TranslationRefused(TranslationUnavailable):
    """YouTube did not send the translation (HTTP 429 or another failure): the
    page is made without it, with a note; --page ovr tries again later."""


# Each caption track is downloaded once per run, as json3 (YouTube's own
# format): the transcript and the subtitle files (made from it as SRT) share
# it, so a translation is asked for once, and a refusal is not asked again.
caption_cache: dict = {}


def caption_key(url: str) -> tuple | str:
    """What tells a caption track apart, whatever the address's signature
    and format: (video, language, kind, name, translation language)."""
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    if not query.get("lang"):
        return with_query(url, fmt="json3")
    return tuple(query.get(key, "") for key in ("v", "lang", "kind", "name", "tlang"))


def translation_wait() -> float:
    """Seconds after fetching the video data before asking for a translation."""
    return random.uniform(*common.TRANSLATION_WAIT)


class Deadline(float):
    """When a translation may be asked for (a time.monotonic() value): `gap`
    seconds after `start`, the gap kept for the console."""

    def __new__(cls, start: float, gap: float):
        deadline = super().__new__(cls, start + gap)
        deadline.gap = gap
        return deadline


# When YouTube was last asked for a translation in this run (time.monotonic());
# the next one waits translation_wait() after it, not only after the video's
# data (the user, 29.11.2026: worth trying, as YouTube's side is unknown).
last_translation = None


def caption_data(url: str, fetch, not_before: float = 0.0) -> dict:
    """A caption track's json3 data, downloaded with `fetch(url) -> bytes`
    once per run ({} when YouTube sends nothing). A translation waits until
    `not_before` (a Deadline) and a while after the one asked for before it
    (sent or refused); a failure is kept and raised again for the same
    track."""
    global last_translation
    key = caption_key(url)
    if key not in caption_cache:
        translation = bool(
            dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)).get("tlang"))
        if translation and last_translation is not None:
            not_before = max(not_before, Deadline(last_translation, translation_wait()))
        wait_for(not_before)   # (only a translation is given a deadline)
        try:
            raw = fetch(with_query(url, fmt="json3")).decode("utf-8", errors="replace")
            caption_cache[key] = json.loads(raw) if raw.strip() else {}
        except Exception as error:
            caption_cache[key] = error
        if translation:
            last_translation = time.monotonic()
    found = caption_cache[key]
    if isinstance(found, Exception):
        raise found
    return found


def read_url(ydl: yt_dlp.YoutubeDL, url: str) -> bytes:
    with ydl.urlopen(url) as response:
        return response.read()


def download_cues(ydl: yt_dlp.YoutubeDL, url: str, not_before: float = 0.0) -> list[dict]:
    return parse_json3_captions(caption_data(url, lambda u: read_url(ydl, u), not_before))


def srt_time(ms: int) -> str:
    hours, rest = divmod(int(ms), 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    seconds, ms = divmod(rest, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def with_query(url: str, **params: str) -> str:
    """The URL with query parameters set (replacing existing ones)."""
    parts = urllib.parse.urlsplit(url)
    query = dict(urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
    query.update(params)
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))


def wait_for(deadline: float) -> None:
    """Until `deadline`, said with the gap YouTube sees (the one drawn, or
    longer when it has passed) and the real wait, even when none is left
    (the user, 15.12.2026: while it is watched whether translations come
    after gaps this short; TRANSLATION_WAIT)."""
    real = max(0.0, deadline - time.monotonic())
    gap = getattr(deadline, "gap", None)
    if gap is not None:
        gap = max(gap, time.monotonic() - (deadline - gap))
        common.log(f"  Waiting {gap:.0f} s (real {real:.0f} s)...")
    elif real:
        common.log(f"  Waiting {real:.0f} s...")
    if real:
        time.sleep(real)


def is_too_many_requests(error: Exception) -> bool:
    return getattr(error, "status", None) == 429 or "429" in str(error)


def refusal_reason(error: Exception) -> str:
    """Why a translation did not come, for "About this copy"."""
    if is_too_many_requests(error):
        return "YouTube refused to send it (HTTP 429 Too Many Requests)"
    return f"the download failed ({fetching.failure_reason(error)})"


def fetch_translation(ydl: yt_dlp.YoutubeDL, info: dict, transcript: dict,
                      url: str, target: str, not_before: float = 0.0) -> dict:
    """YouTube's auto-translation of the transcript track into `target`.

    It is the same track with `tlang=<target>`, so the translated captions
    keep the original timing. YouTube refuses such requests (HTTP 429) for
    a while after the video data was fetched, so this waits until
    `not_before` (a time.monotonic() value) and asks once.
    Raises TranslationUnavailable when YouTube has no such translation,
    TranslationRefused when it does not send it.
    """
    languages = info.get(common.TRANSLATIONS_KEY)
    if base_language(target) == base_language(transcript["language"]):
        raise TranslationUnavailable(f"'{target}' is the language of the transcript itself "
                                     f"({transcript['name']})")
    if languages is not None and target not in languages:
        available = ", ".join(sorted(languages)) or "none"
        raise TranslationUnavailable(f"YouTube offers no translation of this transcript into "
                                     f"'{target}' (available: {available})")
    name = (languages or {}).get(target, target)
    common.log(f"Downloading transcript translation ({name}, auto-translated)...")
    try:
        cues = download_cues(ydl, with_query(url, tlang=target), not_before)
    except Exception as error:
        if connection_lost(error):
            raise fetching.NoConnection(fetching.failure_reason(error)) from error
        raise TranslationRefused(refusal_reason(error))
    if not cues:
        raise TranslationUnavailable(f"YouTube returned no translation into '{target}'")
    return {"language": target, "name": name, "cues": cues}


# --------------------------------------------------------------------------
# Sources and versions: what a command names, what the data hold, what a page shows
# --------------------------------------------------------------------------

# the parameters of --transcript that are no version: what is done with them
TRANSCRIPT_SWITCHES = ("ovr", "srt", "toc")


# The kinds a version in another language can name ("plain:pl.author"): the
# author's subtitles, YouTube's automatic ones (made from an audio track's
# speech: a dub has its own), YouTube's translation of the transcript, one's
# own (--json merge). Without a kind a version takes a translation: one's
# own, else YouTube's (the user, 16.12.2026: as dual; until 0.15.7 plain and
# timed then took the author's subtitles, else a dub's, in place of a refused
# translation, which gave other words than asked for). The author's and a
# dub's subtitles only by their kind; after a refusal the log names them.
TRACK_KINDS = ("author", "auto-generated")
SOURCE_KINDS = TRACK_KINDS + ("translated", "own")


def split_code(token: str | None) -> tuple[str | None, str | None]:
    """"pl.author" -> ("pl", "author"); "pl" -> ("pl", None)."""
    if not token:
        return None, None
    code, _, kind = token.partition(".")
    return code, kind or None


def subtitles_in(info: dict, code: str, kind: str) -> tuple[str, list[dict]] | None:
    """YouTube's subtitles of a kind in a language: (their code, formats) of
    the author's ("subtitles") or the automatic ones made from speech
    ("automatic_captions", "-orig"); the exact code, else the same language."""
    if kind == "author":
        tracks = {lang: fmts for lang, fmts in (info.get("subtitles") or {}).items()
                  if lang != "live_chat" and fmts}
    else:
        tracks = {lang.removesuffix("-orig"): fmts
                  for lang, fmts in (info.get("automatic_captions") or {}).items()
                  if lang.endswith("-orig") and fmts}
    match = ([lang for lang in tracks if lang.lower() == code.lower()]
             or [lang for lang in tracks if base_language(lang) == base_language(code)])
    return (match[0], tracks[match[0]]) if match else None


def source_keys(spec: list, original: str | None,
                own: set | frozenset = frozenset()) -> list[str]:
    """What to fetch for the versions in other languages, each once: "pl" for
    YouTube's translation (also without a kind), "pl.author" or
    "pl.auto-generated" for subtitles of their own. A language of one's own
    translation (`own`) needs nothing without a kind (it comes first); one
    in the original's language (`original`, if known) is the original
    itself."""
    keys = []
    # each side of a pair as a dual of its own (dual:de+pl asks for de and pl)
    spec = [(version, side) for version, token in spec
            for side in (token.split("+") if token else [token])]
    for version, token in spec:
        code, kind = split_code(token)
        if not code or version in TRANSCRIPT_SWITCHES or kind in ("own", "fixed"):
            continue
        if original and base_language(code) == base_language(original):
            continue
        if kind in TRACK_KINDS:
            key = f"{code}.{kind}"
        elif kind is None and code in own:
            key = None
        else:
            key = code
        if key and key not in keys:
            keys.append(key)
    return keys


def key_code(key: str) -> str:
    """The language of a source key: "pl", "pl.author" -> "pl"."""
    return key.split(".")[0]


def split_keys(keys: list[str]) -> tuple[list[str], list[str]]:
    """source_keys() as (YouTube's translations, subtitles of their own)."""
    return ([key for key in keys if "." not in key],
            [key for key in keys if "." in key])


def version_text(version: str, language: str | None) -> str:
    return version if language is None else f"{version}:{language}"


def version_source(transcript: dict, token: str) -> str:
    """Where a version in another language comes from in the data: "pl.own"
    (one's own translation), "pl" (YouTube's translation), "pl.author" or
    "pl.auto-generated" (subtitles of their own, only by their kind);
    without a kind a translation, one's own first; the token as written
    when the data have none of it (available() then says no)."""
    code, kind = split_code(token)
    if kind is not None:
        return code if kind == "translated" and code in translations_of(transcript) else token
    return next((source for source in (f"{code}.own", code) if available(transcript, source)),
                token)


def available(transcript: dict, source: str | None) -> bool:
    """Whether the data have a version's source (version_source())."""
    if source is None or source == ORIGINAL_YOUTUBE:
        return True
    if source == ORIGINAL_FIXED:
        return False
    code, kind = split_code(source)
    if kind == "own":
        return code in own_of(transcript)
    if kind:
        return source in (transcript.get("tracks") or {})
    return source in translations_of(transcript)


def translation_entry(transcript: dict, source: str) -> dict | None:
    """The translation a source names: "pl.own" one's own, "pl" YouTube's."""
    code, kind = split_code(source)
    return (own_of(transcript) if kind == "own" else translations_of(transcript)).get(code)


# The original's sources besides None (the original as the page shows it,
# with one's own corrections where the data have them): YouTube's text when
# the data have corrections (the original's own kind named, timed:en.auto-
# generated), and the corrections asked for (.fixed) when they have none
ORIGINAL_YOUTUBE, ORIGINAL_FIXED = "=youtube", "=fixed"


def has_fixes(transcript: dict) -> bool:
    return bool((transcript.get("fixed") or {}).get("cues"))


def column_source(transcript: dict, token: str | None, in_dual: bool) -> str | None:
    """Where a version (or a column of dual) comes from in the data: None for
    the original as the page shows it, ORIGINAL_YOUTUBE or ORIGINAL_FIXED,
    else version_source(). A code in the original's language (any region) is
    the original (the user, 08.12.2026: without a kind with one's own
    corrections, .fixed those explicitly, its own kind YouTube's text);
    another kind there is not available, as in any language (the user,
    01.01.2027; until 0.18.1 it showed the original)."""
    if token is None:
        return None
    original = transcript.get("language")
    code, kind = split_code(token)
    if original and base_language(code) == base_language(original):
        if kind == "fixed":
            return None if has_fixes(transcript) else ORIGINAL_FIXED
        if kind == original_kind(transcript) and has_fixes(transcript):
            return ORIGINAL_YOUTUBE
        return None if kind in (None, original_kind(transcript)) else token
    return version_source(transcript, token)


def other_than_original(transcript: dict, source: str | None) -> str | None:
    """Why a kind named in the original's language is not available: which one
    the original is."""
    code, kind = split_code(source)
    original = transcript.get("language")
    if (not original or kind in (None, "fixed")
            or base_language(code) != base_language(original)):
        return None
    return (f"the original is {transcript.get('name') or original}, "
            f"{'by the author' if original_kind(transcript) == 'author' else 'auto-generated'}")


def source_token(transcript: dict, source: str | None) -> str | None:
    """A source as --transcript names it ("en.auto-generated", "en.fixed")."""
    language = transcript.get("language") or "und"
    return {ORIGINAL_YOUTUBE: f"{language}.{original_kind(transcript)}",
            ORIGINAL_FIXED: f"{language}.fixed"}.get(source, source)


def shown_text(transcript: dict, entry: tuple) -> str:
    """A version as resolved, in the words of --transcript."""
    version, source = entry
    if version == "dual":
        language = transcript.get("language") or "und"
        return f"dual:{'+'.join(source_token(transcript, s) or language for s in source)}"
    return version_text(version, source_token(transcript, source))


def entry_sources(entry: tuple) -> list[str | None]:
    """The sources of a resolved version: both columns of dual."""
    return list(entry[1]) if entry[0] == "dual" else [entry[1]]


def source_starts(transcript: dict, source: str | None) -> list[int]:
    """The moments (ms) the lines of a source start: subtitles of their own
    have theirs, everything else the original's (translations are aligned
    to its lines)."""
    track = (transcript.get("tracks") or {}).get(source or "")
    cues = track.get("cues") if track else transcript.get("cues")
    return [round(float(cue.get("start") or 0) * 1000) for cue in cues or []]


def resolve_versions(spec: list, transcript: dict | None
                     ) -> tuple[list[tuple], list[str], list[tuple[str, str | None]]]:
    """The versions this video's page shows, what changed on the way, and
    what is not available. A code in the original's language is the
    original (column_source()); dual is two columns, dual:XX the original
    beside XX (the user, 09.12.2026), resolved as a pair: (1) both there and
    their lines the same, dual; (2) lines that differ: the left as timed;
    (3) both the same source: timed; (4) one not there: the other as timed;
    (5) neither: left out (review B5's original instead is gone); (6) a
    version that turns out the same as one before is shown once. A version
    not there is left out too. Returns (versions: (version, source) or
    ("dual", (left, right)); notes; absent: (the version as written, the
    source not there))."""
    transcript = transcript or {}
    name = transcript.get("name") or transcript.get("language")
    versions, notes, absent = [], [], []
    for version, language in spec:
        if version in TRANSCRIPT_SWITCHES:
            continue
        written = version_text(version, language)
        if version == "dual":
            tokens = language.split("+") if "+" in language else [None, language]
            sources = [column_source(transcript, token, True) for token in tokens]
            there = [available(transcript, source) for source in sources]
            for source, ok in zip(sources, there):
                if not ok:
                    absent.append((written, source))
            if not any(there):
                continue
            if not all(there):
                entry = ("timed", sources[there.index(True)])
                lost = tokens[there.index(False)]
                why = other_than_original(transcript, lost)
                notes.append(f"{written}: {lost} not available{f' ({why})' if why else ''}; "
                             f"shown as {shown_text(transcript, entry)}")
            elif sources[0] == sources[1]:
                entry = ("timed", sources[0])
                notes.append(f"{written}: the original is {name}; shown as timed"
                             if sources[0] is None and "+" not in language else
                             f"{written}: both are {source_token(transcript, sources[0]) or name}; "
                             f"shown as {shown_text(transcript, entry)}")
            elif source_starts(transcript, sources[0]) != source_starts(transcript, sources[1]):
                entry = ("timed", sources[0])
                notes.append(f"{written}: their lines do not match; shown as "
                             f"{shown_text(transcript, entry)}")
            else:
                entry = ("dual", tuple(sources))
        else:
            source = column_source(transcript, language, False)
            if not available(transcript, source):
                absent.append((written, source))
                why = other_than_original(transcript, source)
                if why:
                    notes.append(f"{written}: not available ({why})")
                continue
            entry = (version, source)
        if entry in versions:
            notes.append(f"{written}: the same as {shown_text(transcript, entry)}; shown once")
            continue
        versions.append(entry)
    return versions, notes, absent


def tracks_hints(spec: list, transcript: dict | None) -> list[str]:
    """A version without a kind not shown (no translation in the data) while
    the data have subtitles of their own in its language (until 0.15.7 such
    a version took them in place of a refused translation): which kind
    shows them."""
    transcript = transcript or {}
    asked = {token for _, token in spec if token}
    hints = []
    for written, source in resolve_versions(spec, transcript)[2]:
        if not source:
            continue
        tokens = [key for key in transcript.get("tracks") or {}
                  if key_code(key) == source and key not in asked]
        if tokens:
            hints.append(subtitles_hint(source, tokens, f"{written}: no translation in the saved "
                                                        f"data; they have"))
    return hints


def original_kind(transcript: dict) -> str:
    """The kind of the captions the transcript was made from, as TRACK_KINDS
    name them."""
    return "auto-generated" if transcript.get("kind") == "auto" else "author"


def translations_of(transcript: dict) -> dict[str, dict]:
    """{language: YouTube's translation} of a transcript (empty if it has
    none); one's own are apart (own_of())."""
    return dict(transcript.get("translations") or {})


def own_of(transcript: dict) -> dict[str, dict]:
    """{language: one's own translation} (--json merge), in "own", beside
    YouTube's in the same language (the user, 25.11.2026)."""
    return dict(transcript.get("own") or {})


def set_own(transcript: dict, language: str, entry: dict) -> None:
    """One's own translation into the data, in "own"."""
    transcript.setdefault("own", {})[language] = entry


def own_shown(transcript: dict | None, spec: list | None) -> list[tuple[str, str]]:
    """[(language, day added)] of the translations of one's own (--json merge)
    that the page shows, in any version: only those the data have (a ".own"
    version without one is "not available" on the page, not an error)."""
    transcript = transcript or {}
    own = own_of(transcript)
    shown = [source for entry in resolve_versions(spec or [], transcript)[0]
             for source in entry_sources(entry) if source]
    return [(code, own[code]["own"].get("date") or "")
            for code, kind in map(split_code, dict.fromkeys(shown))
            if kind == "own" and code in own]


# --------------------------------------------------------------------------
# The notes of a transcript that did not come
# --------------------------------------------------------------------------

def gap_key(source: str | None = None) -> str:
    """The key in NOT_SAVED_KEY for the transcript itself (None) or one of its
    sources ("pl", "pl.author")."""
    return f"transcript {source}" if source else "transcript"


def transcript_gap(info: dict) -> dict | None:
    """The note of a transcript asked for that did not come (NOT_SAVED_KEY,
    "transcript"); the data then have no transcript."""
    return (info.get(common.NOT_SAVED_KEY) or {}).get(gap_key())


def transcript_asked(info: dict) -> bool:
    """Whether a command asked for the transcript: it is there, or its note."""
    return common.TRANSCRIPT_KEY in info or transcript_gap(info) is not None


def transcript_gaps(info: dict) -> dict:
    """The sources of the transcript that the data lack: {"pl": entry, …}."""
    return {key.partition(" ")[2]: entry
            for key, entry in (info.get(common.NOT_SAVED_KEY) or {}).items()
            if key.startswith("transcript ")}


def without_transcript_gaps(gaps: dict) -> dict:
    """`gaps` without those of the transcript (it is downloaded again)."""
    return {key: entry for key, entry in gaps.items() if key.partition(" ")[0] != "transcript"}


# --------------------------------------------------------------------------
# A video's transcript, fetched: the original, subtitles of their own, translations
# --------------------------------------------------------------------------

# The note of a transcript YouTube kept back for an age-restricted video,
# the run not signed in (the user, 28.12.2026, test on bzamlt6rbPM): asked
# for again, since it comes with --cookies.
AGE_GATE_REASON = "YouTube sent no captions for this age-restricted video without sign-in"


def age_gated(ydl, info: dict) -> bool:
    """Whether YouTube kept the video's data back for its age: an age limit
    of 18, no formats, and no sign-in in this run (a video that can be
    embedded comes through yt-dlp's embedded client, with formats)."""
    if (info.get("age_limit") or 0) < 18 or info.get("formats"):
        return False
    try:
        return not ydl.get_info_extractor("Youtube").is_authenticated
    except Exception:   # (an older yt-dlp, a fake)
        return True


def fetch_transcript(ydl: yt_dlp.YoutubeDL, info: dict, gaps: dict,
                     translate_to: list[str] | None = None,
                     not_before: float = 0.0, kept: bool = False) -> dict | None:
    """Download the transcript as caption cues (and its translations if asked).

    YouTube's own transcript panel (get_transcript API) requires a token that
    only a real browser can produce, so the same text is taken from the
    caption track the panel shows, through the URLs yt-dlp has extracted.
    What YouTube does not have or send (no captions, a translation it does
    not offer or refuses) leaves the page without it, with the reason in
    `gaps` (NOT_SAVED_KEY) for "About this copy"; a failed download of the transcript itself raises
    TranscriptError, so that nothing is saved and the next run tries again
    (a page counts as finished once it is there).
    """
    def unavailable(reason: str) -> None:
        fetching.note_gap(gaps, gap_key(), reason, again=False)
        common.log(f"No transcript: {reason}.")

    track = choose_caption_track(info)
    if not track and age_gated(ydl, info):
        fetching.note_gap(gaps, gap_key(), AGE_GATE_REASON, again=True)
        common.log(f"No transcript: {AGE_GATE_REASON}; try with --cookies BROWSER.")
        return None
    if not track and info.get(common.OLANG_KEY):
        return unavailable(f"no captions in '{info[common.OLANG_KEY]}', the original language set "
                           f"with --olang")
    if not track:
        return unavailable("the video has no captions")
    kind, lang, formats = track
    url = json3_url(formats)
    name = re.sub(r"\s*\((Original|auto-generated)\)$", "", (formats[0].get("name") or lang))
    if not url:
        return unavailable(f"no usable captions for {name}")
    label = f"{name}, auto-generated" if kind == "auto" else name
    common.log(f"Downloading transcript ({label})...")
    try:
        cues = download_cues(ydl, url)
    except Exception as error:
        if connection_lost(error):   # main() stops the run on it
            raise fetching.NoConnection(fetching.failure_reason(error)) from error
        raise TranscriptError("could not download the transcript "
                              f"({fetching.failure_reason(error)}); nothing was saved.")
    if not cues:
        return unavailable("YouTube returned it empty")
    original = transcript_language(info)
    transcript = {"language": lang, "name": name, "kind": kind, "cues": cues,
                  "original": (bool(original) and base_language(original) == base_language(lang)
                               and not original_uncertain(info))}
    translate_to = [target for target in translate_to or []   # the original itself: not
                    if base_language(key_code(target)) != base_language(lang)]
    add_sources(ydl, info, transcript, url, translate_to, gaps, not_before, kept=kept)
    return transcript


def add_sources(ydl: yt_dlp.YoutubeDL, info: dict, transcript: dict, url: str | None,
                keys: list[str], gaps: dict, not_before: float = 0.0,
                named: list[str] | None = None, kept: bool = False) -> None:
    """The versions in other languages (source_keys()): translations of the
    transcript's track at `url`, and subtitles of their own. A translation
    that does not come is not replaced by other subtitles (the user,
    16.12.2026): the log names those YouTube has in its language, but for
    the ones the command names itself: those among `keys`, and `named`, the
    command's subtitles of their own that are not fetched now (--json add
    asks only for what the saved data lack; the user, 30.12.2026)."""
    translations, tracks = split_keys(keys)
    told = set(tracks) | set(named or [])
    if translations and url:
        add_translations(ydl, info, transcript, url, translations, gaps, not_before, kept)
        for code in translations:
            others = [f"{code}.{kind}" for kind in TRACK_KINDS
                      if f"{code}.{kind}" not in told and subtitles_in(info, code, kind)]
            if code not in translations_of(transcript) and others:
                common.log(f"  {subtitles_hint(code, others)}")
    add_tracks(ydl, info, transcript, tracks, gaps)


def subtitles_hint(code: str, tokens: list[str], where: str = "YouTube has") -> str:
    """The subtitles of their own in a language, in place of a translation that
    is not there, with the kind that shows them."""
    named = ", ".join(f"{token} ({'by the author' if token.endswith('.author') else 'from speech'})"
                      for token in tokens)
    return (f"{where} subtitles of their own in '{code}': {named}; other lines than "
            f"the translation. To show them, name the kind: plain:{tokens[0]}.")


def missing_line(what: str, reason: str) -> str:
    """What did not come, and why; said once when the reason names it itself
    ("YouTube has no subtitles by the author in 'pl'"; the user,
    01.01.2027: before, "No subtitles by the author in 'pl': ..." too)."""
    if reason.startswith(("YouTube has no", "YouTube offers no", "YouTube returned")):
        return f"{reason}."
    return f"No {what}: {reason}."


def add_tracks(ydl: yt_dlp.YoutubeDL, info: dict, transcript: dict, keys: list[str],
               gaps: dict) -> None:
    """Subtitles of their own in other languages ("pl.author", "pl.auto-generated"),
    added to the transcript's "tracks"; what does not come is noted in `gaps`
    with the reason (YouTube has none: not asked again; a failed download:
    asked again by --json add), what comes leaves them."""
    for key in keys:
        code, kind = split_code(key)
        what = ("subtitles by the author" if kind == "author" else "automatic subtitles") \
            + f" in '{code}'"
        found = subtitles_in(info, code, kind)
        address = json3_url(found[1]) if found else None
        reason, again = None, False
        if not address:
            reason = f"YouTube has no {what}"
        else:
            name = re.sub(r"\s*\((Original|auto-generated)\)$", "",
                          found[1][0].get("name") or found[0])
            common.log(f"Downloading subtitles ({name}, "
                       + ("by the author" if kind == "author" else "auto-generated") + ")...")
            try:
                cues = download_cues(ydl, address)
            except Exception as error:
                if connection_lost(error):
                    raise fetching.NoConnection(fetching.failure_reason(error)) from error
                reason, again = refusal_reason(error), True
            else:
                if cues:
                    transcript.setdefault("tracks", {})[key] = {
                        "language": found[0], "name": name, "kind": kind, "cues": cues}
                    gaps.pop(gap_key(key), None)
                    continue
                reason = f"YouTube returned {what} empty"
        common.log(missing_line(what, reason))
        fetching.note_gap(gaps, gap_key(key), reason, again)


def json3_url(formats: list[dict]) -> str | None:
    """The json3 address among a caption track's formats."""
    return next((f["url"] for f in formats if f.get("ext") == "json3" and f.get("url")), None)


def add_translations(ydl: yt_dlp.YoutubeDL, info: dict, transcript: dict, url: str,
                     targets: list[str], gaps: dict, not_before: float = 0.0,
                     kept: bool = False) -> None:
    """Translations of the transcript (its track at `url`) into `targets`,
    added to it; what does not come is noted in `gaps` with the reason and
    whether YouTube refused it (asked for again by --json add). `kept`
    (--json add): a refusal says only to try again later; the page as a rule
    stays, and the same command asks again (the user, 31.12.2026)."""
    translations = transcript.setdefault("translations", {})
    for target in targets:
        try:
            translation = fetch_translation(ydl, info, transcript, url, target, not_before)
            translations[target] = translation
            gaps.pop(gap_key(target), None)
        except TranslationUnavailable as reason:
            refused = isinstance(reason, TranslationRefused)
            common.log(missing_line(f"translation into '{target}'", str(reason)))
            if refused:
                hint = (common.TRANSLATION_HINT if "HTTP 429" in str(reason)
                        else " Try again later.")
                common.log(f" {hint}" if kept else
                           "  The page is made without it and counts as finished; to add the "
                           "translation later: --json add (keeps the comments) or --page ovr."
                           + hint)
            fetching.note_gap(gaps, gap_key(target), str(reason), again=refused)


# --------------------------------------------------------------------------
# The transcript as subtitle files (.srt)
# --------------------------------------------------------------------------

def cues_srt(cues: list[dict]) -> bytes:
    """An SRT file of caption cues, one block per line of the transcript (the
    same lines at the same times): to its end, else (data saved before ends
    were kept) to the next line's start, the last one 5 s."""
    blocks = []
    for i, cue in enumerate(cues):
        start = round(float(cue.get("start") or 0) * 1000)
        end = (round(float(cue["end"]) * 1000) if cue.get("end") is not None else
               round(float(cues[i + 1]["start"]) * 1000) if i + 1 < len(cues) else start + 5000)
        blocks.append(f"{len(blocks) + 1}\n{srt_time(start)} --> {srt_time(max(end, start))}\n"
                      f"{cue.get('text') or ''}\n")
    return common.utf8("\n".join(blocks))


def srt_tracks(info: dict, spec: list) -> list[tuple[str, str, list[dict]]]:
    """--transcript srt: the tracks of the versions the page shows, each once,
    as (code, kind, cues) for "Title [ID].CODE.KIND.srt": the original
    (author or auto-generated) and YouTube's translations (translated); a
    translation of one's own is not written (its .own.srt file is the
    source)."""
    transcript = info.get(common.TRANSCRIPT_KEY)
    if not transcript or not transcript.get("cues"):
        return []
    translations = translations_of(transcript)   # YouTube's (one's own: no file)
    tracks = {}
    kind = "auto-generated" if transcript.get("kind") == "auto" else "author"
    own_tracks = transcript.get("tracks") or {}
    for entry in resolve_versions(spec, transcript)[0]:
        for language in entry_sources(entry):   # (both columns of dual)
            if language in (None, ORIGINAL_YOUTUBE):   # the original: YouTube's text
                tracks.setdefault((transcript.get("language") or "und", kind), transcript["cues"])
            elif language in own_tracks:   # subtitles of their own: "pl.author"
                track = own_tracks[language]
                tracks.setdefault((track.get("language") or split_code(language)[0],
                                   track.get("kind")), track.get("cues") or [])
            elif language in translations:
                tracks.setdefault((language, "translated"),
                                  translations[language].get("cues") or [])
    return [(code, kind, cues) for (code, kind), cues in tracks.items()]


def write_srt_files(info: dict, spec: list, page: Path) -> list[str]:
    """The SRT files of srt_tracks() next to the page, as part of it: a file
    with the video's id and the ending (renamed ones too) is written over
    only when its text differs (the transcript changed); else it is left as
    it is, its date too. Returns the files' endings, for the console."""
    written = []
    for code, kind, cues in srt_tracks(info, spec):
        suffix = sub_suffix(code, kind)
        path = common.file_by_suffix(page.parent, info.get("id"), suffix, "subtitle files") or \
            page.parent / (page.stem + suffix)
        content = cues_srt(cues)
        try:
            same = path.read_bytes() == content
        except OSError:
            same = False
        if not same:
            common.write_atomically(path, content)
            common.log(f"Saved subtitles: {path}")
            written.append(suffix)
    return written


def sub_suffix(code: str, kind: str) -> str:
    return f".{code}.{kind}.srt"
