"""--json merge: a translation of one's own, or the transcript with one's
own corrections (an SRT file), merged into the saved data; and what becomes
of such versions when YouTube's transcript is fetched again (--json add,
--json refresh).

Of the program's modules it imports common, transcripts, datafile, videofile
and render.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path

from yt2html import common, datafile, render, transcripts, videofile


# --------------------------------------------------------------------------
# An SRT file of one's own into the saved data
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
            raise ValueError(f"line {number} starts at "
                             f"{transcripts.srt_time(round(cue['start'] * 1000))}, the "
                             "transcript's at "
                             f"{transcripts.srt_time(round(float(line.get('start') or 0) * 1000))} "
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
            common.log("  Replaces the corrections added on "
                       f"{common.format_date(earlier['date'])}.")
        transcript["fixed"] = {"cues": cues, "file": path.name,
                               "date": dt.date.today().isoformat()}
        datafile.note_update(info, {}, ["own corrections of the transcript"])
        common.write_atomically(data_path, datafile.data_text(info))
        common.log(f"Updated metadata: {data_path} (own corrections of the transcript, "
                   f"{common.plural(len(cues), 'line')})")
    page = common.existing_page(data_path.parent, info.get("id"))
    if not page_next and not render.page_shows(page, data_path):
        folder = common.folder_option(data_path.parent)
        common.log(f"  The page is unchanged; to show it: yt2html \"{data_path.name}\"{folder}"
                   f"{common.again_as_it_is(page)}")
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
    into the saved data next to it (the ".info.json" file with the same id), as
    one's own translation into CODE ("own", beside YouTube's in that language,
    which stays: the user, 25.11.2026); the page is made after it only with
    --transcript (archive()), else --json use shows it. Nothing is asked of
    YouTube. It replaces an earlier one of one's own. Raises ValueError, with
    nothing saved, when the file does not fit the data."""
    path = Path(source)
    if not path.is_file():
        raise ValueError(f"no file matches {source}" if common.has_wildcards(source)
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
    same = (transcripts.base_language(language)
            == transcripts.base_language(transcript.get("language")))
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
                   f"{folder}{common.kept_page(options, f'dual:{language}')}")
    return data_path


def merged_later(source: str, sources: list[str]) -> bool:
    """Whether another SRT file of the same video comes after this one among
    the --json merge sources (its page is then made after that one)."""
    video_id = common.id_in_name(Path(source).name, playlists=False)
    later = sources[sources.index(source) + 1:] if source in sources else []
    return any(common.id_in_name(Path(other).name, playlists=False) == video_id for other in later)


def data_page_args(args: argparse.Namespace) -> argparse.Namespace:
    """The options of --json merge as those of --json use, for the page made
    from the merged data when --transcript is given: added to those of the
    page that is there (page_grows, kept_args())."""
    use = argparse.Namespace(**vars(args))
    use.json, use.merge_json, use.load_page = "use", False, True
    return use


# --------------------------------------------------------------------------
# One's own versions when YouTube's transcript is fetched again
# --------------------------------------------------------------------------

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
               if (transcripts.base_language(code)
                   == transcripts.base_language(transcript.get("language")))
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
