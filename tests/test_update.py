"""--json add: what the options ask for and the saved data lack, added to them."""

import argparse
import datetime as dt
import json
import re

import pytest

import yt2html
from conftest import caption_formats

URL = "https://www.youtube.com/watch?v=TESTVIDEO01"
TODAY = dt.date.today().strftime(yt2html.DATE_FORMAT)


def run(capsys, *argv):
    code = yt2html.main(list(argv))
    return code, capsys.readouterr().out


def page(folder):
    return next(folder.glob("*[[]TESTVIDEO01[]].html"))


def row(html, name):
    return re.search(rf"<dt>{name}</dt><dd>(.*?)</dd>", html, re.S).group(1)


def test_a_refused_translation_is_added(capsys, saved, youtube):
    before = json.loads(saved.read_text("utf-8"))
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl,dual:de,dual:fr,dual:it")
    assert code == 0 and youtube["extracted"] == 1
    assert "Fetching the video's data (no comments) for what is missing..." in out
    # the gap drawn for the translation and the real wait (the user, 15.12.2026)
    assert re.search(r"\n\[yt2html\]   Waiting (1\d|2\d|30) s \(real \d+ s\)\.\.\.\n", out), out
    # German: YouTube did not offer it, so it is not asked for again
    assert ("No translation into 'de' in the saved data (YouTube offers no translation of this "
            "transcript into 'de'); not asked for again.") in out
    asked = [url for url in youtube["ydl"].urls if "tlang" in url]
    assert len(asked) == 1 and "tlang=pl" in asked[0]      # Italian: not in YouTube's list
    assert f"Updated metadata: {saved}" in out
    data = json.loads(saved.read_text("utf-8"))
    transcript = data[yt2html.TRANSCRIPT_KEY]
    assert list(transcript["translations"]) == ["fr", "pl"]
    gaps = data[yt2html.NOT_SAVED_KEY]
    assert list(gaps) == ["transcript de", "transcript it"]             # pl came: its note went
    assert gaps["transcript it"] == {"reason": "YouTube offers no translation of this transcript "
                                               "into 'it' (available: fr, pl)",
                                     "date": dt.date.today().isoformat(), "again": False}
    record = dict(data[yt2html.UPDATES_KEY][0])
    assert re.fullmatch(r"\d\d:\d\d", record["time"])
    # the moment in neutral form too, as yt-dlp's epoch (the user, 20.12.2026: the
    # date and time are the computer's own, without a time zone)
    moment = dt.datetime.fromtimestamp(record.pop("timestamp"))
    assert isinstance(data[yt2html.UPDATES_KEY][0]["timestamp"], int)
    assert (moment.date().isoformat(), moment.strftime("%H:%M")) == (
        record["date"], record.pop("time"))
    assert record == {"date": dt.date.today().isoformat(), "yt2html": yt2html.__version__,
                      "added": ["translation pl"]}
    # the rest stays as saved: comments, counts, the copy's date
    for key in ("comments", "view_count", "like_count", yt2html.ARCHIVED_KEY, "formats"):
        assert data.get(key) == before.get(key)
    html = page(saved.parent).read_text("utf-8")
    time = data[yt2html.UPDATES_KEY][0]["time"]
    assert row(html, "Downloaded").endswith(f"; updated {TODAY} {time}")
    assert "Snapshot 05.11.2026" in html and 'class="transcript bilingual"' in html
    assert row(html, "Page built").endswith(f"from the saved data, with yt2html {yt2html.__version__}")
    # the same again: all there now, YouTube is not asked
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl,dual:fr")
    assert code == 0 and youtube["extracted"] == 1
    # the way to make it again has this command's options: --json use alone would
    # leave the transcript out (the user, 30.12.2026)
    assert "Nothing missing in the saved data; the page stays as it is: " in out
    assert (f'(to make it again with these options: yt2html TESTVIDEO01 -o "{saved.parent}" '
            f"--json use --transcript dual:pl,dual:fr)") in out


def test_refused_again(capsys, saved, youtube):
    # the same refusal keeps its first day (the user, 11.12.2026)
    youtube["fail_translations"] = 1
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl")
    assert code == 0                    # decision C: the page counts as finished
    assert "to add the translation later: --json add (keeps the comments)" in out
    data = json.loads(saved.read_text("utf-8"))
    assert data[yt2html.NOT_SAVED_KEY]["transcript pl"]["date"] == "2026-11-05"
    assert yt2html.UPDATES_KEY not in data                      # nothing added
    html = page(saved.parent).read_text("utf-8")
    # (an HTTP error by its code alone, 16.12.2026)
    assert "Polish, auto-translated: not available (HTTP 429, 05.11.2026)" in html
    assert "; updated" not in row(html, "Downloaded")
    # refused again, the page there: the data as read, so both stay as they are
    stamps = saved.stat().st_mtime_ns, page(saved.parent).stat().st_mtime_ns
    youtube["fail_translations"] = 1
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl")
    assert code == 0 and youtube["extracted"] == 2              # YouTube was asked
    assert ("Nothing new for the saved data; the page stays as it is: " in out
            and "Updated" not in out)
    assert (saved.stat().st_mtime_ns, page(saved.parent).stat().st_mtime_ns) == stamps
    # it comes: the note goes, the data and the page are made again
    youtube["fail_translations"] = 0
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl")
    assert code == 0 and "Replaced page: " in out
    assert "transcript pl" not in json.loads(saved.read_text("utf-8"))[yt2html.NOT_SAVED_KEY]


def test_a_note_keeps_its_first_day_for_the_same_reason():
    today = dt.date.today().isoformat()
    gaps = {"transcript pl": {"reason": "refused", "date": "2026-11-05", "again": True}}
    yt2html.note_gap(gaps, "transcript pl", "refused", again=False)
    assert gaps["transcript pl"] == {"reason": "refused", "date": "2026-11-05", "again": False}
    yt2html.note_gap(gaps, "transcript pl", "not offered", again=False)
    assert gaps["transcript pl"]["date"] == today            # another reason: today
    yt2html.note_gap(gaps, "transcript de", "refused", again=True)
    assert gaps["transcript de"]["date"] == today            # a new note: today


def test_nothing_missing_asks_youtube_nothing(capsys, saved, youtube):
    # data without a page: the page from the data, YouTube not asked
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "timed")
    assert code == 0 and youtube["extracted"] == 0, out
    assert page(saved.parent).exists() and "Saved page: " in out
    assert yt2html.UPDATES_KEY not in json.loads(saved.read_text("utf-8"))
    # data and page: nothing missing, both stay as they are
    data, html = saved.stat().st_mtime_ns, page(saved.parent).stat().st_mtime_ns
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "plain,timed", "--page", "theme:dark")
    assert code == 0 and youtube["extracted"] == 0
    assert "Nothing missing in the saved data; the page stays as it is: " in out
    assert "Saved page" not in out and "Downloading thumbnail" not in out
    assert (saved.stat().st_mtime_ns, page(saved.parent).stat().st_mtime_ns) == (data, html)


def test_the_whole_transcript_when_the_data_have_none(capsys, saved, youtube):
    data = json.loads(saved.read_text("utf-8"))
    del data[yt2html.TRANSCRIPT_KEY]
    saved.write_text(json.dumps(data), encoding="utf-8")
    code, _ = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                  "--transcript", "plain,dual:pl")
    data = json.loads(saved.read_text("utf-8"))
    assert code == 0 and data[yt2html.TRANSCRIPT_KEY]["cues"]
    assert data[yt2html.UPDATES_KEY][0]["added"] == ["transcript", "translation pl"]
    # no captions then: noted, and not asked for again
    data.pop(yt2html.TRANSCRIPT_KEY, None)
    data[yt2html.NOT_SAVED_KEY] = {"transcript": {"reason": "the video has no captions",
                                                  "again": False}}
    saved.write_text(json.dumps(data), encoding="utf-8")
    before = saved.read_bytes()
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript")
    assert code == 0 and youtube["extracted"] == 1 and saved.read_bytes() == before
    assert ("No transcript in the saved data (the video has no captions); not asked for "
            "again.") in out
    # a note to ask again: asked again
    data[yt2html.NOT_SAVED_KEY]["transcript"]["again"] = True
    args = yt2html.parse_args(["TESTVIDEO01", "--json", "add", "--transcript"])
    assert yt2html.missing_for_update(data, args) == (True, [])


def test_a_video_without_captions_now(capsys, saved, youtube, monkeypatch):
    data = json.loads(saved.read_text("utf-8"))
    del data[yt2html.TRANSCRIPT_KEY]
    saved.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(yt2html, "choose_caption_track", lambda info: None)
    assert run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
               "--transcript")[0] == 0
    data = json.loads(saved.read_text("utf-8"))
    assert yt2html.TRANSCRIPT_KEY not in data and yt2html.UPDATES_KEY not in data   # its note says
    assert data[yt2html.NOT_SAVED_KEY]["transcript"]["reason"] == "the video has no captions"
    assert "transcript pl" not in data[yt2html.NOT_SAVED_KEY]   # the old transcript's notes went


def test_the_transcripts_track_gone(capsys, saved, youtube, monkeypatch):
    monkeypatch.setattr(yt2html, "choose_caption_track",
                        lambda info: ("manual", "en", caption_formats("English")))
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl,dual:it")
    assert code == 0
    reason = "the transcript's captions (English) are not in YouTube's data now"
    assert f"No translation into pl, it: {reason}." in out
    gaps = json.loads(saved.read_text("utf-8"))[yt2html.NOT_SAVED_KEY]
    assert gaps["transcript it"] == {"reason": reason, "date": dt.date.today().isoformat(),
                                     "again": True}


def test_the_page_shows_fewer_comments_the_data_keep_all(capsys, saved, youtube):
    code, _ = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                  "--transcript", "dual:pl", "--page", "comments:2")
    assert code == 0
    assert len(json.loads(saved.read_text("utf-8"))["comments"]) == 7
    html = page(saved.parent).read_text("utf-8")
    assert html.count('class="comment ') + html.count('class="comment"') <= 2
    assert "--page comments:2" in row(html, "Command")


def test_interrupted_comments_in_the_data_do_not_stop_the_run(capsys, saved, youtube):
    data = json.loads(saved.read_text("utf-8"))
    data["comment_count"] = None      # how yt-dlp leaves data after Ctrl+C
    saved.write_text(json.dumps(data), encoding="utf-8")
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript")
    assert code == 0 and "Ctrl+C" not in out      # the saved comments are what they are


def test_a_data_file_is_updated_under_its_name(capsys, saved, youtube, tmp_path):
    renamed = saved.with_name("Old name [TESTVIDEO01].info.json")
    saved.rename(renamed)
    code, out = run(capsys, str(saved.parent / "*.info.json"), "-o", str(saved.parent),
                    "--json", "add", "--transcript", "dual:pl")
    assert code == 0 and f"Updated metadata: {renamed}" in out
    assert "translation" in json.loads(renamed.read_text("utf-8"))[yt2html.UPDATES_KEY][0]["added"][0]
    assert page(saved.parent).exists() and list(saved.parent.glob("*.info.json")) == [renamed]
    # a name that leads nowhere fails that source
    code, out = run(capsys, str(saved.parent / "none.info.json"), "-o", str(saved.parent),
                    "--json", "add")
    assert code == 1 and "no such file: " in out
    code, out = run(capsys, str(saved.parent / "*.nothing.json"), "-o", str(saved.parent),
                    "--json", "add")
    assert code == 1 and "no file matches " in out


def test_files_outside_the_output_folder_are_an_error(capsys, saved, tmp_path):
    """Data, page and files stay in one folder: a path elsewhere stops the run
    before anything is read or written; a bare name is taken in the folder."""
    elsewhere = tmp_path / "data"
    elsewhere.mkdir()
    for argv in ([str(elsewhere / "x [TESTVIDEO01].info.json"), "--json", "add"],
                 [str(elsewhere / "*.info.json"), "--json", "use"],
                 [str(elsewhere / "Title [TESTVIDEO01].html")],
                 [str(elsewhere / "Title [TESTVIDEO01].pl.own.srt"), "--json", "merge"]):
        with pytest.raises(SystemExit) as stop:
            yt2html.parse_args([*argv, "-o", str(saved.parent)])
        assert stop.value.code == 2
        assert (f"is not in the output folder ({saved.parent}); the pages, their data and "
                f'files stay in one folder: add -o "{elsewhere}" or give the name only'
                in capsys.readouterr().err)
    args = yt2html.parse_args([saved.name, "-o", str(saved.parent), "--json", "use"])
    assert args.sources == [str(saved)]
    # the same folder written another way is the same folder
    args = yt2html.parse_args([str(saved.parent / "." / saved.name), "-o",
                               str(saved.parent / "sub" / ".."), "--json", "use"])
    assert args.sources == [str(saved.parent / "." / saved.name)]


def test_without_saved_data(capsys, tmp_path, youtube, info, monkeypatch):
    out_dir = tmp_path / "out"
    # no data, no page: everything downloaded and saved, as with --json add
    monkeypatch.setattr(yt2html, "fetch_info", lambda s, a: json.loads(json.dumps(info)))
    code, out = run(capsys, URL, "-o", str(out_dir), "--json", "add")
    assert code == 0, out
    assert f"No saved data for {URL}: downloading everything." in out
    data = page(out_dir).with_suffix(".info.json")
    assert data.exists()
    # a page without data: skipped, nothing replaced (no --overwrite hidden in it)
    data.unlink()
    monkeypatch.setattr(yt2html, "fetch_info", lambda s, a: pytest.fail("no download"))
    code, out = run(capsys, URL, "-o", str(out_dir), "--json", "add")
    assert code == 0
    assert ("Skipped (page exists, no saved data to add to): " in out
            and "Use --page ovr --json add to download everything again with the data."
            in out)
    # also when only the fetched data show the id (an address without it)
    monkeypatch.setattr(yt2html, "video_id_from_url", lambda url: None)
    monkeypatch.setattr(yt2html, "fetch_info", lambda s, a: json.loads(json.dumps(info)))
    before = page(out_dir).stat().st_mtime_ns
    code, out = run(capsys, "https://example.com/v", "-o", str(out_dir), "--json", "add")
    assert code == 0 and "Skipped (page exists): " in out
    assert page(out_dir).stat().st_mtime_ns == before


def test_update_with_a_list_file(capsys, saved, youtube, tmp_path):
    # the saved data are found by the video's id in the output folder
    (tmp_path / "list.txt").write_text("TESTVIDEO01\n", encoding="utf-8")
    code, out = run(capsys, "--index", str(tmp_path / "list.txt"), "-o", str(saved.parent),
                    "--json", "add", "--transcript", "dual:pl")
    assert code == 0 and f"Reading {saved}" in out
    assert yt2html.UPDATES_KEY in json.loads(saved.read_text("utf-8"))
    assert (saved.parent / "list.html").is_file()


def test_a_translation_that_comes_leaves_no_note(fake_ydl):
    transcript = {"language": "en", "name": "English"}
    gaps = {"transcript pl": {"reason": "r", "date": "2026-11-05", "again": True},
            "audio de": {"reason": "r", "again": True}}
    yt2html.add_translations(fake_ydl(), {}, transcript, caption_formats("x")[0]["url"], ["pl"],
                             gaps)
    assert list(gaps) == ["audio de"] and list(transcript["translations"]) == ["pl"]


def test_update_helpers():
    today = dt.date.today().isoformat()
    assert yt2html.video_added({"video": {"date": "2000-01-01"}}, {}) == []
    # downloaded earlier today, as the saved data say: not added again
    there = {"file": "v.mp4", "date": today}
    assert yt2html.video_added({"video": there}, {"video": there}) == []
    assert yt2html.video_added({
        "video": {"date": today},
        "extra_audio": [{"audio": "pl", "role": "dubbed", "date": today},
                        {"audio": "de", "role": None, "date": today},
                        {"audio": "fr", "role": None}]}, {}) == [
        "video", "extra audio pl (dubbed)", "extra audio de"]
    info, record = {}, {}
    yt2html.note_update(info, record, [])
    assert info == {} and record == {}                         # nothing happened: no entry
    yt2html.note_update(info, record, ["translation pl"])
    yt2html.note_update(info, record, ["translation pl", "video"])   # one run: one entry
    assert info[yt2html.UPDATES_KEY] == [record]
    assert record["added"] == ["translation pl", "video"] and record["date"] == today
    yt2html.note_update(info, {}, ["translation de"])          # this run's entry: added to
    assert info[yt2html.UPDATES_KEY] == [record] and record["added"][-1] == "translation de"
    other = {yt2html.UPDATES_KEY: [{"date": "2026-11-20", "time": "10:00", "added": ["x"]}]}
    yt2html.note_update(other, {}, ["translation fr"])        # data whose last entry is not it
    assert [u["added"] for u in other[yt2html.UPDATES_KEY]] == [["x"], ["translation fr"]]
    assert record["added"][-1] == "translation de"
    yt2html.run_entries.clear()                                # a new command (main())
    yt2html.note_update(info, {}, [], refreshed=True)          # another run, the same day
    assert [("refreshed" in u) for u in info[yt2html.UPDATES_KEY]] == [False, True]
    assert yt2html.gap_text({"reason": "r", "again": False, "date": "2026-11-20"}) == "r"
    assert yt2html.gap_text({"reason": "r", "again": True, "date": "2026-11-20"}) == "r, 20.11.2026"
    assert yt2html.gap_text({"again": True}) == "unknown"


# --json refresh ----------------------------------------------------------------------

DAY = "2026-11-20"


def comment(cid, text="t", parent="root", **extra):
    return {"id": cid, "parent": parent, "text": text, **extra}


def test_merge_comments():
    saved = [comment("P"), comment("A"), comment("Ar", parent="A"), comment("B", "old text"),
             comment("C", **{yt2html.MISSING_SINCE_KEY: "2026-11-10"}), comment("D")]
    fresh = [comment("N"), comment("P"), comment("B", "new text"), comment("C"), comment("D")]
    merged, stats = yt2html.merge_comments(saved, fresh, True, DAY)
    assert stats == {"new": 1, "gone": 2, "back": 1}
    # the gone ones stay after their neighbours (A and its reply after P)
    assert [c["id"] for c in merged] == ["N", "P", "A", "Ar", "B", "C", "D"]
    by_id = {c["id"]: c for c in merged}
    assert by_id["A"][yt2html.MISSING_SINCE_KEY] == DAY == by_id["Ar"][yt2html.MISSING_SINCE_KEY]
    assert by_id["B"]["text"] == "new text"
    assert by_id["B"][yt2html.EDITS_KEY] == [{"text": "old text", "until": DAY}]
    assert yt2html.MISSING_SINCE_KEY not in by_id["C"]                    # back on YouTube
    assert by_id["C"][yt2html.MISSING_HISTORY_KEY] == [{"from": "2026-11-10", "until": DAY}]
    assert yt2html.EDITS_KEY not in by_id["D"] and yt2html.MISSING_HISTORY_KEY not in by_id["D"]
    # gone at a later refresh again: the first day stays, the history too
    again, stats = yt2html.merge_comments(merged, [comment("N")], True, "2026-12-03")
    by_id = {c["id"]: c for c in again}
    assert by_id["A"][yt2html.MISSING_SINCE_KEY] == DAY and stats["gone"] == 4   # P, B, C, D
    assert by_id["N"][yt2html.TIME_KEY] == {                   # the day it first came stays
        "first": {"text": "", "date": DAY, "timestamp": None}, "seen": "2026-12-03"}
    assert by_id["C"][yt2html.MISSING_HISTORY_KEY] == [{"from": "2026-11-10", "until": DAY}]
    # gone before, still gone: nothing new; edits and history carried over
    once_more, stats = yt2html.merge_comments(
        again, [comment("N"), comment("B", "third"), comment("C")], True, "2026-12-10")
    assert stats == {"new": 0, "gone": 0, "back": 2}          # B and C came back
    c = next(c for c in once_more if c["id"] == "C")
    assert c[yt2html.MISSING_HISTORY_KEY] == [{"from": "2026-11-10", "until": DAY},
                                              {"from": "2026-12-03", "until": "2026-12-10"}]
    b = next(c for c in once_more if c["id"] == "B")
    assert [e["text"] for e in b[yt2html.EDITS_KEY]] == ["old text", "new text"]
    assert b[yt2html.MISSING_HISTORY_KEY] == [{"from": "2026-12-03", "until": "2026-12-10"}]
    # an incomplete download (a limit, Ctrl+C) marks nothing
    merged, stats = yt2html.merge_comments(saved, fresh, False, DAY)
    assert stats["gone"] == 0 and not any(c.get(yt2html.MISSING_SINCE_KEY) == DAY for c in merged)


def test_merge_keeps_the_first_time_and_the_day_seen():
    """The time a comment came with the first time stays (YouTube's "3 days
    ago" becomes "1 month ago", never more exact again); `seen` is the last
    day it came. One saved without TIME_KEY counts from the day of the
    saved comments; the day a refresh added it (until 0.15.7) goes."""
    saved = [comment("A", _time_text="3 days ago", timestamp=100,
                     **{yt2html.FIRST_SEEN_KEY: "2026-11-10"}),
             comment("B", _time_text="5 days ago", timestamp=50,
                     **{yt2html.FIRST_SEEN_KEY: "2026-11-12"})]
    fresh = [comment("N", _time_text="1 hour ago", timestamp=300),
             comment("A", _time_text="1 month ago", timestamp=90)]
    merged, _ = yt2html.merge_comments(saved, fresh, False, "2026-12-15", "2026-11-15")
    by_id = {c["id"]: c for c in merged}
    assert by_id["A"][yt2html.TIME_KEY] == {
        "first": {"text": "3 days ago", "date": "2026-11-15", "timestamp": 100},
        "seen": "2026-12-15"}
    assert by_id["A"]["_time_text"] == "1 month ago" and by_id["A"]["timestamp"] == 90
    assert not any(yt2html.FIRST_SEEN_KEY in c for c in merged)
    assert by_id["B"][yt2html.TIME_KEY] == {                   # did not come (a limit)
        "first": {"text": "5 days ago", "date": "2026-11-15", "timestamp": 50},
        "seen": "2026-11-15"}
    assert by_id["N"][yt2html.TIME_KEY] == {
        "first": {"text": "1 hour ago", "date": "2026-12-15", "timestamp": 300},
        "seen": "2026-12-15"}
    again, _ = yt2html.merge_comments(merged, [comment("A", _time_text="2 months ago",
                                                       timestamp=80)], False, "2027-01-15")
    by_id = {c["id"]: c for c in again}
    assert by_id["A"][yt2html.TIME_KEY]["first"]["text"] == "3 days ago"
    assert by_id["A"][yt2html.TIME_KEY]["seen"] == "2027-01-15"
    assert by_id["B"][yt2html.TIME_KEY]["seen"] == "2026-11-15"
    assert by_id["N"][yt2html.TIME_KEY]["seen"] == "2026-12-15"


def test_merge_with_none_in_common_puts_the_new_ones_first():
    """A refresh with a limit that brings only new ones (as many as the
    limit): they are the newest, so before the saved ones, and the page
    narrowed to the limit shows them (the user's model, 15.12.2026: day
    after day the same old ones). Threads stay whole."""
    saved = [comment("S1"), comment("S1r", parent="S1"), comment("S2")]
    fresh = [comment("N1"), comment("N1r", parent="N1"), comment("N2")]
    merged, _ = yt2html.merge_comments(saved, fresh, False, DAY)
    assert [c["id"] for c in merged] == ["N1", "N1r", "N2", "S1", "S1r", "S2"]
    info = {"comments": merged}
    yt2html.narrow_saved_comments(info, argparse.Namespace(no_comments=False, max_comments=3),
                                  note=False)
    assert [c["id"] for c in info["comments"]] == ["N1", "N1r", "N2"]
    roots, children = yt2html.build_comment_tree(merged)
    assert [c["id"] for c in children["S1"]] == ["S1r"] and len(roots) == 4
    # one in common: a saved one before it stays first (a newest one deleted)
    merged, _ = yt2html.merge_comments([comment("D"), comment("S")],
                                       [comment("N"), comment("S")], False, DAY)
    assert [c["id"] for c in merged] == ["D", "N", "S"]


def test_refresh_takes_zero_likes(info):
    # zero likes come from the watch page (like_count()); 0 is a count, not "none"
    info["like_count"] = 5
    yt2html.refresh_saved(info, {"like_count": 0})
    assert info["like_count"] == 0
    yt2html.refresh_saved(info, {"like_count": None})   # hidden now, or not read: kept
    assert info["like_count"] == 0


def test_refresh_saved_counts_and_comments(info):
    fresh = {"view_count": 99, "like_count": None, yt2html.YT_COUNT_KEY: "12",
             "channel_follower_count": 5, "comments": None}
    likes = info["like_count"]
    assert yt2html.refresh_saved(info, fresh) is None           # comments off now: kept
    assert (info["view_count"], info["like_count"], info[yt2html.YT_COUNT_KEY],
            info["channel_follower_count"]) == (99, likes, "12", 5)
    assert len(info["comments"]) == 7
    fresh = {"comments": [comment("NEW")], "comment_count": 1, yt2html.LIMIT_KEY: 1,
             yt2html.YT_COUNT_KEY: "12"}
    stats = yt2html.refresh_saved(info, fresh)
    assert stats == {"new": 1, "gone": 0, "back": 0}             # limited: nothing gone
    # the saved data had all (no limit): they still say so (review B13)
    assert info["comment_count"] == 8 and info[yt2html.LIMIT_KEY] is None
    info[yt2html.LIMIT_KEY] = 1000
    yt2html.refresh_saved(info, {**fresh, yt2html.LIMIT_KEY: 2})
    assert info[yt2html.LIMIT_KEY] == 1000                      # the wider one
    yt2html.refresh_saved(info, {**fresh, yt2html.LIMIT_KEY: 2000})
    assert info[yt2html.LIMIT_KEY] == 2000
    yt2html.refresh_saved(info, {**fresh, yt2html.LIMIT_KEY: None})
    assert info[yt2html.LIMIT_KEY] is None
    old = {k: v for k, v in info.items() if k != yt2html.LIMIT_KEY}   # none saved: the fresh one
    yt2html.refresh_saved(old, {**fresh, yt2html.LIMIT_KEY: 5})
    assert old[yt2html.LIMIT_KEY] == 5
    fresh = {"comments": [comment("NEW")], "comment_count": None}  # Ctrl+C
    yt2html.refresh_saved(info, fresh)
    assert info["comment_count"] is None
    # saved without comments (--no-comments then): all fresh ones are new
    bare = {"comments": None}
    assert yt2html.refresh_saved(bare, {"comments": [comment("X")], "comment_count": 1}) == {
        "new": 1, "gone": 0, "back": 0}


def test_a_refresh_without_a_limit_completes_limited_comments(info):
    """What the hint after a limited copy promises: --json refresh without
    --max-comments (fetch_info leaves LIMIT_KEY None) adds the rest."""
    info["comments"] = info["comments"][:3]
    info[yt2html.LIMIT_KEY] = 3
    info["comment_count"] = 3
    assert yt2html.comment_status(info) == "limited"
    fresh = json.loads(json.dumps(info))
    fresh["comments"] = fresh["comments"] + [comment("NEW1"), comment("NEW2")]
    fresh["comment_count"] = 5
    fresh[yt2html.LIMIT_KEY] = None
    assert yt2html.refresh_saved(info, fresh) == {"new": 2, "gone": 0, "back": 0}
    assert len(info["comments"]) == 5 and yt2html.comment_status(info) == "complete"


def test_refresh(capsys, saved, youtube, refreshed):
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "refresh",
                    "--transcript", "dual:pl")
    assert code == 0, out
    assert "Fetching TESTVIDEO01 (to refresh the saved data)" in out
    # the transcript as saved; the translation from the same data (no second fetch)
    assert refreshed == [(URL, [])] and youtube["extracted"] == 0
    data = json.loads(saved.read_text("utf-8"))
    assert "pl" in data[yt2html.TRANSCRIPT_KEY]["translations"]
    assert data["view_count"] == 30_000_000 and data[yt2html.ARCHIVED_KEY] == "2026-11-05"
    by_id = {c["id"]: c for c in data["comments"]}
    assert len(by_id) == 8 and by_id["N1"]["text"] == "Edited"
    assert by_id["N2r2a"][yt2html.MISSING_SINCE_KEY] == dt.date.today().isoformat()
    today = dt.date.today().isoformat()
    assert by_id["NEW"][yt2html.TIME_KEY]["first"]["date"] == today          # came today
    assert by_id["NEW"][yt2html.TIME_KEY]["seen"] == today
    # saved before 0.15.8: its time as it was, from the day of the saved comments
    assert by_id["N1"][yt2html.TIME_KEY] == {
        "first": {"text": "2 days ago", "date": "2026-11-05",
                  "timestamp": by_id["N1"][yt2html.TIME_KEY]["first"]["timestamp"]},
        "seen": today}
    assert by_id["N2r2a"][yt2html.TIME_KEY]["seen"] == "2026-11-05"   # gone: not seen today
    assert '>1 day ago (edited) (relative to 05.11.2026)</span><span class="gone">' in page(
        saved.parent).read_text("utf-8")
    record, = data[yt2html.UPDATES_KEY]
    time = record["time"]
    assert record == {"date": dt.date.today().isoformat(), "time": time,
                      "timestamp": record["timestamp"],
                      "yt2html": yt2html.__version__,
                      "added": ["translation pl"], "refreshed": True,
                      "comments": {"new": 1, "gone": 1, "back": 0}}
    html = page(saved.parent).read_text("utf-8")
    assert f'<span class="gone">not on YouTube on {TODAY}</span></div>' in html
    assert html.count('class="gone"') == 1
    note = re.search(r'<div class="note">(8 downloaded[^<]*)</div>', html).group(1)
    assert note == (f"8 downloaded (YouTube shows 10): 5 threads, 3 replies · 1 no longer on "
                    f"YouTube · oldest first · comment dates are relative to {TODAY}")
    assert row(html, "Comments").endswith("; complete; 1 no longer on YouTube")
    assert row(html, "Downloaded").endswith(f"; refreshed {TODAY} {time}")
    assert ('<div class="value">05.11.2026</div><div class="label">Snapshot</div></div>'
            f'<div class="fact extra"><div class="value">{TODAY}</div>'
            '<div class="label">Refreshed</div>') in html
    assert f'<div class="value">{yt2html.format_int(30_000_000)}</div>' in html
    # --no-snapshot: neither tile
    run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "use", "--page", "snap:no")
    html = page(saved.parent).read_text("utf-8")
    assert '"label">Snapshot<' not in html and '"label">Refreshed<' not in html
    # refreshed the day of the download: no second tile with the same date
    data[yt2html.ARCHIVED_KEY] = dt.date.today().isoformat()
    saved.write_text(json.dumps(data), encoding="utf-8")
    run(capsys, "--json", "use", "TESTVIDEO01", "-o", str(saved.parent))
    html = page(saved.parent).read_text("utf-8")
    assert '"label">Snapshot<' in html and '"label">Refreshed<' not in html


def test_refresh_without_comments_now(capsys, saved, youtube, refreshed, monkeypatch, info):
    monkeypatch.setattr(yt2html, "fetch_info",
                        lambda s, a: {**json.loads(json.dumps(info)), "comments": None,
                                      "view_count": 5})
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "refresh")
    data = json.loads(saved.read_text("utf-8"))
    assert code == 0 and "Nothing to add" not in out
    assert len(data["comments"]) == 7 and data["view_count"] == 5
    record = data[yt2html.UPDATES_KEY][-1]
    assert record["added"] == [] and record["refreshed"] and "comments" not in record
    html = page(saved.parent).read_text("utf-8")
    # the comment times still count from the download day
    assert "comment dates are relative to 05.11.2026" in html


def test_refresh_interrupted_stops_the_run(capsys, saved, youtube, monkeypatch, info):
    monkeypatch.setattr(yt2html, "fetch_info",
                        lambda s, a: {**json.loads(json.dumps(info)), "comment_count": None})
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "refresh")
    assert code == 130 and "Comments were interrupted (Ctrl+C)" in out
    assert page(saved.parent).exists()


def test_refresh_without_saved_data(capsys, tmp_path, youtube, info, monkeypatch):
    monkeypatch.setattr(yt2html, "fetch_info", lambda s, a: json.loads(json.dumps(info)))
    code, out = run(capsys, URL, "-o", str(tmp_path), "--json", "refresh")
    assert code == 0 and "downloading everything." in out
    assert page(tmp_path).with_suffix(".info.json").exists()


def test_downloaded_names_the_runs(info):
    info[yt2html.UPDATES_KEY] = [
        {"date": "2026-11-20", "time": "10:12", "added": ["translation pl"]},
        {"date": "2026-12-03", "time": "18:40", "added": [], "refreshed": True,
         "comments": {"new": 2, "gone": 1, "back": 0}}]
    assert yt2html.about_downloaded(info, dt.date(2026, 11, 5)).endswith(
        "; updated or refreshed 2× (20.11–03.12.2026), last 03.12.2026 18:40")


def runs(*items):
    """UPDATES_KEY entries: ("u"|"r"|"x"|"again", "YYYY-MM-DD", "HH:MM")."""
    flags = {"u": {}, "r": {"refreshed": True}, "x": {"unavailable": True},
             "again": {"replaced": "2026-01-02"}}
    return [{"date": day, "time": time, "added": [], **flags[kind]} for kind, day, time in items]


@pytest.mark.parametrize("items, text", [
    # one run in a period: as before
    ([("u", "2026-12-05", "21:43")], "; updated 05.12.2026 21:43"),
    # several: how many, from when to when, the last with its time (the user, 05.12.2026)
    ([("u", "2026-11-29", "18:40"), ("u", "2026-11-30", "09:12"), ("u", "2026-11-30", "09:12"),
      ("r", "2026-11-30", "21:05"), ("u", "2026-12-03", "04:07")],
     "; updated or refreshed 5× (29.11–03.12.2026), last 03.12.2026 04:07"),
    ([("r", "2026-11-01", "08:00"), ("r", "2026-12-02", "19:30")],
     "; refreshed 2× (01.11–02.12.2026), last 02.12.2026 19:30"),
    ([("u", "2026-12-05", "09:00"), ("u", "2026-12-05", "22:10")],       # one day (his 1a)
     "; updated 2× (05.12.2026), last 05.12.2026 22:10"),
    ([("u", "2026-12-28", "09:00"), ("u", "2027-01-03", "10:15")],
     "; updated 2× (28.12.2026–03.01.2027), last 03.01.2027 10:15"),
    # a period lasts 180 days from its first run; the next one opens a new period
    ([("u", "2026-01-10", "08:00"), ("r", "2026-07-09", "08:00"), ("r", "2026-07-10", "09:00"),
      ("r", "2026-08-01", "10:00")],
     "; updated or refreshed 2× (10.01–09.07.2026), last 09.07.2026 08:00; "
     "refreshed 2× (10.07–01.08.2026), last 01.08.2026 10:00"),
    # no longer on YouTube: always on its own, and it closes the period
    ([("r", "2026-11-01", "08:00"), ("r", "2026-11-20", "10:00"), ("x", "2026-12-01", "14:05"),
      ("x", "2026-12-03", "14:05"), ("r", "2026-12-05", "09:00")],
     "; refreshed 2× (01.11–20.11.2026), last 20.11.2026 10:00; no longer on YouTube "
     "01.12.2026 14:05; no longer on YouTube 03.12.2026 14:05; refreshed 05.12.2026 09:00"),
])
def test_downloaded_folds_the_runs(info, items, text):
    info[yt2html.UPDATES_KEY] = runs(*items)
    row = yt2html.about_downloaded(info, dt.date(2026, 1, 1))
    assert row[row.index(";"):] == text


def test_a_copy_made_again_stands_on_its_own_before_it(info):
    info[yt2html.UPDATES_KEY] = runs(("u", "2026-01-03", "10:00"), ("again", "2026-01-04", "11:00"),
                                     ("u", "2026-01-05", "10:00"), ("u", "2026-01-06", "10:00"),
                                     ("again", "2026-02-01", "12:00"))
    row = yt2html.about_downloaded(info, dt.date(2026, 1, 1))
    assert row.endswith("before it: downloaded 02.01.2026; updated 03.01.2026 10:00; downloaded "
                        "again 04.01.2026 11:00; updated 2× (05.01–06.01.2026), last 06.01.2026 "
                        "10:00")


def test_downloaded_folds_before_it_too_and_keeps_youtube_s_words(info):
    info[yt2html.UPDATES_KEY] = runs(("u", "2026-01-03", "10:00"), ("u", "2026-01-05", "10:00"),
                                     ("again", "2026-02-01", "12:00"),
                                     ("r", "2026-02-02", "08:00"), ("x", "2026-02-03", "08:00"),
                                     ("r", "2026-02-04", "08:00"), ("r", "2026-02-05", "08:00"),
                                     ("x", "2026-02-06", "08:00"))
    info[yt2html.UNAVAILABLE_KEY] = {"status": "ERROR", "reason": "Video unavailable"}
    row = yt2html.about_downloaded(info, dt.date(2026, 1, 1))
    assert row[row.index(";"):] == (
        "; refreshed 02.02.2026 08:00; no longer on YouTube 03.02.2026 08:00; refreshed 2× "
        "(04.02–05.02.2026), last 05.02.2026 08:00; no longer on YouTube 06.02.2026 08:00 "
        "“Video unavailable”;<br>before it: downloaded 02.01.2026; updated 2× "
        "(03.01–05.01.2026), last 05.01.2026 10:00")


def test_comments_turned_off_after_the_download(capsys, saved, youtube, monkeypatch, info):
    def turned_off(source, args):
        return {**json.loads(json.dumps(info)), "comments": None,
                yt2html.COMMENTS_MESSAGE_KEY: "Comments are turned off."}
    monkeypatch.setattr(yt2html, "fetch_info", turned_off)
    assert run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "refresh")[0] == 0
    data = json.loads(saved.read_text("utf-8"))
    today = dt.date.today().isoformat()
    assert len(data["comments"]) == 7          # kept, none marked as gone
    assert data[yt2html.COMMENTS_CLOSED_KEY] == [{"from": today, "turned_off": True}]
    assert not any(c.get(yt2html.MISSING_SINCE_KEY) for c in data["comments"])
    html = page(saved.parent).read_text("utf-8")
    assert (f'<div class="note closed">As of {TODAY}, comments on this video are turned off on '
            "YouTube; the ones below can no longer be seen there.</div>") in html
    assert row(html, "Comments").endswith(f"; turned off on YouTube as of {TODAY}")
    # still off at the next refresh: the first day stays
    data[yt2html.COMMENTS_CLOSED_KEY][0]["from"] = "2026-11-20"
    saved.write_text(json.dumps(data), encoding="utf-8")
    run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "refresh")
    data = json.loads(saved.read_text("utf-8"))
    assert data[yt2html.COMMENTS_CLOSED_KEY] == [{"from": "2026-11-20", "turned_off": True}]
    # on again: the note goes, the data keep when they were off
    monkeypatch.setattr(yt2html, "fetch_info", lambda s, a: json.loads(json.dumps(info)))
    run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "refresh")
    data = json.loads(saved.read_text("utf-8"))
    assert data[yt2html.COMMENTS_CLOSED_KEY] == [
        {"from": "2026-11-20", "turned_off": True, "until": today}]
    html = page(saved.parent).read_text("utf-8")
    assert "can no longer be seen there" not in html and "as of" not in row(html, "Comments")
    # off once more: a new entry
    monkeypatch.setattr(yt2html, "fetch_info", turned_off)
    run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "refresh")
    closed = json.loads(saved.read_text("utf-8"))[yt2html.COMMENTS_CLOSED_KEY]
    assert closed[-1] == {"from": today, "turned_off": True} and len(closed) == 2


def test_comments_no_longer_shown_and_nothing_to_close(info):
    fresh = {"comments": None}
    yt2html.refresh_saved(info, fresh)
    assert info[yt2html.COMMENTS_CLOSED_KEY][0]["turned_off"] is False
    note = yt2html.closed_note(info[yt2html.COMMENTS_CLOSED_KEY][0])
    assert note.endswith("YouTube no longer shows comments on this video; the ones below can "
                         "no longer be seen there.") and note.startswith("As of ")
    assert "; no longer shown on YouTube as of " in yt2html.about_comments(info)
    # saved without comments: nothing to note
    bare = {"comments": None}
    yt2html.refresh_saved(bare, fresh)
    assert yt2html.COMMENTS_CLOSED_KEY not in bare
    # --no-comments now (no list at all): nothing either
    other = {"comments": [comment("A")]}
    yt2html.refresh_saved(other, {})
    assert yt2html.COMMENTS_CLOSED_KEY not in other


def test_refresh_title_description_and_markers(info):
    old_title, old_description = info["title"], info["description"]
    old_markers = info[yt2html.MARKERS_KEY]
    assert old_markers
    fresh = {"title": "New title", "description": old_description, "comments": None,
             yt2html.MARKERS_KEY: []}
    yt2html.refresh_saved(info, fresh)
    assert info["title"] == "New title" and info[yt2html.MARKERS_KEY] == []
    # the timestamps YouTube no longer shows are kept (the user, 07.12.2026)
    assert info[yt2html.PREVIOUS_KEY] == [{"until": dt.date.today().isoformat(), "title": old_title},
                                          {"until": dt.date.today().isoformat(),
                                           yt2html.MARKERS_KEY: old_markers}]
    yt2html.refresh_saved(info, {"description": "New text", yt2html.MARKERS_KEY: None})
    assert info["description"] == "New text" and info[yt2html.MARKERS_KEY] == []   # not read: kept
    assert info[yt2html.PREVIOUS_KEY][-1] == {"until": dt.date.today().isoformat(),
                                              "description": old_description}
    assert info["title"] == "New title"                       # not in the fresh data: kept


def lists(*counts):
    """Timestamp lists: chapters with counts[0] items, walkthroughs with counts[1]."""
    names = [("chapters", "In this video"), ("walkthroughs", "Walkthroughs")]
    return [{"id": ident, "title": title, "source": "author",
             "items": [{"start_time": i, "time_text": f"0:{i:02}", "title": f"P{i}"}
                       for i in range(count)]}
            for (ident, title), count in zip(names, counts) if count is not None]


def test_earlier_timestamps_are_kept(info, capsys):
    """Kept only when they change and the saved data had some: not when the
    watch page was not read (None), not the same again, not an empty list
    (they come back after a gap: nothing earlier to keep)."""
    today = dt.date.today().isoformat()
    info.pop(yt2html.PREVIOUS_KEY, None)
    info[yt2html.MARKERS_KEY] = lists(3, 2)
    yt2html.refresh_saved(info, {yt2html.MARKERS_KEY: None})
    yt2html.refresh_saved(info, {yt2html.MARKERS_KEY: lists(3, 2)})
    assert yt2html.PREVIOUS_KEY not in info and "timestamps" not in capsys.readouterr().out
    yt2html.refresh_saved(info, {yt2html.MARKERS_KEY: lists(None, 2)})
    assert info[yt2html.PREVIOUS_KEY] == [{"until": today, yt2html.MARKERS_KEY: lists(3, 2)}]
    assert ("  Note: the timestamps changed on YouTube (chapters (3), walkthroughs (2) saved, "
            "walkthroughs (2) now); the earlier ones are kept in the saved data"
            in capsys.readouterr().out)
    yt2html.refresh_saved(info, {yt2html.MARKERS_KEY: []})
    yt2html.refresh_saved(info, {yt2html.MARKERS_KEY: lists(4)})       # back: [] not kept
    assert [p[yt2html.MARKERS_KEY] for p in info[yt2html.PREVIOUS_KEY]] == [
        lists(3, 2), lists(None, 2)]
    assert "(walkthroughs (2) saved, none now)" in capsys.readouterr().out
    # the page shows YouTube's of its day; About this copy and --json show name the earlier
    row = yt2html.about_markers(info)
    assert row.endswith(f"; earlier, kept in the saved data: chapters (3), walkthroughs (2) until "
                        f"{yt2html.format_date(today)}; walkthroughs (2) until "
                        f"{yt2html.format_date(today)}")
    assert yt2html.contents_markers(info, {})[0][2][1] == (
        f"earlier: chapters (3), walkthroughs (2) until {yt2html.format_date(today)}; "
        f"walkthroughs (2) until {yt2html.format_date(today)}")
    info[yt2html.MARKERS_KEY], info["description"] = [], "No times."
    assert yt2html.about_markers(info).startswith("none; earlier, kept in the saved data: ")
    info.pop(yt2html.PREVIOUS_KEY)
    assert yt2html.contents_markers(info, {})[0][2] == ["none"]


def test_a_copy_made_again_keeps_the_earlier_timestamps(info, capsys):
    old = {**info, yt2html.MARKERS_KEY: lists(3)}
    old.pop(yt2html.PREVIOUS_KEY, None)
    fresh = {"title": info["title"], "description": info["description"], yt2html.MARKERS_KEY: []}
    yt2html.carry_history(old, fresh)
    assert fresh[yt2html.PREVIOUS_KEY] == [{"until": dt.date.today().isoformat(),
                                            yt2html.MARKERS_KEY: lists(3)}]
    fresh = {"title": info["title"], "description": info["description"],
             yt2html.MARKERS_KEY: lists(3)}
    yt2html.carry_history(old, fresh)
    assert yt2html.PREVIOUS_KEY not in fresh
    fresh = {"title": info["title"], "description": info["description"]}   # page not read
    yt2html.carry_history(old, fresh)
    assert yt2html.PREVIOUS_KEY not in fresh
    # chapters first, whatever YouTube's order
    assert yt2html.markers_summary(list(reversed(lists(3, 2)))) == "chapters (3), walkthroughs (2)"


def test_refresh_sources_as_for_update(capsys, saved, youtube, refreshed, tmp_path):
    code, out = run(capsys, str(saved.parent / "*.info.json"), "-o", str(saved.parent),
                    "--json", "refresh")
    assert code == 0 and f"Reading {saved}" in out
    (tmp_path / "list.txt").write_text("Title [TESTVIDEO01].html\n", encoding="utf-8")
    code, out = run(capsys, "--index", str(tmp_path / "list.txt"), "-o", str(saved.parent),
                    "--json", "refresh")
    assert code == 0 and f"Reading {saved}" in out


def test_saved_data_survive_an_interrupted_save(capsys, saved, youtube, monkeypatch):
    before = saved.read_bytes()

    def interrupted(source, target):
        raise KeyboardInterrupt
    monkeypatch.setattr(yt2html.os, "replace", interrupted)
    assert yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--transcript", "dual:pl"]) == 130  # as after Ctrl+C
    assert saved.read_bytes() == before                       # the old data, whole


def test_refresh_interrupted_does_not_advise_overwrite(capsys, saved, youtube, monkeypatch, info):
    monkeypatch.setattr(yt2html, "fetch_info",
                        lambda s, a: {**json.loads(json.dumps(info)), "comment_count": None})
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "refresh")
    assert code == 130 and ("use --json refresh again for this video to get the rest "
                            "(--page ovr would replace the saved comments).") in out


def test_the_same_video_twice_in_a_list_is_updated_once(capsys, saved, youtube, tmp_path):
    listing = tmp_path / "mine.txt"
    listing.write_text(f"Title [TESTVIDEO01].html\n{URL}\n", encoding="utf-8")
    code, out = run(capsys, "--index", str(listing), "-o", str(saved.parent), "--json", "add")
    assert code == 0 and out.count(f"Reading {saved}") == 1
    index = (saved.parent / "mine.html").read_text("utf-8")
    assert index.count('<div class="row d0') == 2                 # but shown in both places


def test_a_failed_update_with_a_list_file(capsys, saved, youtube, tmp_path, monkeypatch):
    def fails(*args):
        raise yt2html.TranscriptError("could not download the transcript (offline)")
    monkeypatch.setattr(yt2html, "update_transcript", fails)
    data = json.loads(saved.read_text("utf-8"))
    del data[yt2html.TRANSCRIPT_KEY]
    saved.write_text(json.dumps(data), encoding="utf-8")
    listing = tmp_path / "mine.txt"
    listing.write_text("TESTVIDEO01\n", encoding="utf-8")
    code, out = run(capsys, "--index", str(listing), "-o", str(saved.parent), "--json", "add",
                    "--transcript")
    index = (saved.parent / "mine.html").read_text("utf-8")
    # the reason is only in the console; the index shows what is in the folder
    assert code == 1 and "could not download the transcript" in out
    assert "could not download" not in index and "not downloaded" in index


def test_the_whole_transcript_uses_the_saved_original(capsys, saved, youtube, monkeypatch):
    # the fresh data (yt-dlp alone) know nothing of the watch page: the saved
    # data's default captions and original audio decide the language
    data = json.loads(saved.read_text("utf-8"))
    del data[yt2html.TRANSCRIPT_KEY]
    data[yt2html.ORIGINAL_AUDIO_KEY] = "pl"
    saved.write_text(json.dumps(data), encoding="utf-8")
    seen = []

    def choose(info):
        seen.append((yt2html.transcript_language(info), info.get(yt2html.CAPTION_KEY)))
        return "auto", "en", caption_formats("English")
    monkeypatch.setattr(yt2html, "choose_caption_track", choose)
    assert run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
               "--transcript")[0] == 0
    assert seen[0] == ("pl", {"language": "en", "kind": "asr"})


# --------------------------------------------------------------------------
# What the copy lacks although a command asked for it (NOT_SAVED_KEY)
# --------------------------------------------------------------------------


def translations(data):
    return data[yt2html.TRANSCRIPT_KEY].get("translations") or {}


def test_ovr_drops_the_transcript_s_notes_and_keeps_the_others(capsys, saved, youtube):
    """--transcript ovr: the notes of the transcript go with it (those of this
    download come), what the copy lacks besides stays."""
    data = json.loads(saved.read_text("utf-8"))
    data[yt2html.NOT_SAVED_KEY]["audio de"] = {"reason": "no connection", "again": True}
    saved.write_text(json.dumps(data), encoding="utf-8")
    code, _ = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                  "--transcript", "plain,dual:it,ovr")
    assert code == 0
    gaps = json.loads(saved.read_text("utf-8"))[yt2html.NOT_SAVED_KEY]
    assert list(gaps) == ["audio de", "transcript it"]
    assert gaps["transcript it"]["again"] is False


def test_a_translation_that_comes_now_takes_its_note_away(capsys, saved, youtube):
    code, _ = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                  "--transcript", "dual:pl")
    assert code == 0
    data = json.loads(saved.read_text("utf-8"))
    assert "pl" in translations(data) and list(data[yt2html.NOT_SAVED_KEY]) == ["transcript de"]
    # the last note gone: no map at all
    data[yt2html.NOT_SAVED_KEY]["transcript de"]["again"] = True
    data[yt2html.TRANSLATIONS_KEY]["de"] = "German"                 # offered now
    saved.write_text(json.dumps(data), encoding="utf-8")
    assert run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
               "--transcript", "dual:de")[0] == 0
    data = json.loads(saved.read_text("utf-8"))
    assert "de" in translations(data) and yt2html.NOT_SAVED_KEY not in data


def test_only_the_transcript_s_notes_hold_back_its_versions(saved):
    """A note on something else in the same language (an audio track) does
    not stop a translation from being asked for."""
    data = json.loads(saved.read_text("utf-8"))
    data[yt2html.NOT_SAVED_KEY] = {"audio pl": {"reason": "no such track", "again": False}}
    data[yt2html.TRANSCRIPT_KEY]["translations"] = {}
    args = yt2html.parse_args(["TESTVIDEO01", "--json", "add", "--transcript", "dual:pl"])
    assert yt2html.missing_for_update(data, args) == (False, ["pl"])
    assert yt2html.transcript_gaps(data) == {}


def test_subtitles_that_come_take_their_note_away(fake_ydl):
    info = {"subtitles": {"pl": caption_formats("Polish")}}
    gaps = {"transcript pl.author": {"reason": "refused", "again": True}}
    transcript = {"language": "en", "cues": []}
    class Refusing(fake_ydl):
        def urlopen(self, url):
            raise OSError("HTTP Error 429: Too Many Requests")

    yt2html.add_tracks(Refusing(), info, transcript, ["pl.author"], gaps)   # asked again later
    assert "tracks" not in transcript and gaps["transcript pl.author"]["again"] is True
    yt2html.caption_cache.clear()
    yt2html.add_tracks(fake_ydl(), info, transcript, ["pl.author"], gaps)
    assert list(transcript["tracks"]) == ["pl.author"] and gaps == {}


# --------------------------------------------------------------------------
# The page and its saved data as one (review B1): the page is made with its
# images before anything is written, and keeps the mark of its data
# --------------------------------------------------------------------------

def mark_of(page_path):
    return yt2html.read_page_metadata(page_path).get("yt2html:data")


def test_an_interrupted_run_leaves_the_data_and_the_page_as_they_were(capsys, saved, youtube,
                                                                    monkeypatch):
    """Ctrl+C while the page's images were downloaded, after a translation
    came: the data were saved without the page, and every later --json add
    found nothing missing, so the page never showed it (review B1)."""
    assert run(capsys, str(saved), "-o", str(saved.parent), "--json", "use",
               "--transcript", "plain")[0] == 0
    data, html = saved.read_bytes(), page(saved.parent).read_bytes()

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    fetch_images = yt2html.fetch_images
    monkeypatch.setattr(yt2html, "fetch_images", interrupted)
    code, _ = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                  "--transcript", "dual:pl")
    assert code == 130
    assert saved.read_bytes() == data and page(saved.parent).read_bytes() == html
    monkeypatch.setattr(yt2html, "fetch_images", fetch_images)
    assert yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--transcript", "dual:pl"]) == 0
    assert 'class="transcript bilingual"' in page(saved.parent).read_text("utf-8")


def test_the_page_keeps_the_mark_of_its_data(capsys, saved, youtube):
    assert run(capsys, str(saved), "-o", str(saved.parent), "--json", "use",
               "--transcript", "plain")[0] == 0
    assert mark_of(page(saved.parent)) == yt2html.data_mark(saved.read_bytes())
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl")
    assert code == 0 and "translation pl" in saved.read_text("utf-8")
    assert mark_of(page(saved.parent)) == yt2html.data_mark(saved.read_bytes())
    # nothing missing, the page made from these data: nothing said
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl")
    assert "Nothing missing" in out and "not made from these saved data" not in out
    # the data changed without the page (an edit, --json merge): said, the page left as it is
    data = json.loads(saved.read_text("utf-8"))
    data["title"] = "Edited by hand"
    saved.write_text(json.dumps(data), encoding="utf-8")
    html = page(saved.parent).read_bytes()
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl")
    assert code == 0 and page(saved.parent).read_bytes() == html
    assert ("The page was not made from these saved data (after --json merge, an interrupted "
            "run or an edit of the file); --json use makes it again from them.") in out
    # a page without the mark is not one made from them (the user, 07.12.2026: pages of
    # 0.12.3 and before no longer count as made from them)
    page(saved.parent).write_text(html.decode("utf-8").replace("yt2html:data", "yt2html:x"),
                                  encoding="utf-8")
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl")
    assert "not made from these saved data" in out


def test_a_page_without_saved_data_has_no_mark(capsys, saved, youtube, monkeypatch):
    def fetch(source, args):
        return json.loads(saved.read_text("utf-8"))

    monkeypatch.setattr(yt2html, "fetch_info", fetch)
    folder = saved.parent / "other"
    assert run(capsys, URL, "-o", str(folder))[0] == 0
    assert mark_of(page(folder)) is None


def test_a_download_without_captions_keeps_only_the_note(monkeypatch):
    """Since the series on the state of a copy (notes 5.4): no transcript key
    when none came, only the note; none either without --transcript."""
    class FakeYoutubeDL:
        def __init__(self, opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download):
            return {"id": "TESTVIDEO01"}

        def sanitize_info(self, info):
            return info

    monkeypatch.setattr(yt2html.yt_dlp, "YoutubeDL", FakeYoutubeDL)
    monkeypatch.setattr(yt2html, "add_watch_page_data", lambda ydl, info, cards=True: None)
    url = "https://www.youtube.com/watch?v=TESTVIDEO01"
    info = yt2html.fetch_info(url, yt2html.parse_args([url, "--transcript"]))
    assert yt2html.TRANSCRIPT_KEY not in info
    assert info[yt2html.NOT_SAVED_KEY]["transcript"]["reason"] == "the video has no captions"
    assert yt2html.transcript_asked(info)
    info = yt2html.fetch_info(url, yt2html.parse_args([url]))
    assert yt2html.TRANSCRIPT_KEY not in info and yt2html.NOT_SAVED_KEY not in info
    assert not yt2html.transcript_asked(info)


def test_the_watch_page_notes_stay_beside_the_transcript_and_video(monkeypatch):
    class FakeYoutubeDL:
        def __init__(self, opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download):
            return {"id": "TESTVIDEO01"}

        def sanitize_info(self, info):
            return info

    def unread(ydl, info, cards=True):
        gaps = {}
        yt2html.note_gap(gaps, "watch page", "could not be read (x)", again=False)
        info[yt2html.NOT_SAVED_KEY] = gaps

    monkeypatch.setattr(yt2html.yt_dlp, "YoutubeDL", FakeYoutubeDL)
    monkeypatch.setattr(yt2html, "add_watch_page_data", unread)
    url = "https://www.youtube.com/watch?v=TESTVIDEO01"
    info = yt2html.fetch_info(url, yt2html.parse_args([url, "--transcript"]))
    assert set(info[yt2html.NOT_SAVED_KEY]) == {"watch page", "transcript"}
    # --video ovr drops only the notes of --video
    gaps = yt2html.video_gaps(info[yt2html.NOT_SAVED_KEY], {}, ovr=True)
    assert set(gaps) == {"watch page", "transcript"}
    # --json refresh takes only the markers of a page read now: the note stays
    saved = {**info, yt2html.MARKERS_KEY: None}
    yt2html.refresh_saved(saved, {"id": "TESTVIDEO01", yt2html.MARKERS_KEY: []})
    assert "watch page" in saved[yt2html.NOT_SAVED_KEY]


def test_an_error_for_a_note_is_one_short_line():
    assert yt2html.error_line(OSError("offline")) == "offline"
    assert yt2html.error_line(ValueError("first\nsecond")) == "first"
    assert yt2html.error_line(KeyError()) == "KeyError"
    long = yt2html.error_line(ValueError("x" * 300))
    assert len(long) == 200 and long.endswith("…")
    assert yt2html.error_line(ValueError("y" * 200)) == "y" * 200


def comments_of(n):
    return [{"id": f"c{i}", "text": "x", "author": "a", "timestamp": i} for i in range(n)]


def test_the_comments_note_follows_them():
    """yt-dlp's fields stay as yt-dlp gave them; the note says why they are
    not all there (the user, 26.11.2026: variant A), and goes when they come."""
    today = dt.date.today().isoformat()
    info = {"comments": None, yt2html.COMMENTS_MESSAGE_KEY: "Comments are turned off."}
    yt2html.note_comments(info)
    assert info["comments"] is None   # as yt-dlp gave it
    assert info[yt2html.NOT_SAVED_KEY] == {"comments": {
        "reason": "Comments are turned off.", "date": today, "again": False}}
    info[yt2html.NOT_SAVED_KEY]["comments"]["date"] = "2026-11-01"   # the same reason: first day
    yt2html.note_comments(info)
    assert info[yt2html.NOT_SAVED_KEY]["comments"]["date"] == "2026-11-01"
    info = {"comments": None}
    yt2html.note_comments(info)
    assert info[yt2html.NOT_SAVED_KEY]["comments"]["reason"] == "none came, reason unknown"
    info.update(comments=comments_of(3), comment_count=None)   # Ctrl+C
    yt2html.note_comments(info)
    assert info[yt2html.NOT_SAVED_KEY]["comments"] == {
        "reason": "interrupted (Ctrl+C)", "date": today, "again": True}
    info["comment_count"] = 3   # all came
    info[yt2html.NOT_SAVED_KEY]["audio de"] = {"reason": "r", "again": True}
    yt2html.note_comments(info)
    assert info[yt2html.NOT_SAVED_KEY] == {"audio de": {"reason": "r", "again": True}}
    del info["comments"]   # not asked for: no note
    yt2html.note_comments(info)
    assert "comments" not in info[yt2html.NOT_SAVED_KEY]


def test_a_download_notes_comments_turned_off(monkeypatch):
    class FakeYoutubeDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download):
            return ({"id": "TESTVIDEO01", "comments": None, "comment_count": None}
                    if self.opts.get("getcomments") else {"id": "TESTVIDEO01"})

        def sanitize_info(self, info):
            return info

    def page(ydl, info, cards=True):
        info[yt2html.COMMENTS_MESSAGE_KEY] = "Comments are turned off."

    monkeypatch.setattr(yt2html.yt_dlp, "YoutubeDL", FakeYoutubeDL)
    monkeypatch.setattr(yt2html, "add_watch_page_data", page)
    url = "https://www.youtube.com/watch?v=TESTVIDEO01"
    info = yt2html.fetch_info(url, yt2html.parse_args([url, "--transcript"]))
    assert info["comments"] is None
    assert info[yt2html.NOT_SAVED_KEY]["comments"]["reason"] == "Comments are turned off."
    assert "transcript" in info[yt2html.NOT_SAVED_KEY]   # beside it
    info = yt2html.fetch_info(url, yt2html.parse_args([url, "--page", "comments:no"]))
    assert yt2html.NOT_SAVED_KEY not in info


def test_a_refresh_brings_the_rest_of_the_comments_and_the_note_goes():
    saved = {"comments": comments_of(2), "comment_count": None, yt2html.LIMIT_KEY: None,
             yt2html.NOT_SAVED_KEY: {"comments": {"reason": "interrupted (Ctrl+C)",
                                                  "date": "2026-11-20", "again": True}}}
    fresh = {"comments": comments_of(5), "comment_count": 5, yt2html.LIMIT_KEY: None}
    yt2html.refresh_saved(saved, fresh)
    assert len(saved["comments"]) == 5 and yt2html.NOT_SAVED_KEY not in saved
    # interrupted again: noted again
    yt2html.refresh_saved(saved, {"comments": comments_of(1), "comment_count": None,
                                  yt2html.LIMIT_KEY: None})
    assert saved[yt2html.NOT_SAVED_KEY]["comments"]["reason"] == "interrupted (Ctrl+C)"
    # turned off since: the saved comments stay, so does the state; no new note
    saved = {"comments": comments_of(2), "comment_count": 2, yt2html.LIMIT_KEY: None}
    yt2html.refresh_saved(saved, {"comments": None,
                                  yt2html.COMMENTS_MESSAGE_KEY: "Comments are turned off."})
    assert yt2html.NOT_SAVED_KEY not in saved and saved[yt2html.COMMENTS_CLOSED_KEY]


def test_fresh_player_data_name_the_bot_check(saved, youtube, monkeypatch, capsys):
    """--json add asks for fresh player data for what is missing: YouTube's
    request to confirm one is not a bot is said there too (the user,
    05.12.2026)."""
    monkeypatch.setattr(yt2html, "watch_bot_check",
                        lambda ydl: ["[youtube] x: Sign in to confirm you're not a bot"])
    yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add", "--transcript",
                  "plain,dual:pl"])
    assert youtube["extracted"] == 1
    assert ("  Note: YouTube asked to confirm you're not a bot, so some of the video's data may "
            "be missing; try later or with --cookies BROWSER") in capsys.readouterr().out


@pytest.mark.parametrize("mode", ["add", "refresh:kept"])
def test_an_html_file_that_is_not_a_page_is_not_read_as_data(capsys, saved, youtube, mode):
    """--json add and refresh took any file without an id for saved data (an
    index: a JSON error); the user, 30.12.2026."""
    folder = saved.parent
    (folder / "list.txt").write_text("TESTVIDEO01\n", encoding="utf-8")
    assert yt2html.main(["--index-only", str(folder / "list.txt"), "-o", str(folder)]) == 0
    (folder / "notes.html").write_text("<html><title>Mine</title></html>", encoding="utf-8")
    capsys.readouterr()
    # named as they are: each fails with its reason
    code, out = run(capsys, "list.html", "notes.html", "-o", str(folder), "--json", mode)
    assert code == 1 and youtube["extracted"] == 0
    assert "list.html: an index, not a video's page" in out
    assert "notes.html: not a video's page: no [VIDEO_ID] in its name" in out
    assert "Expecting value" not in out
    # by a pattern: passed over
    with pytest.raises(SystemExit):
        yt2html.main(["*.html", "-o", str(folder), "--json", mode])
    captured = capsys.readouterr()
    assert f"Skipped (an index, not a video's page): {folder / 'list.html'}" in captured.out
    assert "nothing to do: none of the files given is a video's page" in captured.err
    assert youtube["extracted"] == 0


def test_the_page_stays_with_the_way_to_make_it_again(capsys, saved, youtube):
    """Nothing missing for the command: the page stays, and the command that
    makes it with this one's options is given whole (the user, 30.12.2026)."""
    assert run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "use")[0] == 0
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--page", "cards:no,theme:dark", "--transcript", "plain,dual:fr,toc")
    assert code == 0 and youtube["extracted"] == 0
    assert "Nothing missing in the saved data; the page stays as it is: " in out
    assert ("[TESTVIDEO01].html (to make it again with these options: "
            f'yt2html TESTVIDEO01 -o "{saved.parent}" --json use --page cards:no,theme:dark '
            "--transcript plain,dual:fr,toc)") in out
    # without options: the command alone
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add")
    assert f'(to make it again with these options: yt2html TESTVIDEO01 -o "{saved.parent}" --json use)' in out
