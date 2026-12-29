"""The index of a list file (--index FILE, --index-only FILE)."""

import datetime as dt
import json
import re
import shutil
import struct
from pathlib import Path

import pytest
import yt_dlp

import yt2html
import yt2html_index as index

REAL_FETCH_PLAYLIST = yt2html.fetch_playlist   # before the fixture replaces it

DATA = Path(__file__).parent / "data"
PLAYLIST_ID = "PLtest1234567890"
PLAYLIST = f"https://www.youtube.com/playlist?list={PLAYLIST_ID}"
COURSE = json.loads((DATA / "playlist_kurs.json").read_text(encoding="utf-8"))  # real, flat
COVER = "data:image/jpeg;base64,Q09WRVI="


def url(n: int) -> str:
    return f"https://www.youtube.com/watch?v=TESTVIDEO0{n}"


def entry(n: int) -> dict:
    return {"_type": "url", "ie_key": "Youtube", "id": f"TESTVIDEO0{n}", "url": url(n),
            "title": f"Translated title {n}"}


@pytest.fixture
def youtube(monkeypatch, info):
    """Fake YouTube: playlists by id (a list of entries, or an error message);
    every video is the test video under its own id; `failing` gives errors."""

    class FakeYouTube:
        playlists = {PLAYLIST_ID: [entry(1), entry(2)]}
        failing = {}
        interrupt = set()
        fetched = []
        lists_read = []

    def fetch_info(source, args):
        FakeYouTube.fetched.append(source)
        video_id = yt2html.video_id_from_url(source)
        if video_id in FakeYouTube.interrupt:
            raise KeyboardInterrupt
        if video_id in FakeYouTube.failing:
            raise yt_dlp.utils.DownloadError(FakeYouTube.failing[video_id])
        return {**info, "id": video_id, "title": f"Original title {video_id[-1]}"}

    def fetch_playlist(source, args):
        FakeYouTube.lists_read.append(source)
        found = FakeYouTube.playlists.get(yt2html.playlist_id_from_url(source))
        if found is None or isinstance(found, str):
            raise yt_dlp.utils.DownloadError(found or "ERROR: [youtube:tab] x: offline")
        return {"title": "Test playlist", "channel": "Channel",
                "uploader_url": "https://www.youtube.com/@Channel",
                "channel_url": "https://www.youtube.com/channel/UCx", "playlist_count": 3,
                "description": "About the playlist.", "entries": found}

    monkeypatch.setattr(yt2html, "fetch_info", fetch_info)
    monkeypatch.setattr(yt2html, "fetch_playlist", fetch_playlist)
    return FakeYouTube


def write_list(tmp_path, text: str, name="series.txt") -> str:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def page(folder: Path, video_id: str, name: str | None = None, **meta) -> Path:
    """A page as yt2html writes it (only what the index reads)."""
    tags = {"metadata": "2", "video-id": video_id, "title": f"Title of {video_id}",
            "duration": "1308", "language": "pl", **meta}
    path = folder / (name or f"Page {video_id} [{video_id}].html")
    path.write_text("<!DOCTYPE html>\n<head>\n" + "".join(
        f'<meta name="yt2html:{key}" content="{yt2html.esc(value)}">\n'
        for key, value in tags.items() if value is not None)
        + "<title>t</title>\n</head><body>content</body>", encoding="utf-8")
    return path


def build(tmp_path, text: str, playlists: dict | None = None, folder: Path | None = None):
    """(page, builder) for a list file over a folder (tmp_path by default)."""
    listing = index.read_list_file(write_list(tmp_path, text))
    return index.render_index(listing, playlists or {}, folder or tmp_path)


def html(tmp_path, text: str, playlists: dict | None = None, folder: Path | None = None) -> str:
    return build(tmp_path, text, playlists, folder)[0]


def body(page_html: str) -> str:
    main = re.split(r'<main class="page index[^"]*">', page_html, maxsplit=1)[1]
    return main.split("<footer", 1)[0]


def rows(page_html: str) -> list[str]:
    return re.findall(r'<div class="row[^"]*">.*?</div></div>(?=\n|$)', body(page_html))


def blocks(page_html: str) -> list[str]:
    """Each block of the index (title, notes, chapters, rows) as a short code:
    'h2 d0 1 Part', 'row d1 2', 'note d0'."""
    found = []
    for line in body(page_html).strip().split("\n"):
        tag = re.match(r'<(\w+) class="([^"]*)"', line)
        if not tag:
            continue
        kind, classes = tag.group(1), tag.group(2).split()
        number = re.search(r'<span class="num">(\d+)</span>', line)
        number = number.group(1) if number else "-"
        if kind.startswith("h") and kind != "h1":
            text = re.search(r'<span class="text">(.*?)</span>', line).group(1)
            found.append(f"{kind} {classes[1]} {number} {text}".rstrip())
        elif "row" in classes:
            found.append(f"row {classes[1]} {number}")
        elif "note" in classes:
            found.append(f"note {classes[1]}")
    return found


def playlist(*ids: str, title="Test playlist", **extra) -> dict:
    return {"title": title, "channel": "Channel", "channel_url": "https://www.youtube.com/@Channel",
            "count": len(ids), "description": "", "entries": list(ids), **extra}


# Structure: chapters, playlists, numbers --------------------------------------------

def test_a_lone_playlist_puts_its_videos_in_its_place(tmp_path):
    result = html(tmp_path, f"{PLAYLIST_ID}\n", {PLAYLIST_ID: playlist("TESTVIDEO01", "TESTVIDEO02")})
    assert blocks(result) == ["note d0", "row d0 1", "row d0 2"]
    assert '<h1 class="title">Test playlist</h1>' in result   # the only playlist, no "#"


def test_two_playlists_become_chapters(tmp_path):
    lists = {PLAYLIST_ID: playlist("TESTVIDEO01"), "PLother000001": playlist("TESTVIDEO02",
                                                                             title="Other")}
    result = html(tmp_path, f"# Two\n{PLAYLIST_ID}\nPLother000001\n", lists)
    assert blocks(result) == ["h2 d0 1 Test playlist", "note d0", "row d1 1",
                              "h2 d0 2 Other", "note d0", "row d1 1"]


def test_a_playlist_next_to_a_video_becomes_a_chapter_one_level_lower(tmp_path):
    result = html(tmp_path, f"## Part\nTESTVIDEO03\n{PLAYLIST_ID}\n",
                  {PLAYLIST_ID: playlist("TESTVIDEO01", "TESTVIDEO02")})
    assert blocks(result) == ["h2 d0 1 Part", "row d1 1", "h3 d1 1 Test playlist", "note d1",
                              "row d2 1", "row d2 2"]
    assert "<title>Test playlist</title>" in result     # the only playlist of the file


def test_at_the_lowest_level_a_playlist_stands_next_to_the_others(tmp_path):
    result = html(tmp_path, f"# T\n#### Deep\nTESTVIDEO03\n{PLAYLIST_ID}\nTESTVIDEO04\n",
                  {PLAYLIST_ID: playlist("TESTVIDEO01", "TESTVIDEO02")})
    assert blocks(result) == ["h4 d2 1 Deep", "row d3 1", "note d2", "row d3 2", "row d3 3",
                              "row d3 4"]


def test_an_empty_heading_over_a_lone_playlist_takes_its_title(tmp_path):
    lists = {PLAYLIST_ID: playlist("TESTVIDEO01")}
    result = html(tmp_path, f"# T\n##\n{PLAYLIST_ID}\n## Mine\n{PLAYLIST_ID}\n## Last\n###\n"
                            "TESTVIDEO02\n", lists)
    assert blocks(result) == ["h2 d0 1 Test playlist", "note d0", "row d1 1",
                              "h2 d0 2 Mine", "note d0", "row d1 1",       # the heading wins
                              "h2 d0 3 Last", "h3 d1 1", "row d2 1"]       # empty, numbered


def test_a_title_of_ones_own_over_a_playlist(tmp_path):
    lists = {PLAYLIST_ID: playlist("TESTVIDEO01")}
    assert "<title>My course</title>" in html(tmp_path, f"= My course\n{PLAYLIST_ID}\n", lists)
    result = html(tmp_path, f"# T\n= My course\n{PLAYLIST_ID}\nTESTVIDEO02\n##\n= Inner\n"
                            f"{PLAYLIST_ID}\n## Heading\n= Loses\n{PLAYLIST_ID}\n", lists)
    assert blocks(result)[0] == "h2 d0 1 My course"                # its chapter
    assert "h2 d0 2 Inner" in blocks(result)                      # the empty heading
    assert "h2 d0 3 Heading" in blocks(result)                    # the heading's own text wins
    # the playlist's own note still names it as on YouTube
    assert result.count(f'<a href="{PLAYLIST}" target="_blank" rel="noopener noreferrer">'
                        f'Test playlist</a>') == 3


def test_numbers_start_at_one_on_each_level_and_skip_notes(tmp_path):
    """Chapters numbered among chapters, videos among videos (26.12.2026;
    until 0.16.9 one count of both)."""
    result = html(tmp_path, "# T\n> Intro\nTESTVIDEO01\n## A\n> About A\nTESTVIDEO02\n"
                            "### A1\nTESTVIDEO03\nTESTVIDEO04\n### A2\n## B\n")
    # notes on their own at the indent of their chapter (the list's at the title's)
    assert blocks(result) == ["note d0", "row d0 1", "h2 d0 1 A", "note d0", "row d1 1",
                              "h3 d1 1 A1", "row d2 1", "row d2 2", "h3 d1 2 A2", "h2 d0 2 B"]


def test_a_skipped_level_is_shown_as_written(tmp_path):
    assert blocks(html(tmp_path, "### Deep first\nTESTVIDEO01\n")) == ["h3 d1 1 Deep first",
                                                                       "row d2 1"]


def test_no_numbers(tmp_path):
    result = html(tmp_path, "!numbers: no\n## A\nTESTVIDEO01\n")
    assert blocks(result) == ["h2 d0 - A", "row d1 -"]          # the indents stay
    assert 'class="num"' not in result


def test_two_playlists_give_no_title(tmp_path):
    lists = {PLAYLIST_ID: playlist("TESTVIDEO01"), "PLother000001": playlist("TESTVIDEO02")}
    assert "<title>series</title>" in html(tmp_path, f"{PLAYLIST_ID}\nPLother000001\n", lists)


def test_title_from_the_file_name(tmp_path):
    result = html(tmp_path, "#\nTESTVIDEO01\n")
    assert "<title>series</title>" in result and '<h1 class="title">series</h1>' in result


def test_the_same_video_twice_has_two_rows(tmp_path):
    assert len(rows(html(tmp_path, "TESTVIDEO01\nTESTVIDEO01\n"))) == 2


# Rows: what is in the folder ---------------------------------------------------

def test_a_video_with_its_page_and_file(tmp_path):
    page(tmp_path, "TESTVIDEO01", name="My page & co [TESTVIDEO01].html", cover=COVER,
         language="en-US")
    (tmp_path / "Title [TESTVIDEO01].mp4").write_bytes(b"")
    row, = rows(html(tmp_path, "TESTVIDEO01\n"))
    assert '<div class="row d0">' in row
    # the thumbnail plays the file (its address relative to the index)
    assert (f'<span class="thumb" data-file="Title%20%5BTESTVIDEO01%5D.mp4"><img src="{COVER}" '
            'alt=""><span class="time">21:48</span></span>') in row
    assert ('<a class="name" href="My%20page%20%26%20co%20%5BTESTVIDEO01%5D.html" '
            'target="_blank" rel="noopener noreferrer">Title of TESTVIDEO01</a>') in row
    # language as in the data, in small letters; the format with the file's name;
    # YouTube with the original title
    assert ('<div class="line">en-us · <span title="Title [TESTVIDEO01].mp4">MP4</span> · '
            f'<a href="{url(1)}" target="_blank" rel="noopener noreferrer" '
            'title="Title of TESTVIDEO01">YouTube</a></div>') in row


def test_only_the_page(tmp_path):
    page(tmp_path, "TESTVIDEO01", cover=COVER)
    row, = rows(html(tmp_path, "TESTVIDEO01\n"))
    assert '<div class="row d0 missing">' in row
    assert f'<span class="thumb off"><img src="{COVER}" alt="">' in row      # dimmed, with time
    assert '<span class="time">21:48</span>' in row
    assert 'pl · <span class="miss">only the page downloaded</span> · <a href=' in row


def test_a_video_no_longer_on_youtube(tmp_path):
    page(tmp_path, "TESTVIDEO01", unavailable="2026-12-03T14:05")
    (tmp_path / "x [TESTVIDEO01].webm").write_bytes(b"")
    row, = rows(html(tmp_path, "TESTVIDEO01\n"))
    assert ('· WEBM</span> · <span class="miss" title="Title of TESTVIDEO01">no longer on '
            'YouTube</span></div>') in row.replace('<span title="x [TESTVIDEO01].webm">', "")
    assert "YouTube</a>" not in row


def test_console_notes_follow_the_lines(tmp_path):
    result, builder = build(tmp_path, "clip.mp4\nTESTVIDEO01\nother.mkv\n")
    assert [note.split(":")[0] for note in builder.console_notes(advice=True)] == [
        "line 1", "line 2", "line 3"]


def test_not_downloaded(tmp_path):
    result, builder = build(tmp_path, "TESTVIDEO01\nOld name [TESTVIDEO02].html\n"
                                      "= Mine\nTESTVIDEO03\n")
    first, second, third = rows(result)
    assert '<span class="thumb off empty"></span>' in first
    assert '<span class="name"><span class="id">TESTVIDEO01</span></span>' in first
    assert ('<span class="miss">not downloaded</span> · '
            f'<a href="{url(1)}" target="_blank" rel="noopener noreferrer">YouTube</a>') in first
    assert '<span class="name">Old name</span>' in second         # from the name in the line
    assert '<span class="name">Mine</span>' in third
    assert builder.console_notes(advice=True)[:2] == [
        "line 1: TESTVIDEO01 not downloaded (--index downloads it)",
        "line 2: TESTVIDEO02 not downloaded (--index downloads it)"]
    assert builder.console_notes(advice=False)[0] == "line 1: TESTVIDEO01 not downloaded"


def test_titles_never_come_from_the_entries_of_a_playlist(tmp_path):
    # YouTube sends the entries' titles translated (the course is Polish; these are English)
    data = {COURSE["id"]: playlist(*[e["id"] for e in COURSE["entries"]])}
    result, builder = build(tmp_path, f"{COURSE['id']}\n", data)
    assert "Python Fundamentals" not in result
    assert f'<span class="id">{COURSE["entries"][2]["id"]}</span>' in result
    assert builder.console_notes(advice=True) == ["line 1: 16 videos not downloaded "
                                                  "(--index downloads them)"]


def test_formats_of_an_unfinished_video_download_are_not_the_video(tmp_path):
    """As on the page: "Title [ID].f399.mp4" (video only, left by an
    interrupted --video) is not the video, also beside the finished file."""
    page(tmp_path, "TESTVIDEO01")
    mp4(tmp_path / "Title [TESTVIDEO01].f399.mp4", 65)
    (tmp_path / "Title [TESTVIDEO01].f251.webm").write_bytes(b"audio only")
    mp4(tmp_path / "Title [TESTVIDEO01].temp.mp4", 65)       # a joining that did not finish
    row, = rows(html(tmp_path, "TESTVIDEO01\n"))
    assert "data-file" not in row and "f399" not in row and "temp" not in row
    mp4(tmp_path / "Title [TESTVIDEO01].mp4", 65)
    row, = rows(html(tmp_path, "TESTVIDEO01\n"))
    assert 'data-file="Title%20%5BTESTVIDEO01%5D.mp4"' in row and "f399" not in row
    assert yt2html.video_files(tmp_path, "TESTVIDEO01") == [tmp_path / "Title [TESTVIDEO01].mp4"]


def test_several_pages_and_several_videos_each_get_a_note(tmp_path, capsys):
    page(tmp_path, "TESTVIDEO01", "A [TESTVIDEO01].html")
    page(tmp_path, "TESTVIDEO01", "B [TESTVIDEO01].html")
    mp4(tmp_path / "A [TESTVIDEO01].mp4", 65)
    mp4(tmp_path / "B [TESTVIDEO01].mp4", 65)
    html(tmp_path, "TESTVIDEO01\n")
    out = capsys.readouterr().out
    assert "Note: several pages for [TESTVIDEO01]" in out
    assert "Note: several video files for [TESTVIDEO01]" in out


def test_a_title_of_ones_own_wins_over_the_page(tmp_path):
    page(tmp_path, "TESTVIDEO01")
    row, = rows(html(tmp_path, "= Episode one\nTESTVIDEO01\n"))
    assert '>Episode one</a>' in row and 'title="Title of TESTVIDEO01">YouTube' in row


def test_a_video_file_without_a_page(tmp_path):
    mp4(tmp_path / "Clip name [TESTVIDEO01].mp4", 65)
    result, builder = build(tmp_path, "TESTVIDEO01\n")
    row, = rows(result)
    assert '<div class="row d0">' in row and '<span class="name">Clip name</span>' in row
    assert ('<span class="thumb format" data-file="Clip%20name%20%5BTESTVIDEO01%5D.mp4">MP4'
            '<span class="time">1:05</span></span>') in row
    assert builder.console_notes(advice=True) == [          # after --index-only
        "line 1: TESTVIDEO01 has a video file but no page (Clip name [TESTVIDEO01].mp4) "
        "(--index makes it)"]
    assert builder.console_notes(advice=False) == [         # after --index: no advice
        "line 1: TESTVIDEO01 has a video file but no page (Clip name [TESTVIDEO01].mp4)"]


def test_a_file_of_ones_own(tmp_path):
    mp4(tmp_path / "Holiday 2026.mp4", 2282)
    row, = rows(html(tmp_path, "Holiday 2026.mp4\n"))
    assert ('<span class="thumb format" data-file="Holiday%202026.mp4">MP4'
            '<span class="time">38:02</span></span>') in row
    assert '<span class="name">Holiday 2026</span>' in row       # plain text: no page
    assert '<div class="line"><span title="Holiday 2026.mp4">MP4</span></div>' in row
    assert "YouTube" not in row
    named, = rows(html(tmp_path, "= Our trip\nHoliday 2026.mp4\n"))
    assert '<span class="name">Our trip</span>' in named


def test_a_file_name_like_an_address_is_a_file(tmp_path):
    """"YouTube.Rewind.2018.mp4" starts like an address copied without
    https:// but has no "/" after the host (review C3)."""
    assert index.link_line("YouTube.Rewind.2018.mp4") == ("file", "YouTube.Rewind.2018.mp4")
    assert index.link_line("youtube.com/watch?v=TESTVIDEO01") == ("video", "TESTVIDEO01")
    assert index.link_line("www.youtube.com/watch?v=TESTVIDEO01") == ("video", "TESTVIDEO01")
    assert index.link_line("youtu.be/TESTVIDEO01") == ("video", "TESTVIDEO01")


def test_a_bracket_that_only_looks_like_an_id(tmp_path, capsys):
    """"Tatry [1080p_60fps].mp4": eleven characters in brackets, but the file
    lies in the folder and no page or data has that id: one's own file
    (review B11; the user, 07.12.2026), nothing asked of YouTube."""
    mp4(tmp_path / "Tatry [1080p_60fps].mp4", 65)
    mp4(tmp_path / "Clip [TESTVIDEO01].mp4", 5)
    (tmp_path / "Photo [1080p_60fpz].jpg").write_bytes(b"x")
    page(tmp_path, "TESTVIDEO01")
    listing = index.read_list_file(write_list(tmp_path, "Tatry [1080p_60fps].mp4\n"
                                                        "Gone [1080p_60fpx].mp4\n"
                                                        "Clip [TESTVIDEO01].mp4\n"
                                                        "Photo [1080p_60fpz].jpg\n"
                                                        "1080p_60fps\n"))
    index.settle_own_files(listing, tmp_path)
    assert [(i.kind, i.ref) for i in listing.items()] == [
        ("file", "Tatry [1080p_60fps].mp4"),       # there, no page: one's own
        ("video", "1080p_60fpx"),                  # not in the folder: as written
        ("video", "TESTVIDEO01"),                  # its page is there: the video
        ("video", "1080p_60fpz"),                  # no video ending: as written
        ("video", "1080p_60fps")]                  # an id alone stays an id
    (tmp_path / "x [1080p_60fps].info.json").write_text("{}", "utf-8")   # saved data: a video
    listing = index.read_list_file(write_list(tmp_path, "Tatry [1080p_60fps].mp4\n"))
    index.settle_own_files(listing, tmp_path)
    assert [i.kind for i in listing.items()] == ["video"]
    # in a run: --index-only shows it as one's own file
    (tmp_path / "x [1080p_60fps].info.json").unlink()
    listed = write_list(tmp_path, "Tatry [1080p_60fps].mp4\n")
    assert yt2html.main(["--index-only", listed, "-o", str(tmp_path)]) == 0
    built = (tmp_path / "series.html").read_text("utf-8")
    assert 'data-file="Tatry%20%5B1080p_60fps%5D.mp4"' in built and "YouTube" not in built.split("<main", 1)[1].split("<footer", 1)[0]


def test_a_file_of_ones_own_that_is_not_there(tmp_path):
    result, builder = build(tmp_path, "Missing.mkv\n")
    row, = rows(result)
    assert ('<div class="row d0 missing"><span class="thumb off empty"></span><div class="info">'
            '<div class="title"><span class="num">1</span> <span class="name">Missing</span></div>'
            in row)
    assert '<span class="miss" title="Missing.mkv">file not found</span>' in row
    assert builder.console_notes(advice=True) == [
        f"line 1: file not found: Missing.mkv (looked for in {tmp_path}; check the name)"]


def test_no_thumbnails(tmp_path):
    page(tmp_path, "TESTVIDEO01", cover=COVER)
    (tmp_path / "x [TESTVIDEO01].mp4").write_bytes(b"")
    page(tmp_path, "TESTVIDEO02")
    result = html(tmp_path, "!thumbnails: no\nTESTVIDEO01\nTESTVIDEO02\nTESTVIDEO03\n")
    first, second, third = rows(result)
    assert COVER not in result and 'class="thumb' not in result
    assert (f'<span class="play" data-file="x%20%5BTESTVIDEO01%5D.mp4">{index.PLAY_ICON}</span>'
            in first)
    assert '<div class="line">21:48 · pl · <span title=' in first     # the time in the line
    assert '<span class="play off">' in second and "data-file" not in second + third
    assert '21:48 · pl · <span class="miss">' in second
    assert '<span class="play off">' in third and '<div class="line"><span class="miss">' in third


def test_no_thumbnails_and_no_duration(tmp_path):
    page(tmp_path, "TESTVIDEO01", duration=None)
    row, = rows(html(tmp_path, "!thumbnails: no\nTESTVIDEO01\n"))
    assert '<div class="line">pl · <span class="miss">' in row


def test_a_folder_is_no_file(tmp_path):
    (tmp_path / "clip.mp4").mkdir()
    assert "file not found" in html(tmp_path, "clip.mp4\n")


def test_a_page_of_an_older_version(tmp_path):
    page(tmp_path, "TESTVIDEO01", metadata=None, duration=None, language=None)
    result, builder = build(tmp_path, "TESTVIDEO01\n")
    assert ">Title of TESTVIDEO01</a>" in result      # what can be read is shown
    assert builder.console_notes(advice=False) == [
        "Made by an older version, without the data the index needs (make it again): "
        "Page TESTVIDEO01 [TESTVIDEO01].html"]


def test_an_unreadable_playlist_keeps_its_place(tmp_path):
    result = html(tmp_path, f"# T\n= My course\n{PLAYLIST_ID}\nTESTVIDEO01\n", {PLAYLIST_ID: None})
    first, second = rows(result)
    assert '<span class="name">My course</span>' in first
    assert ('<span class="miss">playlist could not be read</span> · '
            f'<a href="{PLAYLIST}" target="_blank" rel="noopener noreferrer">YouTube</a>') in first
    assert blocks(result) == ["row d0 1", "row d0 2"]
    # alone: no title from it
    assert "<title>series</title>" in html(tmp_path, f"{PLAYLIST_ID}\n", {PLAYLIST_ID: None})


# Notes ----------------------------------------------------------------------------


def test_text_like_the_inner_mark_is_no_link():
    # a list file cannot hold a zero byte (it is refused as UTF-16), but
    # note_html() still takes no text for its own marks
    assert index.note_html("[a](https://a.org) \x000\x00") == (
        '<a href="https://a.org" target="_blank" rel="noopener noreferrer">a</a> 0')


@pytest.mark.parametrize("note, shown", [
    ("**Bold** and *italic* and _too_", "<strong>Bold</strong> and <em>italic</em> and <em>too</em>"),
    ("snake_case_name and 2*3*4", "snake_case_name and 2*3*4"),
    ("**not closed and * alone", "**not closed and * alone"),
    ("<b>tags</b> & such", "&lt;b&gt;tags&lt;/b&gt; &amp; such"),
    ("www.example.org #tag @channel 1:23", "www.example.org #tag @channel 1:23"),
    # links: simplified Markdown (the user, 20.11.2026); a bare address is text
    ("See https://example.org/a_b_c.", "See https://example.org/a_b_c."),
    # a bare address keeps what it is written with, emphasis round it works
    # (review E4)
    ("https://x.org/_a_/*b*/_c_ and https://x.org/*a*b*", "https://x.org/_a_/*b*/_c_ and https://x.org/*a*b*"),
    ("*https://x.org* _http://x.org/_a_/b_ **https://x.org.** ((https://x.org))",
     '<em>https://x.org</em> <em>http://x.org/_a_/b</em> <strong>https://x.org.</strong> '
     '<span class="aside">https://x.org</span>'),
    ("https://x.org/?a=1&b=<2>", "https://x.org/?a=1&amp;b=&lt;2&gt;"),
    ("xhttps://x.org/_a_", "xhttps://x.org/<em>a</em>"),   # an address starts with http
    # emphasis crossing another one stays as written: no broken HTML (review E4)
    ("x **a *b** c*", "x <strong>a *b</strong> c*"),
    ("*a **b* c**", '*a <strong>b* c</strong>'),
    ("**a ((b** c)) ((a *b)) c*", '**a <span class="aside">b** c</span> <span class="aside">a *b</span> c*'),
    ("*a **b** c* **a *b* c**", "<em>a <strong>b</strong> c</em> <strong>a <em>b</em> c</strong>"),
    ("See [the docs](https://example.org/a_b_c).",
     'See <a href="https://example.org/a_b_c" target="_blank" rel="noopener noreferrer">'
     'the docs</a>.'),
    ("[](http://example.org/x?a=1&b=2)",       # empty brackets: the address shows
     '<a href="http://example.org/x?a=1&amp;b=2" target="_blank" rel="noopener noreferrer">'
     'http://example.org/x?a=1&amp;b=2</a>'),
    ("**[bold](https://e.org)** [a_b *c*](https://e.org/d_e_f)",   # emphasis round, not in
     '<strong><a href="https://e.org" target="_blank" rel="noopener noreferrer">bold</a></strong>'
     ' <a href="https://e.org/d_e_f" target="_blank" rel="noopener noreferrer">a_b *c*</a>'),
    ("[<b>](https://e.org) [x](https://e.org/a(b)c)",   # text escaped; ")" ends the address
     '<a href="https://e.org" target="_blank" rel="noopener noreferrer">&lt;b&gt;</a> '
     '<a href="https://e.org/a(b" target="_blank" rel="noopener noreferrer">x</a>c)'),
    ("[x] (https://e.org) [x](e.org) [x](ftp://e.org) [x](https://e.org [x](https://e .org)",
     "[x] (https://e.org) [x](e.org) [x](ftp://e.org) [x](https://e.org [x](https://e .org)"),
    ("two [a](https://a.org) and [b](https://b.org)",
     'two <a href="https://a.org" target="_blank" rel="noopener noreferrer">a</a> and '
     '<a href="https://b.org" target="_blank" rel="noopener noreferrer">b</a>'),
    # ((grey)): the colour of what the program adds (the user, 22.11.2026)
    ("Three parts ((the last one from 2024))",
     'Three parts <span class="aside">the last one from 2024</span>'),
    ("((**note:** see [this](https://e.org))) and **bold ((grey))**",   # with the others
     '<span class="aside"><strong>note:</strong> see <a href="https://e.org" target="_blank" '
     'rel="noopener noreferrer">this</a></span> and <strong>bold <span class="aside">grey'
     '</span></strong>'),
    ("((one)) and ((two))", '<span class="aside">one</span> and <span class="aside">two</span>'),
    # brackets inside in pairs (the user's playlist line, 22.11.2026)
    ("16 videos (((06.07.2020–16.06.2025))) · Channel",
     '16 videos <span class="aside">(06.07.2020–16.06.2025)</span> · Channel'),
    ("((see (x) and (y)))", '<span class="aside">see (x) and (y)</span>'),
    ("((a) b)) and ((c (d))", "((a) b)) and ((c (d))"),         # a bracket without its pair
    ("((x (y (z)) w))", "((x (y (z)) w))"),                     # pairs inside pairs: as written
    ("(( spaced )) and ((end ))", "(( spaced )) and ((end ))"),   # as written
    ("(()), f(x) and ((not closed", "(()), f(x) and ((not closed"),
])
def test_note_formatting(tmp_path, note, shown):
    assert f'<div class="note d0"><p>{shown}</p></div>' in html(tmp_path, f"> {note}\n")


# !order (the user, 26.12.2026) ------------------------------------------------------

def sequence(page_html: str) -> list[str]:
    """The index's blocks in order: chapters by their text, notes by their
    first words, rows by their video id (or own file's name)."""
    found = []
    for line in body(page_html).strip().split("\n"):
        if re.match(r"<h[2-4] ", line):
            found.append("# " + re.search(r'<span class="text">(.*?)</span>', line).group(1))
        elif line.startswith('<div class="note d'):
            note = re.search(r"<p>(.*?)</p>", line) or re.search(r'class="note[^"]*">(.*?)<', line)
            found.append(("> " + note.group(1).split("<")[0]).rstrip())
        elif line.startswith('<div class="row'):
            ref = (re.search(r"watch\?v=([\w-]{11})", line) or re.search(r"list=([\w-]+)", line)
                   or re.search(r'title="([^"]+)"', line))
            found.append(ref.group(1))
    return found


def dated(tmp_path, **days):
    """Pages published on the given days (id=YYYY-MM-DD)."""
    for video_id, day in days.items():
        page(tmp_path, video_id, published=day)


def test_order_list_is_the_default_and_keeps_the_file_s_order(tmp_path):
    dated(tmp_path, TESTVIDEO01="2023-01-01", TESTVIDEO02="2020-01-01")
    text = "TESTVIDEO01\nTESTVIDEO02\n"
    assert sequence(html(tmp_path, text)) == ["TESTVIDEO01", "TESTVIDEO02"]
    assert sequence(html(tmp_path, "!order: list\n" + text)) == ["TESTVIDEO01", "TESTVIDEO02"]


def test_order_oldest_and_newest_sort_each_level_and_keep_the_rest_in_place(tmp_path):
    dated(tmp_path, TESTVIDEO01="2023-01-01", TESTVIDEO02="2020-01-01",
          TESTVIDEO03="2021-06-01", TESTVIDEO04="2019-01-01", TESTVIDEO05="2024-01-01")
    text = ("> The list note\nTESTVIDEO01\nTESTVIDEO02\n## Part\n> Its note\n"
            "TESTVIDEO03\n> goes with 03\nTESTVIDEO04\n### Sub\nTESTVIDEO05\nTESTVIDEO06\n")
    assert sequence(html(tmp_path, "!order: oldest\n" + text)) == [
        "> The list note", "TESTVIDEO02", "TESTVIDEO01", "# Part", "> Its note",
        "TESTVIDEO04", "TESTVIDEO03", "# Sub", "TESTVIDEO05", "TESTVIDEO06"]
    result = html(tmp_path, "!order: newest\n" + text)
    assert sequence(result) == [
        "> The list note", "TESTVIDEO01", "TESTVIDEO02", "# Part", "> Its note",
        "TESTVIDEO03", "TESTVIDEO04", "# Sub", "TESTVIDEO05", "TESTVIDEO06"]
    third = rows(html(tmp_path, "!order: oldest\n" + text))[3]     # 03 with its note
    assert "watch?v=TESTVIDEO03" in third and "goes with 03" in third


def test_order_without_a_day_last_and_same_days_as_in_the_list(tmp_path):
    dated(tmp_path, TESTVIDEO01="2020-01-01", TESTVIDEO02="2020-01-01",
          TESTVIDEO03="2019-01-01")
    text = "TESTVIDEO09\nTESTVIDEO01\nTESTVIDEO08\nTESTVIDEO02\nTESTVIDEO03\n"
    assert sequence(html(tmp_path, "!order: oldest\n" + text)) == [
        "TESTVIDEO03", "TESTVIDEO01", "TESTVIDEO02", "TESTVIDEO09", "TESTVIDEO08"]
    assert sequence(html(tmp_path, "!order: newest\n" + text)) == [
        "TESTVIDEO01", "TESTVIDEO02", "TESTVIDEO03", "TESTVIDEO09", "TESTVIDEO08"]


def test_order_by_the_day_a_row_shows_also_a_month_or_a_year_alone(tmp_path):
    dated(tmp_path, TESTVIDEO01="2019-05-10", TESTVIDEO02="2019-05-01",
          TESTVIDEO03="2018-01-01")
    shutil.copy(DATA / "short.webm", tmp_path / "mine.webm")
    shutil.copy(DATA / "short.webm", tmp_path / "other.webm")
    # "= !date:" stands above its video: 03 given 2019 (its page says 2018), 02 given
    # 05.2019, 01 from its page 10.05.2019; one's own file by its own date, or last
    text = ("!order: oldest\n!dates: no\nTESTVIDEO01\n= !date: 05.2019\nTESTVIDEO02\n"
            "= !date: 2019\nTESTVIDEO03\nother.webm\n= !date: 01.06.2019\nmine.webm\n")
    assert sequence(html(tmp_path, text)) == [
        "TESTVIDEO03", "TESTVIDEO02", "TESTVIDEO01", "mine.webm", "other.webm"]


def test_order_leaves_a_playlist_in_its_place_and_order(tmp_path):
    dated(tmp_path, TESTVIDEO01="2023-01-01", TESTVIDEO02="2020-01-01",
          TESTVIDEO03="2024-01-01", TESTVIDEO04="2019-01-01")
    lists = {"PLtest0000000000000001": playlist("TESTVIDEO03", "TESTVIDEO04")}
    text = "!order: oldest\n## Part\nTESTVIDEO01\nPLtest0000000000000001\nTESTVIDEO02\n"
    assert sequence(html(tmp_path, text, lists)) == [
        "# Part", "TESTVIDEO02", "# Test playlist", "> Playlist", "TESTVIDEO03", "TESTVIDEO04",
        "TESTVIDEO01"]
    # one that could not be read stays in its place too
    unread = {"PLtest0000000000000001": None}
    assert sequence(html(tmp_path, text, unread)) == [
        "# Part", "TESTVIDEO02", "PLtest0000000000000001", "TESTVIDEO01"]
    # a playlist alone at its level (its videos in its place) keeps its order too
    alone = "!order: oldest\n## Part\nPLtest0000000000000001\n"
    assert sequence(html(tmp_path, alone, lists))[-2:] == ["TESTVIDEO03", "TESTVIDEO04"]


def test_order_numbers_follow_it(tmp_path):
    dated(tmp_path, TESTVIDEO01="2023-01-01", TESTVIDEO02="2020-01-01")
    found = rows(html(tmp_path, "!order: oldest\nTESTVIDEO01\nTESTVIDEO02\n"))
    assert ['<span class="num">1</span>' in found[0], "TESTVIDEO02" in found[0]] == [True, True]


# Times in a video's note (the user, 23.12.2026) ------------------------------------

YT = "https://www.youtube.com/watch?v=TESTVIDEO01&amp;t="


def note_of(tmp_path, text: str) -> str:
    """The note of the only row of the list."""
    row, = rows(html(tmp_path, text))
    return re.search(r'<div class="note"><p>(.*?)</p></div>', row).group(1)


def played(seconds: int, href: str, text: str) -> str:
    return (f'<a class="t" data-t="{seconds}" href="{href}" target="_blank" '
            f'rel="noopener noreferrer">{text}</a>')


def youtube_only(seconds: int, text: str) -> str:
    return f'<a href="{YT}{seconds}s" target="_blank" rel="noopener noreferrer">{text}</a>'


def test_times_in_the_note_of_a_video_with_its_file_play_it(tmp_path):
    page(tmp_path, "TESTVIDEO01", duration="1308")
    (tmp_path / "Page TESTVIDEO01 [TESTVIDEO01].webm").write_bytes(b"")
    note = note_of(tmp_path, "TESTVIDEO01\n> From 3:15 to 1:02:03, 21:48 is the end\n")
    assert note == (f'From {played(195, f"{YT}195s", "3:15")} to 1:02:03, '
                    f'{played(1308, f"{YT}1308s", "21:48")} is the end')


@pytest.mark.parametrize("text, shown", [
    ("21:49 1:00:00 4:61 1:60:00 99:99", "21:49 1:00:00 4:61 1:60:00 99:99"),   # no time of it
    ("\\3:15 and \\0:00", "3:15 and 0:00"),        # a backslash keeps a time text
    ("\\21:49 and \\4:61 and \\x", "\\21:49 and \\4:61 and \\x"),   # else as written
    ("a3:15 3:15a 1.3:15 3:15:1 12:3:15", "a3:15 3:15a 1.3:15 3:15:1 12:3:15"),   # inside more
    ("[at 3:15](https://e.org/3:15) https://e.org/?t=3:15",            # in links and addresses
     '<a href="https://e.org/3:15" target="_blank" rel="noopener noreferrer">at 3:15</a> '
     "https://e.org/?t=3:15"),
])
def test_what_is_no_time_link_in_a_note(tmp_path, text, shown):
    page(tmp_path, "TESTVIDEO01", duration="1308")
    assert note_of(tmp_path, f"TESTVIDEO01\n> {text}\n") == shown


def test_times_in_emphasis_and_grey_and_a_range(tmp_path):
    page(tmp_path, "TESTVIDEO01", duration="1308")
    assert note_of(tmp_path, "TESTVIDEO01\n> **0:05** ((1:00–2:00 talk))\n") == (
        f'<strong>{youtube_only(5, "0:05")}</strong> <span class="aside">'
        f'{youtube_only(60, "1:00")}–{youtube_only(120, "2:00")} talk</span>')


@pytest.mark.parametrize("text, shown", [
    ("0:00-0:05", f'{youtube_only(0, "0:00")}–{youtube_only(5, "0:05")}'),
    # one way of writing (the user, 23.12.2026): the dash, no spaces
    ("(0:00 - 0:05)", f'({youtube_only(0, "0:00")}–{youtube_only(5, "0:05")})'),
    ("0:00 -0:05", f'{youtube_only(0, "0:00")}–{youtube_only(5, "0:05")}'),
    ("0:00-  0:05", f'{youtube_only(0, "0:00")}–{youtube_only(5, "0:05")}'),
    ("0:00 – 0:05", f'{youtube_only(0, "0:00")}–{youtube_only(5, "0:05")}'),
    ("0:00–0:05", f'{youtube_only(0, "0:00")}–{youtube_only(5, "0:05")}'),
    ("\\0:00 - \\0:05", "0:00–0:05"),          # still two times of the video
    ("0:00 — 0:05 0:00 -- 0:05", f'{youtube_only(0, "0:00")} — {youtube_only(5, "0:05")} '
     f'{youtube_only(0, "0:00")} -- {youtube_only(5, "0:05")}'),    # other dashes: as written
    ("0:00 - 30:00", f'{youtube_only(0, "0:00")} - 30:00'),    # past the end: no range of it
    ("0:00 – 30:00", f'{youtube_only(0, "0:00")} – 30:00'),
    ("4:61-5:00", f'4:61-{youtube_only(300, "5:00")}'),
    ("https://e.org/?t=0:00-0:05", "https://e.org/?t=0:00-0:05"),
    # the user's example (23.12.2026): links of Markdown stay links, as written
    ("([0:00](https://www.youtube.com/watch?t=0s)-[37:11](https://www.youtube.com/watch?t=2231s))",
     '(<a href="https://www.youtube.com/watch?t=0s" target="_blank" rel="noopener noreferrer">'
     '0:00</a>-<a href="https://www.youtube.com/watch?t=2231s" target="_blank" '
     'rel="noopener noreferrer">37:11</a>)'),
])
def test_a_hyphen_between_two_times_becomes_the_range_dash(tmp_path, text, shown):
    page(tmp_path, "TESTVIDEO01", duration="1308")
    assert note_of(tmp_path, f"TESTVIDEO01\n> {text}\n") == shown


def test_times_without_a_file_link_to_youtube(tmp_path):
    page(tmp_path, "TESTVIDEO01", duration="1308")             # only the page
    assert note_of(tmp_path, "TESTVIDEO01\n> 3:15\n") == youtube_only(195, "3:15")
    # not downloaded: the duration is unknown, so every time counts
    assert note_of(tmp_path, "TESTVIDEO02\n> 59:59\n") == (
        '<a href="https://www.youtube.com/watch?v=TESTVIDEO02&amp;t=3599s" target="_blank" '
        'rel="noopener noreferrer">59:59</a>')


def test_times_of_a_video_gone_from_youtube_and_of_own_files(tmp_path):
    page(tmp_path, "TESTVIDEO01", duration="1308", unavailable="12.12.2026")
    (tmp_path / "Page TESTVIDEO01 [TESTVIDEO01].webm").write_bytes(b"")
    assert note_of(tmp_path, "TESTVIDEO01\n> 3:15\n") == played(
        195, "Page%20TESTVIDEO01%20%5BTESTVIDEO01%5D.webm#t=195", "3:15")
    (tmp_path / "Page TESTVIDEO01 [TESTVIDEO01].webm").unlink()    # nothing to link to
    assert note_of(tmp_path, "TESTVIDEO01\n> \\3:15\n") == "\\3:15"
    # one's own file: its duration from the file (1.5 s)
    shutil.copy(DATA / "short.webm", tmp_path / "my clip.webm")
    assert note_of(tmp_path, "my clip.webm\n> 0:01 0:02\n") == (
        played(1, "my%20clip.webm#t=1", "0:01") + " 0:02")
    assert note_of(tmp_path, "gone.webm\n> 0:01\n") == "0:01"     # file not found
    # a video's file without its page: the duration from the file too
    shutil.copy(DATA / "short.webm", tmp_path / "Clip [TESTVIDEO03].webm")
    assert note_of(tmp_path, "TESTVIDEO03\n> 0:01 0:02\n") == (
        played(1, "https://www.youtube.com/watch?v=TESTVIDEO03&amp;t=1s", "0:01") + " 0:02")


def test_times_elsewhere_stay_text(tmp_path):
    page(tmp_path, "TESTVIDEO01", duration="1308")
    result = html(tmp_path, "> list 3:15 \\3:15 0:00-1:00\n## Part\n> chapter 3:15 – 4:00\n"
                            "= Title\n= sub 3:15-4:00\nTESTVIDEO01\n")
    assert '<div class="note d0"><p>list 3:15 \\3:15 0:00-1:00</p></div>' in result
    assert "<p>chapter 3:15 – 4:00</p>" in result
    assert ">sub 3:15-4:00</div>" in result
    assert 'data-t=' not in result and "&amp;t=" not in result


def test_time_seconds_is_the_rule_of_the_pages():
    assert yt2html.time_seconds("3:15", None) == 195
    assert yt2html.time_seconds("1:02:03", 3723) == 3723
    assert yt2html.time_seconds("1:02:03", 3722) is None
    assert yt2html.time_seconds("0:60", None) is None
    assert yt2html.time_seconds("1:60:00", None) is None
    assert yt2html.time_seconds("60:00", None) == 3600     # minutes over 59 without hours


def test_grey_in_notes_of_rows_and_in_the_style(tmp_path):
    row, = rows(html(tmp_path, "TESTVIDEO01\n> Of the video ((aside))\n"))
    assert '<p>Of the video <span class="aside">aside</span></p>' in row
    assert ".index .note .aside{color:var(--muted)}" in index.INDEX_CSS


def test_notes_in_a_row_are_paragraphs_of_one_note(tmp_path):
    result = html(tmp_path, "> One\n> Two\nTESTVIDEO01\n> Of the video\n> Also\n")
    assert '<div class="note d0"><p>One</p><p>Two</p></div>' in result
    row, = rows(result)
    # plain (the default): the note after the title and line, under the thumbnail
    assert ('</div></div><div class="note"><p>Of the video</p><p>Also</p></div></div>'
            in row)


@pytest.mark.parametrize("layout", ["plain", "compact", "cards"])
def test_the_layout_names_the_index_and_places_the_note(tmp_path, layout):
    result = html(tmp_path, f"!layout: {layout}\n> Intro\nTESTVIDEO01\n> Of the video\n")
    assert f'<main class="page index layout-{layout}">' in result
    row, = rows(result)
    info = re.search(r'<div class="info">.*?<div class="line">.*?</div>(.*)', row).group(1)
    note = '<div class="note"><p>Of the video</p></div>'
    # plain: the note follows the info (under the thumbnail); else inside it
    assert info == ("</div>" + note + "</div>" if layout == "plain" else note + "</div></div>")
    assert '<div class="note d0"><p>Intro</p></div>' in result   # chapters' notes: the same


def test_the_number_stands_beside_the_title_in_its_info(tmp_path):
    """Not a column of the row: the row is laid out as without numbers; the
    title (which the player shows) does not include the number."""
    row, = rows(html(tmp_path, "= Mine\nTESTVIDEO01\n"))
    assert ('<span class="thumb off empty"></span><div class="info"><div class="title">'
            '<span class="num">1</span> <span class="name">Mine</span></div><div class="line">'
            in row)
    row, = rows(html(tmp_path, "!numbers: no\n= Mine\nTESTVIDEO01\n"))
    assert '<div class="info"><span class="name">Mine</span><div class="line">' in row
    assert 'class="num"' not in row and 'class="title"' not in row


def test_the_default_layout_is_plain(tmp_path):
    assert '<main class="page index layout-plain">' in html(tmp_path, "TESTVIDEO01\n")


def test_the_layouts_in_css():
    css = index.INDEX_CSS
    assert ".layout-plain .row>.note{grid-column:1/3}" in css
    assert (".index.layout-plain .note,.index.layout-compact .note,.index.layout-cards .row .note{"
            in css)
    assert ".index.layout-cards .row .info{min-height:var(--thumb-h)" in css
    assert ".layout-cards .note{" not in css      # the notes of chapters keep their frame


def test_the_notes_of_a_playlist(tmp_path):
    data = {COURSE["id"]: {"title": COURSE["title"], "channel": COURSE["channel"],
                           "channel_url": COURSE["channel_url"],
                           "count": COURSE["playlist_count"],
                           "description": COURSE["description"], "entries": ["TESTVIDEO01"]}}
    result = html(tmp_path, f"# Course\n> Mine before.\n{COURSE['id']}\n> Mine after.\n", data)
    notes = re.findall(r'<div class="note[^"]*">.*?</div>', body(result), re.S)
    assert notes[0] == '<div class="note d0"><p>Mine before.</p></div>'
    assert notes[1].startswith(          # the user's order, 21.11.2026: what, how many, whose
        '<div class="note d0 playlist-note"><p>Playlist <a href="https://www.youtube.com/'
        f'playlist?list={COURSE["id"]}" target="_blank" rel="noopener noreferrer">Python '
        'podstawy podstaw</a> · 16 videos · Channel <a href="https://www.youtube.com/channel/'
        'UCw3L8lysSdQpNaeGLBqnr5A" target="_blank" rel="noopener noreferrer">getitjob</a></p>'
        '<p class="about">💡 Masz')
    # the description: each line a paragraph, blank lines left out (the user, 22.11.2026);
    # addresses clickable
    assert ('Twoim kodzie.</p><p class="about">🔗 Przetestuj AIdama: <a href="https://aidam.pl" '
            'target="_blank" rel="noopener noreferrer">https://aidam.pl</a></p></div>') in notes[1]
    assert notes[1].count('<p class="about">') == 3
    assert notes[2] == '<div class="note d0"><p>Mine after.</p></div>'   # after its videos
    assert body(result).index("Mine after.") > body(result).index('class="row')


def test_the_description_of_a_playlist_is_not_formatted(tmp_path):
    data = {PLAYLIST_ID: playlist("TESTVIDEO01", description="*not italic* and **not bold**")}
    assert '<p class="about">*not italic* and **not bold**</p>' in html(tmp_path, f"{PLAYLIST_ID}\n",
                                                                      data)
    # YouTube's text, not the user's: bare addresses stay links, [text](address) is not ours
    data = {PLAYLIST_ID: playlist("TESTVIDEO01",
                                  description="<b> & https://e.org [x](https://f.org)")}
    assert ('<p class="about">&lt;b&gt; &amp; <a href="https://e.org" target="_blank" '
            'rel="noopener noreferrer">https://e.org</a> [x](<a href="https://f.org" '
            'target="_blank" rel="noopener noreferrer">https://f.org</a>)</p>') in html(
        tmp_path, f"{PLAYLIST_ID}\n", data)


def test_the_description_of_a_playlist_without_blank_lines(tmp_path):
    # lines trimmed, empty ones and those of spaces left out, line ends of any kind
    data = {PLAYLIST_ID: playlist("TESTVIDEO01", description="  First  line \n\n \t \r\n"
                                                             "Second\r\n\n\nThird   x  \rFourth\n")}
    result = html(tmp_path, f"{PLAYLIST_ID}\n", data)
    assert ('<p class="about">First  line</p><p class="about">Second</p>'
            '<p class="about">Third   x</p><p class="about">Fourth</p></div>') in result
    assert "pre-wrap" not in index.INDEX_CSS               # no longer needed
    data = {PLAYLIST_ID: playlist("TESTVIDEO01", description=" \n\n ")}   # nothing left
    assert 'class="about"' not in html(tmp_path, f"{PLAYLIST_ID}\n", data)


def test_a_playlist_without_a_description_or_count(tmp_path):
    result = html(tmp_path, f"{PLAYLIST_ID}\n",
                  {PLAYLIST_ID: playlist("TESTVIDEO01", count=None, channel=None)})
    assert ('<div class="note d0 playlist-note"><p>Playlist <a href="' + PLAYLIST
            + '" target="_blank" rel="noopener noreferrer">Test playlist</a></p></div>'
            ) in result
    one = html(tmp_path, f"{PLAYLIST_ID}\n", {PLAYLIST_ID: playlist("TESTVIDEO01",
                                                                    channel_url=None)})
    assert "</a> · 1 video · Channel Channel</p>" in one        # a name without its link


def playlist_line(tmp_path, days: dict, count="same", entries=None) -> str:
    """The first line of a playlist's notes over pages published on `days`
    ({video id: "YYYY-MM-DD" or None for a page without the tag}); videos in
    `entries` but not in `days` have no page."""
    ids = entries or list(days)
    for video_id, day in days.items():
        page(tmp_path, video_id, published=day)
    data = playlist(*ids) | ({} if count == "same" else {"count": count})
    found = html(tmp_path, f"{PLAYLIST_ID}\n", {PLAYLIST_ID: data})
    return re.search(r'playlist-note"><p>(.*?)</p>', found).group(1)


def days_of(line: str) -> str | None:
    found = re.search(r'<span class="days">\((.*?)\)</span>', line)
    return found and found.group(1)


@pytest.mark.parametrize("days, entries, expected", [
    # oldest to newest, not first to last: the playlist is not in order
    ({"TESTVIDEO01": "2025-02-01", "TESTVIDEO02": "2024-05-03", "TESTVIDEO03": "2026-11-12"},
     None, "03.05.2024–12.11.2026"),
    ({"TESTVIDEO01": "2025-02-01"}, None, "01.02.2025"),                     # one video
    ({"TESTVIDEO01": "2025-02-01", "TESTVIDEO02": "2025-02-01"}, None, "01.02.2025"),  # one day
    # some days unknown: not downloaded, or a page without the tag
    ({"TESTVIDEO01": "2025-02-01", "TESTVIDEO02": "2024-05-03"},
     ["TESTVIDEO01", "TESTVIDEO02", "TESTVIDEO03"], "known range 03.05.2024–01.02.2025"),
    ({"TESTVIDEO01": "2025-02-01", "TESTVIDEO02": None}, None, "known 01.02.2025"),
    ({"TESTVIDEO01": "2025-02-01", "TESTVIDEO02": "13.11.2026"}, None, "known 01.02.2025"),
    ({"TESTVIDEO01": "2025-02-01"}, ["TESTVIDEO01", "TESTVIDEO02"], "known 01.02.2025"),
    ({"TESTVIDEO01": None}, ["TESTVIDEO01", "TESTVIDEO02"], None),          # none known
    # a video listed twice changes nothing
    ({"TESTVIDEO01": "2025-02-01"}, ["TESTVIDEO01", "TESTVIDEO01"], "01.02.2025"),
])
def test_the_span_of_a_playlists_publication_days(tmp_path, days, entries, expected):
    assert days_of(playlist_line(tmp_path, days, entries=entries)) == expected


def line_of(row_html: str) -> str:
    return re.search(r'<div class="line">(.*?)</div>', row_html).group(1)


def test_a_rows_line_starts_with_its_publication_day(tmp_path):
    """The user, 21.11.2026: the day first in the line, so the rest stays
    together; a row whose page does not tell it simply has none."""
    page(tmp_path, "TESTVIDEO01", published="2024-05-03")
    page(tmp_path, "TESTVIDEO02")                                    # no tag
    page(tmp_path, "TESTVIDEO03", published="03.05.2024")            # not readable
    video = tmp_path / "Page TESTVIDEO01 [TESTVIDEO01].webm"
    video.write_bytes(b"")
    (tmp_path / "own.webm").write_bytes(b"")
    found = rows(html(tmp_path, "TESTVIDEO01\nTESTVIDEO02\nTESTVIDEO03\nTESTVIDEO04\nown.webm\n"))
    assert line_of(found[0]).startswith("03.05.2024 · pl · <span title=")   # with its file
    without = rows(html(tmp_path, "!thumbnails: no\nTESTVIDEO01\n"))[0]
    assert line_of(without).startswith("03.05.2024 · 21:48 · pl · <span title=")  # duration
    assert line_of(found[1]).startswith("pl · ")
    assert line_of(found[2]).startswith("pl · ")
    assert "not downloaded" in line_of(found[3]) and "2024" not in found[3]
    assert not re.search(r"\d\d\.\d\d\.\d{4}", line_of(found[4]))  # own file: no page
    # only the page downloaded: the day too
    video.unlink()
    alone = rows(html(tmp_path, "!thumbnails: no\nTESTVIDEO01\n"))[0]
    assert line_of(alone).startswith("03.05.2024 · 21:48 · pl · <span class=\"miss\">only")


def test_no_dates(tmp_path):
    """!dates: no: neither the rows' days nor a playlist's span."""
    page(tmp_path, "TESTVIDEO01", published="2024-05-03")
    data = {PLAYLIST_ID: playlist("TESTVIDEO01")}
    found = html(tmp_path, f"!dates: no\n{PLAYLIST_ID}\n", data)
    assert "03.05.2024" not in found and 'class="days"' not in found
    assert line_of(rows(found)[0]).startswith("pl · ")
    assert "03.05.2024" in html(tmp_path, f"!dates: yes\n{PLAYLIST_ID}\n", data)


def test_details_of_ones_own_in_the_rows(tmp_path):
    """"= !date:" and "= !lang:" (the user, 22.11.2026): they win over the page's
    and give rows without a page what they lack, at the same places in the line."""
    page(tmp_path, "TESTVIDEO01", published="2024-05-03")             # page and file
    (tmp_path / "Page TESTVIDEO01 [TESTVIDEO01].webm").write_bytes(b"")
    page(tmp_path, "TESTVIDEO02")                                    # page only, no day
    (tmp_path / "Clip [TESTVIDEO03].webm").write_bytes(b"")           # file, no page
    (tmp_path / "own.webm").write_bytes(b"")
    text = ("= !date: 1.2.2020 !lang: en\nTESTVIDEO01\n= !date: 2021\nTESTVIDEO02\n"
            "= !date: 7.2022\n= !lang: de\nClip [TESTVIDEO03].webm\n"
            "= !date: 24.12.99\n= !lang: PL\nTESTVIDEO04\n"
            "= Holiday\n= !date: 03.08.2019 !lang: pl\nown.webm\n"
            "= !date: 2018\nmissing.mp4\nTESTVIDEO01\nown.webm\n")
    found = [line_of(row) for row in rows(html(tmp_path, text))]
    assert found[0].startswith("01.02.2020 · en · <span title=")
    assert found[1].startswith('2021 · pl · <span class="miss">only the page downloaded')
    assert found[2].startswith("07.2022 · de · <span title=")
    assert found[3].startswith('24.12.1999 · pl · <span class="miss">not downloaded')
    assert found[4].startswith("03.08.2019 · pl · <span title=")
    assert found[5].startswith('2018 · <span class="miss" title="missing.mp4">file not found')
    assert found[6].startswith("03.05.2024 · pl · ")                   # the same video, no details
    assert found[7].startswith("<span title=")                         # the same file, no details
    without = [line_of(row) for row in rows(html(tmp_path, "!thumbnails: no\n" + text))]
    assert without[0].startswith("01.02.2020 · 21:48 · en · ")        # the day before the duration
    hidden = [line_of(row) for row in rows(html(tmp_path, "!dates: no\n" + text))]
    assert hidden[0].startswith("en · ") and hidden[4].startswith("pl · ")
    assert not any(re.search(r"\d{4}", line) for line in hidden[:6])


def test_each_page_is_read_once_for_the_span_and_the_row(tmp_path, monkeypatch):
    read = []
    original = yt2html.read_page_metadata
    monkeypatch.setattr(yt2html, "read_page_metadata",
                        lambda path: read.append(path.name) or original(path))
    line = playlist_line(tmp_path, {"TESTVIDEO01": "2024-05-03", "TESTVIDEO02": "2026-11-12"})
    assert days_of(line) == "03.05.2024–12.11.2026"
    assert sorted(read) == ["Page TESTVIDEO01 [TESTVIDEO01].html",
                            "Page TESTVIDEO02 [TESTVIDEO02].html"]


def test_the_span_follows_the_count_in_grey(tmp_path):
    line = playlist_line(tmp_path, {"TESTVIDEO01": "2024-05-03", "TESTVIDEO02": "2026-11-12"})
    assert line.endswith('</a> · 2 videos <span class="days">(03.05.2024–12.11.2026)</span>'
                         ' · Channel <a href="https://www.youtube.com/@Channel" target="_blank" '
                         'rel="noopener noreferrer">Channel</a>')
    assert ".index .playlist-note .days{color:var(--muted)}" in index.INDEX_CSS
    # "known" against the videos YouTube listed, not its count (hidden videos count there)
    hidden = playlist_line(tmp_path, {"TESTVIDEO01": "2024-05-03"}, count=5)
    assert "· 5 videos <span class=\"days\">(03.05.2024)</span>" in hidden
    # no count: the span after the title
    alone = playlist_line(tmp_path, {"TESTVIDEO01": "2024-05-03"}, count=None)
    assert alone.startswith('Playlist <a href="') and alone.split(" · ")[0].endswith(
        '</a> <span class="days">(03.05.2024)</span>')


# The page -----------------------------------------------------------------------

def test_the_page(tmp_path):
    result = html(tmp_path, "# A & B\nTESTVIDEO01\n")
    assert '<meta name="yt2html:index" content="list">' in result
    assert "<title>A &amp; B</title>" in result and index.INDEX_CSS in result
    assert re.search(r'<footer class="footer">Index made with yt2html on \d\d\.\d\d\.\d{4}\.'
                     r'</footer>', result)
    assert "archived" not in body(result)


def test_the_player_is_shown_by_its_script(tmp_path):
    result = html(tmp_path, "TESTVIDEO01\n")
    # without JavaScript the panel stays hidden (the page player's rule) and the
    # index is a plain list; the script, the only one, opens it
    assert ".player{display:none}" in yt2html.CSS
    assert '<body>\n<aside class="player ix-player" aria-label="Video player">' in result
    assert result.count("<script>") == 1 and f"<script>{index.PLAYER_JS}</script>" in result
    assert "body.classList.add('player-open')" in index.PLAYER_JS


def test_the_player_panel():
    panel = index.render_player()
    controls = re.findall(r'<button type="button" data-do="(\w+)"[^>]*>([^<]*)</button>', panel)
    assert controls == [("previous", "|◀◀"), ("start", "|◀"), ("back", "−10 s"),
                        ("toggle", "▶"), ("forward", "+10 s"), ("end", "▶|"),
                        ("next", "▶▶|"), ("autoplay", "A")]
    assert '<div class="buttons ix-controls">' in panel
    assert ('data-do="previous" title="Previous file (Shift+P)" aria-label="Previous file"'
            in panel)
    assert 'data-do="next" title="Next file (Shift+N)" aria-label="Next file"' in panel
    assert 'data-do="toggle" class="main"' in panel
    assert ('data-do="autoplay" aria-pressed="false" title="Autoplay: play the next file when '
            'this one ends" aria-label="Autoplay">A</button>') in panel
    speeds = re.findall(r'data-speed="([\d.]+)" aria-pressed="(\w+)"', panel)
    assert speeds == [(v, str(v == "1").lower()) for v in yt2html.PLAYER_SPEEDS]
    assert '<div class="ix-failed" hidden><div>This file could not be played.</div>' in panel
    assert '<video preload="none"></video>' in panel
    # only the title under the buttons: no link, no transcript or audio rows
    assert panel.endswith('<div class="ix-playing"></div></aside>')
    assert "<a " not in panel and "follow" not in panel and "audio" not in panel.replace(
        "autoplay", "").replace("Autoplay", "")


def test_all_player_buttons_are_equal():
    """Eight buttons of 50 px, Play too, and the speeds as wide (24.12.2026);
    the row wraps, they never scale."""
    # the page's player now has the same 50 px (the user, 29.12.2026): only Play,
    # two buttons wide there, is narrowed here
    assert ".player button{width:50px;" in index.core.CSS
    assert ".player .speed button{width:50px;" in index.core.CSS
    assert ".player.ix-player .ix-controls button.main{width:50px}" in index.INDEX_CSS
    assert ".player .buttons{display:flex;flex-wrap:wrap;gap:8px}" in yt2html.CSS


def test_the_playing_row_lights_only_its_thumbnail_and_title():
    assert ".index .row.now .name{color:var(--accent-text)}" in index.INDEX_CSS
    assert ".index .row.now .thumb{box-shadow:0 0 0 2px var(--accent)}" in index.INDEX_CSS
    assert ".row.now{" not in index.INDEX_CSS          # no background for the whole row


def test_no_weight_windows_shows_as_regular():
    """Segoe UI (Windows) has no 500: titles, numbers and durations at 500
    looked regular there; 600 is its Semibold, as on the video pages."""
    assert "font-weight:500" not in index.INDEX_CSS
    assert ".index .name{font-weight:600;" in index.INDEX_CSS
    assert ".index .row .num{font-weight:600}" in index.INDEX_CSS


def test_the_index_uses_only_colour_variables():
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b|rgba?\(", index.INDEX_CSS)


def test_the_kept_playlists_cannot_close_their_element(tmp_path):
    data = {PLAYLIST_ID: playlist("TESTVIDEO01", description="</script><b>x</b>")}
    result = html(tmp_path, f"{PLAYLIST_ID}\n", data)
    assert result.count("</script>") == 2          # the data and the player
    (tmp_path / "series.html").write_text(result, encoding="utf-8")
    assert index.kept_playlists(tmp_path / "series.html") == data


def test_kept_playlists_of_no_index(tmp_path):
    assert index.kept_playlists(tmp_path / "none.html") == {}
    (tmp_path / "broken.html").write_text(
        f'<script type="application/json" id="{index.DATA_ID}">{{nope</script>', encoding="utf-8")
    assert index.kept_playlists(tmp_path / "broken.html") == {}


# Durations of one's own files ------------------------------------------------------

def box(kind: bytes, payload: bytes) -> bytes:
    return struct.pack(">I4s", 8 + len(payload), kind) + payload


def mp4(path: Path, seconds: float, version: int = 0, moov_last: bool = True,
        scale: int = 1000, large: bool = False) -> Path:
    if version == 1:
        mvhd = bytes([1, 0, 0, 0]) + bytes(16) + struct.pack(">IQ", scale, int(seconds * scale))
    else:
        mvhd = bytes(4) + bytes(8) + struct.pack(">II", scale, int(seconds * scale))
    moov = box(b"moov", box(b"udta", b"x" * 5) + box(b"mvhd", mvhd + bytes(80)))
    media = (struct.pack(">I4sQ", 1, b"mdat", 16 + 300) + b"\0" * 300 if large  # 64-bit size
             else box(b"mdat", b"\0" * 300))
    parts = [box(b"ftyp", b"isom0000"), media, moov] if moov_last else \
        [box(b"ftyp", b"isom0000"), moov, media]
    path.write_bytes(b"".join(parts))
    return path


def ebml(element: int, payload: bytes, size: bytes | None = None) -> bytes:
    """An EBML element: its id, its size (8 bytes, unless given) and data."""
    head = element.to_bytes((element.bit_length() + 7) // 8, "big")
    return head + (size or (0x0100000000000000 | len(payload)).to_bytes(8, "big")) + payload


def webm(path: Path, duration: float, scale: int | None = None, double: bool = True,
         unknown_size: bool = False, cluster_first: bool = False) -> Path:
    info = b""
    if scale:
        info += ebml(0x2AD7B1, scale.to_bytes(4, "big"))
    info += ebml(0x4489, struct.pack(">d" if double else ">f", duration))
    children = ebml(0x114D9B74, b"\0" * 10)                        # SeekHead, skipped
    cluster = ebml(0x1F43B675, b"\0" * 20)
    children += (cluster + ebml(0x1549A966, info)) if cluster_first else (ebml(0x1549A966, info)
                                                                          + cluster)
    segment = ebml(0x18538067, children, b"\x01\xff\xff\xff\xff\xff\xff\xff" if unknown_size
                   else None)
    path.write_bytes(ebml(0x1A45DFA3, b"\x42\x86\x81\x01") + segment)
    return path


@pytest.mark.parametrize("make, seconds", [
    (lambda p: mp4(p / "a.mp4", 7.5), 7.5),
    (lambda p: mp4(p / "a.m4v", 3725, version=1), 3725),
    (lambda p: mp4(p / "a.mp4", 61, moov_last=False), 61),
    (lambda p: mp4(p / "a.mp4", 42, large=True), 42),
    (lambda p: webm(p / "a.webm", 65200.0), 65.2),               # in milliseconds (default)
    (lambda p: webm(p / "a.mkv", 2.5, scale=1_000_000_000, double=False), 2.5),
    (lambda p: webm(p / "a.webm", 1000.0, unknown_size=True), 1.0),
])
def test_duration_from_the_header(tmp_path, make, seconds):
    assert index.file_duration(make(tmp_path)) == pytest.approx(seconds)


@pytest.mark.parametrize("version", [0, 1])
def test_duration_of_a_fragmented_mp4(tmp_path, version):
    """mvhd says 0, mvex/mehd the length (review B16: shown as 0:00)."""
    mvhd = bytes(4) + bytes(8) + struct.pack(">II", 1000, 0) + bytes(80)
    mehd = bytes([version, 0, 0, 0]) + struct.pack(">Q" if version else ">I", 95_500)
    moov = box(b"moov", box(b"mvhd", mvhd) + box(b"trak", b"")
               + box(b"mvex", box(b"trex", bytes(24)) + box(b"mehd", mehd)))
    path = tmp_path / "f.mp4"
    path.write_bytes(box(b"ftyp", b"iso60000") + moov + box(b"moof", b""))
    assert index.file_duration(path) == pytest.approx(95.5)


def written(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


@pytest.mark.parametrize("make", [
    lambda p: webm(p / "a.webm", 1000.0, cluster_first=True),     # no Info before the media
    lambda p: written(p / "a.mp4", b"\0\0\0\x10mdat" + bytes(8)),   # no moov
    lambda p: written(p / "a.mkv", b"\0garbage"),
    lambda p: written(p / "a.mp4", box(b"moov", box(b"trak", b""))),  # moov without mvhd
    lambda p: written(p / "a.webm", b""),
    lambda p: mp4(p / "a.mp4", 5, scale=0),                         # broken: no time scale
    lambda p: mp4(p / "a.mp4", 0),                                  # fragmented, no mehd
    lambda p: p / "missing.mp4",
])
def test_no_duration(tmp_path, make):
    assert index.file_duration(make(tmp_path)) is None


# Playlists read from YouTube or kept ------------------------------------------------

def test_the_playlist_is_read_each_time_and_kept(tmp_path, youtube, capsys):
    listing = write_list(tmp_path, f"{PLAYLIST_ID}\n")
    assert yt2html.main(["--index-only", listing, "-o", str(tmp_path)]) == 0
    kept = index.kept_playlists(tmp_path / "series.html")
    assert kept[PLAYLIST_ID] | {"read": ""} == {
        "title": "Test playlist", "channel": "Channel",
        "channel_url": "https://www.youtube.com/channel/UCx", "count": 3,   # by id, not @Channel
        "description": "About the playlist.", "entries": ["TESTVIDEO01", "TESTVIDEO02"],
        "read": ""}
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", kept[PLAYLIST_ID]["read"])
    youtube.playlists[PLAYLIST_ID] = [entry(3)]             # changed on YouTube
    yt2html.main(["--index-only", listing, "-o", str(tmp_path)])
    assert index.kept_playlists(tmp_path / "series.html")[PLAYLIST_ID]["entries"] == ["TESTVIDEO03"]
    assert len(youtube.lists_read) == 2 and youtube.fetched == []


def test_without_youtube_the_kept_playlist_is_used(tmp_path, youtube, capsys):
    listing = write_list(tmp_path, f"{PLAYLIST_ID}\n")
    yt2html.main(["--index-only", listing, "-o", str(tmp_path)])
    youtube.playlists[PLAYLIST_ID] = "ERROR: [youtube:tab] x: Unable to download (offline)"
    capsys.readouterr()
    assert yt2html.main(["--index-only", listing, "-o", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert re.search(rf"Playlist {PLAYLIST_ID} could not be read \(Unable to download \(offline\)\); "
                     r"using the list kept in the index \(read \d\d\.\d\d\.\d{4} \d\d:\d\d\)\.", out)
    result = (tmp_path / "series.html").read_text(encoding="utf-8")
    assert len(rows(result)) == 2 and "Test playlist" in result


def test_a_playlist_sent_in_part_takes_the_kept_list(tmp_path, youtube, capsys, monkeypatch):
    """yt-dlp's error from a later page of the list (WHOLE_LIST: "Incomplete
    data received", raised while the entries are read): the playlist counts
    as not read, so the kept list stays and no video is taken for removed."""
    youtube.playlists[PLAYLIST_ID] = [entry(1), entry(2), entry(3)]
    listing = write_list(tmp_path, f"{PLAYLIST_ID}\n")
    yt2html.main(["--index-only", listing, "-o", str(tmp_path)])
    for number in (1, 2, 3):
        page(tmp_path, f"TESTVIDEO0{number}", playlist=PLAYLIST_ID,
             **{"playlist-position": str(number)})

    class InPart:                                   # yt-dlp's side, as it reads the list
        def __init__(self, opts):
            assert opts["extractor_args"] == {"youtube": yt2html.WHOLE_LIST}

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download, process, ie_key=None):
            def entries():
                yield entry(1)
                raise yt_dlp.utils.ExtractorError("Incomplete data received", expected=True)
            return {"_type": "playlist", "title": "Test playlist", "entries": entries()}

    real = yt_dlp.YoutubeDL
    monkeypatch.setattr(yt2html, "fetch_playlist", REAL_FETCH_PLAYLIST)
    monkeypatch.setattr(yt2html.yt_dlp, "YoutubeDL",
                        lambda opts: InPart(opts) if "extract_flat" in opts else real(opts))
    capsys.readouterr()
    assert yt2html.main(["--index-only", listing, "-o", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert f"Playlist {PLAYLIST_ID} could not be read (Incomplete data received); " in out
    result = (tmp_path / "series.html").read_text(encoding="utf-8")
    assert removed_rows(result) == [] and len(rows(result)) == 3
    assert (index.kept_playlists(tmp_path / "series.html")[PLAYLIST_ID]["entries"]
            == ["TESTVIDEO01", "TESTVIDEO02", "TESTVIDEO03"])


def test_a_playlist_never_read(tmp_path, youtube, capsys):
    youtube.playlists = {}
    listing = write_list(tmp_path, f"TESTVIDEO01\n{PLAYLIST_ID}\n")
    for _ in range(2):          # the index keeps nothing for it, so neither does the next run
        assert yt2html.main(["--index-only", listing, "-o", str(tmp_path)]) == 1
        out = capsys.readouterr().out
        assert f"FAILED: playlist {PLAYLIST}: offline" in out
        assert "playlist could not be read" in (tmp_path / "series.html").read_text("utf-8")


def test_a_playlist_listed_twice_is_read_once(tmp_path, youtube):
    listing = write_list(tmp_path, f"# Twice\n{PLAYLIST_ID}\n{PLAYLIST}\n")
    assert yt2html.main(["--index-only", listing, "-o", str(tmp_path)]) == 0
    assert youtube.lists_read == [PLAYLIST]
    assert len(rows((tmp_path / "series.html").read_text("utf-8"))) == 4


# --index and --index-only in a run ---------------------------------------------------

def test_index_downloads_what_is_missing_and_makes_the_index(tmp_path, youtube, capsys):
    out_dir = tmp_path / "pages"
    out_dir.mkdir()
    page(out_dir, "TESTVIDEO03")
    listing = write_list(tmp_path, f"# Series\nTESTVIDEO03\n{PLAYLIST_ID}\nMy clip.mp4\n"
                                   "https://youtu.be/TESTVIDEO01\n")
    assert yt2html.main(["--index", listing, "-o", str(out_dir)]) == 0
    out = capsys.readouterr().out
    # the playlist first (before any download), each video once, own files never
    assert youtube.lists_read == [PLAYLIST]
    assert youtube.fetched == [url(1), url(2)]
    assert "Skipped (page exists)" in out
    assert "Done: 2 saved, 1 skipped (page exists), 0 failed." in out
    assert f"Saved index: {out_dir / 'series.html'}" in out
    assert "  line 4: file not found: My clip.mp4" in out
    result = (out_dir / "series.html").read_text(encoding="utf-8")
    assert ">Original title 1</a>" in result and ">Original title 2</a>" in result
    assert blocks(result) == ["row d0 1", "h2 d0 1 Test playlist", "note d0", "row d1 1",
                              "row d1 2", "row d0 2", "row d0 3"]


def test_take_with_an_index_writes_it_after_each_part(tmp_path, youtube, capsys):
    listing = write_list(tmp_path, f"# Series\n{PLAYLIST_ID}\nhttps://youtu.be/TESTVIDEO01\n")
    assert yt2html.main(["--index", listing, "-o", str(tmp_path), "--take", "1"]) == 0
    out = capsys.readouterr().out
    assert youtube.fetched == [url(1)]
    assert "Done: 1 saved, 0 skipped (page exists), 0 failed, 1 left for the next run." in out
    assert f"Saved index: {tmp_path / 'series.html'}" in out
    assert "not downloaded" in (tmp_path / "series.html").read_text(encoding="utf-8")
    assert yt2html.main(["--index", listing, "-o", str(tmp_path), "--take", "1"]) == 0
    assert youtube.fetched == [url(1), url(2)]
    assert "left for the next run" not in capsys.readouterr().out


def test_the_index_theme_comes_from_the_list_and_the_pages_theme_from_page(tmp_path, youtube):
    """!theme for the index, --page theme: for the video pages, apart."""
    listing = write_list(tmp_path, "!theme: light\nhttps://youtu.be/TESTVIDEO01\n")
    assert yt2html.main(["--index", listing, "-o", str(tmp_path), "--page", "theme:dark"]) == 0
    index = (tmp_path / "series.html").read_text(encoding="utf-8")
    video = next(p for p in tmp_path.glob("*TESTVIDEO01*.html")).read_text(encoding="utf-8")
    assert '<meta name="color-scheme" content="light">' in index
    assert '<meta name="color-scheme" content="dark">' in video
    # without !theme: auto, whatever the pages have
    listing = write_list(tmp_path, "https://youtu.be/TESTVIDEO01\n")
    assert yt2html.main(["--index-only", listing, "-o", str(tmp_path)]) == 0
    assert ('<meta name="color-scheme" content="dark light">'
            in (tmp_path / "series.html").read_text(encoding="utf-8"))


def test_videos_of_a_playlist_know_their_playlist(tmp_path, youtube):
    listing = write_list(tmp_path, f"{PLAYLIST_ID}\n")
    yt2html.main(["--index", listing, "-o", str(tmp_path), "--json", "add"])
    saved = json.loads(next(tmp_path.glob("*TESTVIDEO02*.info.json")).read_text("utf-8"))
    assert saved[yt2html.PLAYLIST_KEY] == {"id": PLAYLIST_ID, "title": "Test playlist",
                                           "position": 2, "count": 2}


def test_a_failed_video_is_only_in_the_console(tmp_path, youtube, capsys):
    youtube.failing = {"TESTVIDEO02": "ERROR: [youtube] TESTVIDEO02: Private video. Sign in"}
    listing = write_list(tmp_path, "TESTVIDEO01\nTESTVIDEO02\n")
    assert yt2html.main(["--index", listing, "-o", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert f"FAILED: {url(2)}" in out and "  line 2: TESTVIDEO02 not downloaded\n" in out
    result = (tmp_path / "series.html").read_text(encoding="utf-8")
    assert "Private video" not in result and "not downloaded" in result


def test_an_unreadable_playlist_counts_as_failed(tmp_path, youtube, capsys):
    youtube.playlists = {}
    listing = write_list(tmp_path, f"{PLAYLIST_ID}\nTESTVIDEO01\n")
    assert yt2html.main(["--index", listing, "-o", str(tmp_path)]) == 1
    assert "Done: 1 saved, 0 skipped (page exists), 1 failed." in capsys.readouterr().out


def test_ctrl_c_still_makes_the_index(tmp_path, youtube, capsys):
    youtube.interrupt = {"TESTVIDEO02"}
    listing = write_list(tmp_path, "TESTVIDEO01\nTESTVIDEO02\nTESTVIDEO03\n")
    assert yt2html.main(["--index", listing, "-o", str(tmp_path)]) == 130
    out = capsys.readouterr().out
    assert "Interrupted (Ctrl+C)" in out and "Saved index" in out
    assert len(rows((tmp_path / "series.html").read_text(encoding="utf-8"))) == 3


@pytest.mark.parametrize("option", ["--index", "--index-only"])
def test_ctrl_c_while_reading_the_playlists(tmp_path, youtube, capsys, monkeypatch, option):
    """Before any download: the usual message, the earlier index untouched."""
    def interrupted(source, args):
        raise KeyboardInterrupt
    monkeypatch.setattr(yt2html, "fetch_playlist", interrupted)
    earlier = '<meta name="yt2html:index" content="list"><title>Earlier</title>earlier index'
    (tmp_path / "series.html").write_text(earlier, encoding="utf-8")
    listing = write_list(tmp_path, f"TESTVIDEO01\n{PLAYLIST_ID}\n")
    assert yt2html.main([option, listing, "-o", str(tmp_path)]) == 130
    out = capsys.readouterr().out
    assert ("Interrupted (Ctrl+C) while reading the playlists: nothing was downloaded and the "
            "index was not changed.") in out
    assert youtube.fetched == []
    assert (tmp_path / "series.html").read_text(encoding="utf-8") == earlier


def test_index_only_downloads_nothing(tmp_path, youtube, capsys):
    page(tmp_path, "TESTVIDEO01")
    listing = write_list(tmp_path, "!theme: light\nTESTVIDEO01\nTESTVIDEO02\n")
    assert yt2html.main(["--index-only", listing, "-o", str(tmp_path),
                         "--cookies", "firefox"]) == 0
    out = capsys.readouterr().out
    assert youtube.fetched == [] and "Done:" not in out
    assert "  line 3: TESTVIDEO02 not downloaded (--index downloads it)" in out
    result = (tmp_path / "series.html").read_text(encoding="utf-8")
    assert '<meta name="color-scheme" content="light">' in result


def test_the_output_folder_is_made(tmp_path, youtube):
    listing = write_list(tmp_path, "TESTVIDEO01\n")
    assert yt2html.main(["--index-only", listing, "-o", str(tmp_path / "new" / "pages")]) == 0
    assert (tmp_path / "new" / "pages" / "series.html").is_file()


@pytest.mark.parametrize("option", ["--index", "--index-only"])
def test_the_index_never_replaces_a_page_that_is_not_an_index(tmp_path, youtube, capsys, option):
    """Before any request: one's own index.html (list index.txt), or a video's
    page (list "Lecture 1 [ID].txt") is not replaced by the index; replaced,
    the video's page would then be taken for the index (its [ID])."""
    own = tmp_path / "index.html"
    own.write_text("<html><body>my own start page</body></html>", encoding="utf-8")
    video_page = page(tmp_path, "TESTVIDEO01", name="Lecture 1 [TESTVIDEO01].html")
    before = video_page.read_bytes()
    for name, path in (("index.txt", own), ("Lecture 1 [TESTVIDEO01].txt", video_page)):
        listing = write_list(tmp_path, f"TESTVIDEO01\n{PLAYLIST_ID}\n", name=name)
        with pytest.raises(SystemExit):
            yt2html.main([option, listing, "-o", str(tmp_path)])
        assert (f"{path} is not an index made by yt2html, and the index of {name} would "
                f"replace it; rename the list file or move that page") in capsys.readouterr().err
    assert own.read_text(encoding="utf-8") == "<html><body>my own start page</body></html>"
    assert video_page.read_bytes() == before
    assert youtube.lists_read == [] and youtube.fetched == []


def test_json_show_with_a_list_writes_no_index_so_any_page_may_be_there(tmp_path, youtube, capsys):
    (tmp_path / "index.html").write_text("<html>my own</html>", encoding="utf-8")
    listing = write_list(tmp_path, "TESTVIDEO01\n", name="index.txt")
    assert yt2html.main(["--json", "show", "--index", listing, "-o", str(tmp_path)]) == 0
    assert (tmp_path / "index.html").read_text(encoding="utf-8") == "<html>my own</html>"


def test_an_index_that_cannot_be_written(tmp_path, youtube, capsys):
    listing = write_list(tmp_path, "TESTVIDEO01\n")
    (tmp_path / "series.html").mkdir()               # a folder in the way
    assert yt2html.main(["--index-only", listing, "-o", str(tmp_path)]) == 1
    assert f"FAILED: index {tmp_path / 'series.html'}: " in capsys.readouterr().out


def test_load_json_with_a_list(tmp_path, youtube, capsys, saved):
    folder = saved.parent
    listing = write_list(tmp_path, "TESTVIDEO01\nTESTVIDEO02\n")
    assert yt2html.main(["--json", "use", "--index", listing, "-o", str(folder)]) == 0
    out = capsys.readouterr().out
    assert youtube.fetched == [] and f"Reading {saved}" in out
    assert "No saved data for TESTVIDEO02; skipped." in out
    assert "Done: 1 saved, 0 skipped (page exists), 0 failed, 1 without saved data." in out
    assert (folder / "series.html").is_file()


# Options ---------------------------------------------------------------------------

@pytest.mark.parametrize("argv, message", [
    (["--index", "a.txt", "--index-only", "a.txt"], "use one of them"),
    (["--index", "a.txt", url(1)], f"--index takes the videos from the list file; add {url(1)} "
                                   "to the file instead of giving it in the command"),
    (["--index-only", "a.txt", PLAYLIST], "--index-only takes the videos from the list file"),
    (["--index-only", "a.txt", "--page", "theme:dark", "--json", "add"],
     "--index-only downloads nothing and only makes the index, so it cannot be used with "
     "--json, --page (use --index FILE for that)"),
    (["--index-only", "a.txt", "--transcript"], "cannot be used with --transcript"),
    (["--index-only", "a.txt", "--page", "comments:0"], "cannot be used with --page"),
    (["--index-only", "a.txt", "--page", "theme:dark"], "cannot be used with --page"),
    (["--index-only", "a.txt", "--json", "refresh"], "cannot be used with --json ("),
    (["--index-only", "a.txt", "--take", "all"], "cannot be used with --take ("),
    (["--index"], "argument --index: expected one argument"),
])
def test_index_option_errors(capsys, argv, message):
    with pytest.raises(SystemExit) as stop:
        yt2html.parse_args(argv)
    assert stop.value.code == 2 and message in capsys.readouterr().err


@pytest.mark.parametrize("name, refused", [(name, key) for name, key in
                                           yt2html.INDEX_ONLY_REFUSES])
def test_every_refused_option(capsys, name, refused):
    value = {"page": ["--page", "comments:5"], "video": ["--video"],
             "transcript": ["--transcript"], "json": ["--json", "add"],
             "olang": ["--olang", "en"], "take": ["--take", "5"]}.get(refused, [name])
    with pytest.raises(SystemExit):
        yt2html.parse_args(["--index-only", "a.txt", *value])
    assert f"cannot be used with {name} (" in capsys.readouterr().err


def test_a_bad_list_stops_before_anything_is_downloaded(tmp_path, youtube, capsys):
    listing = write_list(tmp_path, "TESTVIDEO01\nnot a video\n")
    with pytest.raises(SystemExit) as stop:
        yt2html.main(["--index", listing, "-o", str(tmp_path)])
    assert stop.value.code == 2
    assert f"{listing}, line 2: not a video, playlist or video file" in capsys.readouterr().err
    assert youtube.fetched == [] and youtube.lists_read == []


def test_index_works_with_the_json_options(tmp_path, youtube):
    listing = write_list(tmp_path, "TESTVIDEO01\n")
    for parameter in ("add", "refresh"):
        assert yt2html.parse_args(["--index", listing, "--json", parameter]).list.children


# --reverse (unofficial, the user's 20.11.2026: not in --help or the README) ----------

REVERSE_LIST = (f"# Series\n> Intro, see https://www.youtube.com/watch?v=OTHERVIDE01\n"
                f"## Part\n= My title\nTESTVIDEO01\n"
                f"> A note naming https://www.youtube.com/watch?v=OTHERVIDE02\n"
                f"{PLAYLIST_ID}\n### Sub\nMój klip & co.webm\n"
                f"> see https://www.youtube.com/watch?v=OTHERVIDE03\n"
                f"Missing & lost.mkv\nTESTVIDEO04\n"
                f"TESTVIDEO05\nTESTVIDEO01\nPLtest0987654321\n")
REVERSED = ["TESTVIDEO01", "TESTVIDEO02", "TESTVIDEO03", "Mój klip & co.webm",
            "Missing & lost.mkv", "TESTVIDEO04", "TESTVIDEO05", "TESTVIDEO01", "PLtest0987654321"]


def reverse_folder(tmp_path):
    page(tmp_path, "TESTVIDEO01")
    page(tmp_path, "TESTVIDEO02")
    page(tmp_path, "TESTVIDEO04", unavailable="removed")   # no YouTube link: its page's name
    (tmp_path / "Clip [TESTVIDEO03].mp4").write_bytes(b"x")  # a file, no page
    shutil.copy(Path(__file__).parent / "data" / "short.webm", tmp_path / "Mój klip & co.webm")
    return {PLAYLIST_ID: playlist("TESTVIDEO02", "TESTVIDEO03"), "PLtest0987654321": None}


@pytest.mark.parametrize("settings", ["", "!numbers: no\n!layout: cards\n",
                                      "!thumbnails: no\n!layout: compact\n"])
def test_reverse_lines_are_the_videos_in_order(tmp_path, settings):
    playlists = reverse_folder(tmp_path)
    result = html(tmp_path, settings + REVERSE_LIST, playlists)
    assert index.reverse_lines(result) == REVERSED      # links in notes are not videos
    assert "no longer on YouTube" in result and "file not found" in result
    assert "playlist could not be read" in result


def test_reverse_writes_a_list_file_that_reads_back(tmp_path, capsys):
    playlists = reverse_folder(tmp_path)
    (tmp_path / "series.html").write_text(html(tmp_path, REVERSE_LIST, playlists), "utf-8")
    target = tmp_path / "back.txt"
    assert yt2html.main(["--reverse", str(tmp_path / "series.html"), str(target)]) == 0
    assert target.read_bytes() == ("\n".join(REVERSED) + "\n").encode("utf-8")   # no BOM
    assert f"Saved list: {target} (9 videos)" in capsys.readouterr().out
    listing = index.read_list_file(str(target))
    assert [row.ref for row in listing.children] == [
        "TESTVIDEO01", "TESTVIDEO02", "TESTVIDEO03", "Mój klip & co.webm", "Missing & lost.mkv",
        "TESTVIDEO04", "TESTVIDEO05", "TESTVIDEO01", "PLtest0987654321"]
    # the name taken: "-1" before the extension; both taken: an error, nothing written
    assert yt2html.main(["--reverse", str(tmp_path / "series.html"), str(target)]) == 0
    other = tmp_path / "back-1.txt"
    assert other.read_text("utf-8") == target.read_text("utf-8")
    assert f"Note: {target} exists, so the list went to {other}." in capsys.readouterr().out
    with pytest.raises(SystemExit):
        yt2html.main(["--reverse", str(tmp_path / "series.html"), str(target)])
    assert f"'{target}' and '{other}' exist; give another name" in capsys.readouterr().err
    assert sorted(p.name for p in tmp_path.glob("back*")) == ["back-1.txt", "back.txt"]


def test_reverse_makes_a_missing_folder(tmp_path, capsys):
    playlists = reverse_folder(tmp_path)
    (tmp_path / "series.html").write_text(html(tmp_path, REVERSE_LIST, playlists), "utf-8")
    target = tmp_path / "new" / "deeper" / "back.txt"
    assert yt2html.main(["--reverse", str(tmp_path / "series.html"), str(target)]) == 0
    assert target.read_text("utf-8").splitlines() == REVERSED


REVERSED_DETAILS = """\
= Mine
= !date: 03.08.2019 !lang: en
Mój klip & co.webm

= My title
= !date: 03.05.2024 !lang: pl
TESTVIDEO01

= Title of TESTVIDEO02
= !lang: pl
TESTVIDEO02

= Clip
TESTVIDEO03

= Mój klip & co
Mój klip & co.webm

= Missing & lost
Missing & lost.mkv

= Title of TESTVIDEO04
= !lang: pl
TESTVIDEO04

TESTVIDEO05

= Title of TESTVIDEO01
= !date: 03.05.2024 !lang: pl
TESTVIDEO01

PLtest0987654321
"""


def test_reverse_details_write_what_the_rows_show(tmp_path, capsys):
    """The user, 22.11.2026: each video under "= title" and "= !date: … !lang: …"
    with what its row shows (the user knows which were his own); nothing for
    what a row does not show; a row showing only the id has no title."""
    playlists = reverse_folder(tmp_path)
    page(tmp_path, "TESTVIDEO01", published="2024-05-03")
    text = "= Mine\n= !date: 3.8.19 !lang: EN\nMój klip & co.webm\n" + REVERSE_LIST
    (tmp_path / "series.html").write_text(html(tmp_path, text, playlists), "utf-8")
    target = tmp_path / "back.txt"
    assert yt2html.main(["--reverse", str(tmp_path / "series.html"), str(target),
                         "details:title,date,lang"]) == 0
    assert target.read_bytes() == REVERSED_DETAILS.encode("utf-8")       # no BOM, LF
    assert f"Saved list: {target} (10 videos)" in capsys.readouterr().out
    # it reads back, and the index made from it shows the same
    again = html(tmp_path, target.read_text("utf-8"), playlists)
    assert index.reverse_details(again) == REVERSED_DETAILS.splitlines()
    # !dates: no: the index shows no dates, so none are written
    (tmp_path / "plain.html").write_text(html(tmp_path, "!dates: no\n" + text, playlists), "utf-8")
    assert yt2html.main(["--reverse", str(tmp_path / "plain.html"),
                         str(tmp_path / "plain.txt"), "DETAILS:Title,Date,Lang"]) == 0
    written = (tmp_path / "plain.txt").read_text("utf-8")
    assert "!date" not in written and "= !lang: en\nMój klip" in written


@pytest.mark.parametrize("settings", ["!numbers: no\n!layout: cards\n",
                                      "!thumbnails: no\n!layout: compact\n"])
def test_reverse_details_in_every_layout(tmp_path, settings):
    playlists = reverse_folder(tmp_path)
    page(tmp_path, "TESTVIDEO01", published="2024-05-03")
    text = "= Mine\n= !date: 3.8.19 !lang: EN\nMój klip & co.webm\n" + REVERSE_LIST
    assert (index.reverse_details(html(tmp_path, settings + text, playlists))
            == REVERSED_DETAILS.splitlines())


@pytest.mark.parametrize("make, args, message", [
    (None, ["series.htm", "x.txt"], "--reverse takes an index page (e.g. index.html) or a folder"),
    (None, ["none.html", "x.txt"], "cannot read index page"),
    ("<html><main class=\"page\">a video page</main>", ["page.html", "x.txt"],
     "'{page}' is not an index page made by yt2html"),
    ('<main class="page index layout-plain">\n<h1 class="title">T</h1>\n</main>',
     ["page.html", "x.txt"], "no videos in"),
])
def test_reverse_errors(tmp_path, capsys, make, args, message):
    if make:
        (tmp_path / args[0]).write_text(make, "utf-8")
    with pytest.raises(SystemExit):
        yt2html.main(["--reverse", *(str(tmp_path / a) for a in args)])
    assert message.format(page=tmp_path / args[0]) in capsys.readouterr().err   # "\\" on Windows
    assert not (tmp_path / "x.txt").exists()


@pytest.mark.parametrize("extra, named", [(["URL"], "a URL"), (["-o", "out"], "-o"),
                                          (["--page", "theme:dark"], "--page"),
                                          (["--page"], "--page"), (["--take", "5"], "--take")])
def test_reverse_takes_nothing_else_and_is_not_in_help(capsys, extra, named):
    with pytest.raises(SystemExit):   # (after it, a URL would be its third value)
        yt2html.main([*extra, "--reverse", "a.html", "b.txt"] if extra == ["URL"] else
                     ["--reverse", "a.html", "b.txt", *extra])
    assert (f"--reverse only writes the list of an index page, so it cannot be used with "
            f"{named}") in capsys.readouterr().err
    with pytest.raises(SystemExit):
        yt2html.main(["--help"])
    assert "--reverse" not in capsys.readouterr().out


def test_the_old_reverse_details_is_gone(capsys):
    with pytest.raises(SystemExit):
        yt2html.main(["--reverse-details", "a.html", "b.txt"])
    assert "unrecognized arguments: --reverse-details" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        yt2html.main(["--reverse", "a.html", "b.txt", "--reverse", "a.html", "c.txt"])
    assert "--reverse is given more than once" in capsys.readouterr().err


@pytest.mark.parametrize("details, lines", [
    ("details:no", REVERSED),
    ("details:title", ["= My title", "TESTVIDEO01", "", "= Title of TESTVIDEO02", "TESTVIDEO02"]),
    ("details:lang,date", ["= !lang: pl !date: 03.05.2024", "TESTVIDEO01", "", "= !lang: pl",
                           "TESTVIDEO02"]),
    # "= title" on its own line above, wherever title stands
    ("details:date,title", ["= My title", "= !date: 03.05.2024", "TESTVIDEO01", "",
                            "= Title of TESTVIDEO02", "TESTVIDEO02"]),
])
def test_reverse_details_as_asked(tmp_path, details, lines):
    playlists = reverse_folder(tmp_path)
    page(tmp_path, "TESTVIDEO01", published="2024-05-03")
    (tmp_path / "series.html").write_text(html(tmp_path, REVERSE_LIST, playlists), "utf-8")
    target = tmp_path / "back.txt"
    assert yt2html.main(["--reverse", str(tmp_path / "series.html"), str(target), details]) == 0
    written = target.read_text("utf-8").splitlines()
    assert written[:len(lines)] == lines


@pytest.mark.parametrize("values, message", [
    (["details:"], "the third value is details:title,date,lang,chapters (any of them) or "
                   "details:no"),
    (["details:title,"], "the third value is details:"),
    (["title,date"], "the third value is details:"),
    (["details:no,date"], "'details:no,date': no goes alone (no details at all)"),
    (["details:title,year"], "'year' is not a detail (title, date, lang or chapters)"),
    (["details:date,Date"], "'details:date,Date': date is given more than once"),
    (["details:date", "more"], "--reverse takes the index page, the list file and, if you "
                               "like, details:title,date,lang"),
])
def test_reverse_details_errors(tmp_path, capsys, values, message):
    with pytest.raises(SystemExit):
        yt2html.main(["--reverse", str(tmp_path / "a.html"), str(tmp_path / "x.txt"), *values])
    assert message in capsys.readouterr().err
    assert not (tmp_path / "x.txt").exists()


def test_reverse_without_the_lists_name(tmp_path, capsys):
    """The list's name left out: details: stood in its place and became the
    list's name (on Windows a traceback; the user, 04.12.2026)."""
    for details in ("details:title,date,lang", "Details:no"):
        with pytest.raises(SystemExit):
            yt2html.main(["--reverse", "index.html", details])
        assert (f"--reverse: the list file's name is missing ({details} stands in its place); "
                f"give: --reverse index.html list.txt {details}") in capsys.readouterr().err


@pytest.mark.parametrize("name", ["lista:2026.txt", "a?.txt", 'a"b.txt', "a|b.txt", "a*.txt",
                                  "a<b>.txt"])
def test_a_lists_name_windows_refuses(tmp_path, capsys, name):
    """On every system (a list made on one is used on another); the folders
    before the name are not checked."""
    with pytest.raises(SystemExit):
        yt2html.main(["--reverse", str(tmp_path / "a.html"), str(tmp_path / name)])
    assert (f"'{name}' cannot be a file name: Windows does not allow : * ? \" < > | in names"
            in capsys.readouterr().err)
    with pytest.raises(SystemExit):
        yt2html.main(["--channel", "@x", str(tmp_path / name), "last:1"])
    assert "cannot be a file name" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())
    assert index.list_target(str(tmp_path / "x.txt"))[0] == tmp_path / "x.txt"


def test_reverse_cannot_write(tmp_path, capsys, monkeypatch):
    playlists = reverse_folder(tmp_path)
    (tmp_path / "series.html").write_text(html(tmp_path, REVERSE_LIST, playlists), "utf-8")

    def refused(src, dst):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(yt2html.os, "replace", refused)
    target = tmp_path / "back.txt"
    assert yt2html.main(["--reverse", str(tmp_path / "series.html"), str(target)]) == 1
    assert (f"FAILED: cannot write the list '{target}': Access is denied; nothing was written"
            in capsys.readouterr().out)
    assert sorted(p.name for p in tmp_path.glob("back*")) == []


# Videos a playlist no longer has, kept in the folder -------------------------------------

def removed_rows(page_html: str) -> list[str]:
    return [row_id(row) for row in rows(page_html) if "removed from the playlist</span>" in row]


def row_id(row_html: str) -> str:
    return re.search(r"watch\?v=([\w-]+)", row_html).group(1)


def test_videos_removed_from_the_playlist_stay_at_its_end(tmp_path):
    for n, position in ((1, 1), (4, 4), (5, 2), (6, None)):
        page(tmp_path, f"TESTVIDEO0{n}", playlist=PLAYLIST_ID,
             **{"playlist-position": position and str(position)})
    page(tmp_path, "TESTVIDEO07")                                 # downloaded on its own
    page(tmp_path, "TESTVIDEO09", name="Episode [Q5xYz123abc] again [TESTVIDEO09].html",
         playlist=PLAYLIST_ID, **{"playlist-position": "9"})    # an id-like title
    page(tmp_path, "TESTVIDEO08", playlist="PLother000001", **{"playlist-position": "1"})
    lists = {PLAYLIST_ID: playlist("TESTVIDEO02", "TESTVIDEO01", "TESTVIDEO03")}
    result = html(tmp_path, f"# Series\n{PLAYLIST_ID}\n", lists)
    # the playlist as YouTube has it now, then the removed ones by their old places
    # (no place known: first), each with its note; the others' pages are not shown
    assert [row_id(row) for row in rows(result)] == [
        "TESTVIDEO02", "TESTVIDEO01", "TESTVIDEO03", "TESTVIDEO06", "TESTVIDEO05", "TESTVIDEO04",
        "TESTVIDEO09"]
    assert removed_rows(result) == ["TESTVIDEO06", "TESTVIDEO05", "TESTVIDEO04", "TESTVIDEO09"]
    assert line_of(rows(result)[-2]).endswith(
        '<span class="miss">only the page downloaded</span> · <a href="https://www.youtube.com'
        '/watch?v=TESTVIDEO04" target="_blank" rel="noopener noreferrer" title="Title of '
        'TESTVIDEO04">YouTube</a> · <span class="removed">removed from the playlist</span>')
    assert blocks(result)[-1] == "row d0 7"                     # numbered on
    note = re.search(r'playlist-note"><p>(.*?)</p>', result).group(1)
    assert ' · 3 videos <span class="days">(+4 removed from the playlist, kept here)</span> · ' \
        in note
    assert "TESTVIDEO07" not in result and "TESTVIDEO08" not in result


def test_a_removed_video_s_page_in_capitals_is_found(tmp_path):
    # review F2: "*.html" missed "Page [ID].HTML" where case counts
    page(tmp_path, "TESTVIDEO04", name="Page [TESTVIDEO04].HTML", playlist=PLAYLIST_ID,
         **{"playlist-position": "4"})
    result = html(tmp_path, f"# Series\n{PLAYLIST_ID}\n", {PLAYLIST_ID: playlist("TESTVIDEO01")})
    assert removed_rows(result) == ["TESTVIDEO04"]


def test_a_removed_video_shown_elsewhere_is_shown_there_only(tmp_path):
    for n in (1, 2, 3):
        page(tmp_path, f"TESTVIDEO0{n}", published="2024-05-0" + str(n),
             playlist=PLAYLIST_ID, **{"playlist-position": str(n)})
    lists = {PLAYLIST_ID: playlist("TESTVIDEO01"), "PLother000001": playlist("TESTVIDEO02"),
             "PLthird000001": playlist()}
    text = (f"# Series\n## A\n{PLAYLIST_ID}\n## B\nPLother000001\n## C\nTESTVIDEO03\n"
            f"## D\nPLthird000001\n")
    result = html(tmp_path, text, lists)
    assert removed_rows(result) == []                 # in another playlist, a row of its own
    assert "removed from the playlist, kept here" not in result
    # in two playlists' pages... the page names one: there, and only once
    page(tmp_path, "TESTVIDEO04", playlist="PLthird000001", **{"playlist-position": "3"})
    text = f"# Series\n## A\nPLthird000001\n## B\nPLthird000001\n"
    assert removed_rows(html(tmp_path, text, lists)) == ["TESTVIDEO04"]
    # a span of days counts the playlist's videos, not the removed ones
    line = re.search(r'playlist-note"><p>(.*?)</p>', html(tmp_path, f"{PLAYLIST_ID}\n", {
        PLAYLIST_ID: playlist("TESTVIDEO01")})).group(1)
    assert ('1 video <span class="days">(01.05.2024)</span> <span class="days">(+2 removed '
            'from the playlist, kept here)</span>') in line


def test_a_video_back_in_the_playlist_is_in_its_place(tmp_path):
    page(tmp_path, "TESTVIDEO01", playlist=PLAYLIST_ID, **{"playlist-position": "1"})
    result = html(tmp_path, f"{PLAYLIST_ID}\n",
                  {PLAYLIST_ID: playlist("TESTVIDEO02", "TESTVIDEO01")})
    assert removed_rows(result) == [] and "kept here" not in result


def test_the_page_names_its_playlist_and_place(info):
    info[yt2html.PLAYLIST_KEY] = {"id": PLAYLIST_ID, "title": "T", "position": 7, "count": 9}
    meta = yt2html.page_metadata(info, dt.date(2026, 11, 6), "cover")
    assert (meta["yt2html:playlist"], meta["yt2html:playlist-position"]) == (PLAYLIST_ID, "7")
    assert list(meta)[-3:] == ["yt2html:playlist", "yt2html:playlist-position", "yt2html:cover"]
    info[yt2html.PLAYLIST_KEY] = {"id": PLAYLIST_ID, "position": None}
    meta = yt2html.page_metadata(info, dt.date(2026, 11, 6))
    assert meta["yt2html:playlist"] == PLAYLIST_ID and "yt2html:playlist-position" not in meta
    info[yt2html.PLAYLIST_KEY] = {"id": None, "position": 3}
    assert not {"yt2html:playlist", "yt2html:playlist-position"} & set(
        yt2html.page_metadata(info, dt.date(2026, 11, 6)))
    info[yt2html.PLAYLIST_KEY] = None
    assert "yt2html:playlist" not in yt2html.page_metadata(info, dt.date(2026, 11, 6))


def test_a_video_removed_after_its_download(tmp_path, youtube, capsys):
    listing = write_list(tmp_path, f"# Series\n{PLAYLIST_ID}\n")
    assert yt2html.main(["--index", listing, "-o", str(tmp_path)]) == 0
    second = yt2html.read_page_metadata(yt2html.existing_page(tmp_path, "TESTVIDEO02"))
    assert (second["yt2html:playlist"], second["yt2html:playlist-position"]) == (PLAYLIST_ID, "2")
    youtube.playlists[PLAYLIST_ID] = [entry(3), entry(1)]      # 2 removed, 3 added
    assert yt2html.main(["--index-only", listing, "-o", str(tmp_path)]) == 0
    result = (tmp_path / "series.html").read_text(encoding="utf-8")
    assert [row_id(row) for row in rows(result)] == ["TESTVIDEO03", "TESTVIDEO01", "TESTVIDEO02"]
    assert removed_rows(result) == ["TESTVIDEO02"]


# --reverse with details:chapters (the user, 26.12.2026) ---------------------------------

REVERSED_CHAPTERS = """\
# Series

## Part
TESTVIDEO01

### Test playlist
TESTVIDEO02
TESTVIDEO03

### Sub
Mój klip & co.webm
Missing & lost.mkv
TESTVIDEO04
TESTVIDEO05
TESTVIDEO01
PLtest0987654321"""


@pytest.mark.parametrize("settings", ["", "!numbers: no\n!layout: cards\n"])
def test_reverse_chapters_in_their_places(tmp_path, settings):
    """The "#" title and every chapter, a playlist's too, with the videos one
    under another; the index made from it has the same chapters."""
    playlists = reverse_folder(tmp_path)
    result = html(tmp_path, settings + REVERSE_LIST, playlists)
    assert index.reverse_details(result, ("chapters",)) == REVERSED_CHAPTERS.splitlines()
    again = html(tmp_path, settings + REVERSED_CHAPTERS, playlists)
    assert ([line for line in blocks(again) if line.startswith("h")]
            == [line for line in blocks(result) if line.startswith("h")])
    assert index.reverse_lines(again) == REVERSED


def test_reverse_chapters_with_the_other_details(tmp_path):
    page(tmp_path, "TESTVIDEO01", published="2024-05-03")
    result = html(tmp_path, "# A & B <x>\n## One & two\n= Mine\nTESTVIDEO01\n"
                            "###\nTESTVIDEO02\n#### Deep\nTESTVIDEO03\n")
    assert index.reverse_details(result, ("title", "date", "chapters")) == [
        "# A & B <x>", "", "## One & two", "", "= Mine", "= !date: 03.05.2024", "TESTVIDEO01",
        "", "###", "", "TESTVIDEO02", "", "#### Deep", "", "TESTVIDEO03"]


def test_reverse_chapters_take_the_title_only_from_a_hash_line(tmp_path):
    lists = {"PLtest0000000000000001": playlist("TESTVIDEO02")}
    for text, playlists in (("TESTVIDEO01\n", {}),                 # the file's name
                            ("PLtest0000000000000001\n", lists)):  # the only playlist's
        result = html(tmp_path, text, playlists)
        assert '<h1 class="title">' in result
        assert not any(line.startswith("#") for line in index.reverse_details(result, ("chapters",)))
    # an index made before 26.12.2026 (no data-text): no title either
    old = html(tmp_path, "# Old\nTESTVIDEO01\n").replace(' data-text="Old"', "")
    assert index.reverse_details(old, ("chapters",)) == ["TESTVIDEO01"]


def test_reverse_chapters_from_the_command_and_not_with_a_folder(tmp_path, capsys):
    playlists = reverse_folder(tmp_path)
    (tmp_path / "series.html").write_text(html(tmp_path, REVERSE_LIST, playlists), "utf-8")
    target = tmp_path / "back.txt"
    assert yt2html.main(["--reverse", str(tmp_path / "series.html"), str(target),
                         "details:Chapters"]) == 0
    assert target.read_text("utf-8") == REVERSED_CHAPTERS + "\n"
    with pytest.raises(SystemExit):
        yt2html.main(["--reverse", str(tmp_path), str(tmp_path / "f.txt"), "details:chapters"])
    assert "details: goes with an index page" in capsys.readouterr().err


# --reverse FOLDER LIST: the video files of a folder, by name ------------------------------

def test_reverse_a_folder(tmp_path, capsys):
    folder = tmp_path / "videos"
    folder.mkdir()
    for name in ["02 b.mp4", "01 a.MKV", "10 c.webm", "2 d.m4v", "Zebra.mp4", "apple.mp4",
                 "#1 intro.mp4", "Title [TESTVIDEO01].mp4", "Title [TESTVIDEO01].f399.mp4", "Title [TESTVIDEO01].temp.mp4",
                 "Title [TESTVIDEO01].pl.dubbed.m4a", "notes.txt", "clip.avi", "x.mp4.part"]:
        (folder / name).write_bytes(b"x")
    (folder / "sub").mkdir()
    (folder / "sub" / "inner.mp4").write_bytes(b"x")
    target = tmp_path / "out" / "list.txt"
    assert yt2html.main(["--reverse", str(folder), str(target)]) == 0
    # plain order, any case; every video file as it is (also "#1 …", corrected by hand)
    assert target.read_text("utf-8").splitlines() == [
        "#1 intro.mp4", "01 a.MKV", "02 b.mp4", "10 c.webm", "2 d.m4v", "apple.mp4",
        "Title [TESTVIDEO01].mp4", "Zebra.mp4"]
    assert f"Saved list: {target} (8 videos)" in capsys.readouterr().out
    # never written over; details:no asks for nothing
    assert yt2html.main(["--reverse", str(folder), str(target), "details:no"]) == 0
    assert (tmp_path / "out" / "list-1.txt").read_text("utf-8") == target.read_text("utf-8")


@pytest.mark.parametrize("make, extra, message", [
    (True, ["details:title"], "--reverse: a folder gives only its files' names, so no "
                              "details:title; details: goes with an index page"),
    (False, [], "no video files in '"),
])
def test_reverse_a_folder_errors(tmp_path, capsys, make, extra, message):
    if make:
        (tmp_path / "a.mp4").write_bytes(b"x")
    (tmp_path / "notes.txt").write_bytes(b"x")
    with pytest.raises(SystemExit):
        yt2html.main(["--reverse", str(tmp_path), str(tmp_path / "list.txt"), *extra])
    assert message in capsys.readouterr().err
    assert not (tmp_path / "list.txt").exists()


# The subtitle: the second "=" line (the user, 05.12.2026) ----------------------------

SUBTITLED = ('= Co robili ludzie?\n= An *English* "title" & [more](https://example.com/a)\n'
             'TESTVIDEO01\n> A note.\n')


@pytest.mark.parametrize("numbers", ["yes", "no"])
def test_a_subtitle_stands_under_the_title_formatted_as_a_note(tmp_path, numbers):
    page(tmp_path, "TESTVIDEO01")
    row = rows(html(tmp_path, f"!numbers: {numbers}\n" + SUBTITLED))[0]
    sub = ('<div class="sub" data-text="An *English* &quot;title&quot; &amp; '
           '[more](https://example.com/a)">An <em>English</em> &quot;title&quot; &amp; '
           '<a href="https://example.com/a" target="_blank" rel="noopener noreferrer">more</a>'
           '</div>')
    head = (f'<div class="head"><a class="name" href="Page%20TESTVIDEO01%20%5BTESTVIDEO01%5D.html" '
            f'target="_blank" rel="noopener noreferrer">Co robili ludzie?</a>{sub}</div>')
    # beside the number, in the title's column; without numbers the same, alone
    expected = (f'<div class="title"><span class="num">1</span> {head}</div>' if numbers == "yes"
                else head)
    assert f'<div class="info">{expected}<div class="line">' in row
    assert row.index("A note.") > row.index('<div class="line">')   # notes stay under the line


def test_a_subtitle_of_ones_own_file(tmp_path):
    (tmp_path / "clip.webm").write_bytes(b"x")
    row = rows(html(tmp_path, "= Holiday\n= Summer 2019\nclip.webm\n"))[0]
    assert '<div class="sub" data-text="Summer 2019">Summer 2019</div></div>' in row


def test_without_a_subtitle_the_row_is_as_before(tmp_path):
    page(tmp_path, "TESTVIDEO01")
    row = rows(html(tmp_path, "= Only a title\nTESTVIDEO01\n"))[0]
    assert 'class="head"' not in row and 'class="sub"' not in row


def test_reverse_details_write_the_subtitle_as_written(tmp_path):
    """The user, 05.12.2026: with the title, the second "=" line, formatting
    marks included; without title neither; it reads back the same."""
    page(tmp_path, "TESTVIDEO01", published="2024-05-03")
    page(tmp_path, "TESTVIDEO02")
    text = SUBTITLED + "= Plain\nTESTVIDEO02\n"
    shown = html(tmp_path, text)
    assert index.reverse_details(shown, ("title", "date")) == [
        "= Co robili ludzie?", '= An *English* "title" & [more](https://example.com/a)',
        "= !date: 03.05.2024", "TESTVIDEO01", "", "= Plain", "TESTVIDEO02"]
    assert index.reverse_details(shown, ("date",)) == [
        "= !date: 03.05.2024", "TESTVIDEO01", "", "TESTVIDEO02"]
    again = html(tmp_path, "\n".join(index.reverse_details(shown, ("title",))))
    assert index.reverse_details(again, ("title",)) == index.reverse_details(shown, ("title",))
    assert index.reverse_lines(shown) == ["TESTVIDEO01", "TESTVIDEO02"]


def test_line_numbers_count_only_line_breaks(tmp_path):
    # review D8: U+2028 in a note is no line break for an editor, nor here
    # (bytes: write_text() on Windows would turn the "\n" of "\r\n" into "\r\n")
    path = tmp_path / "series.txt"
    path.write_bytes("> a\u2028note\u2029b\x0c\r\nnonsense\n".encode("utf-8"))
    with pytest.raises(index.ListFileError) as error:
        index.read_list_file(str(path))
    assert str(error.value).endswith("line 2: not a video, playlist or video file: nonsense "
                                     "(comments start with //)")
    path.write_bytes("TESTVIDEO01\r> one\u2028two\n".encode("utf-8"))
    assert [item.ref for item in index.read_list_file(str(path)).items()] == ["TESTVIDEO01"]


def test_odd_whitespace_in_the_list_file(tmp_path):
    # the user's choice 20.12.2026 (B): in his own text, U+2028 and U+2029 end
    # a note's paragraph like a new ">" line (a heading or title: a space),
    # U+200B goes, U+00A0 stays (Polish typography); line numbers as before
    path = tmp_path / "series.txt"
    path.write_bytes("# Talks\u2028one\n## Part\u2029two\n= Zoom\u200bInfo\u00a0talk\n"
                     "TESTVIDEO01\n> first\u2028second\u2029 \u2028third\u200b\n"
                     "nonsense\n".encode("utf-8"))
    with pytest.raises(index.ListFileError) as error:
        index.read_list_file(str(path))
    assert "line 6: not a video" in str(error.value)
    path.write_bytes(path.read_bytes().replace(b"nonsense\n", b""))
    listed = index.read_list_file(str(path))
    assert listed.title == "Talks one"
    chapter, = listed.children
    assert chapter.text == "Part two"
    item, = listed.items()
    assert item.title == "ZoomInfo\u00a0talk"
    assert item.notes == ["first", "second", "third"]


# !banner: an image above the title, like a channel's (the user, 13.12.2026) -------------

ID1 = "TESTVIDEO01"

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00"
       b"\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00"
       b"\x00\x00\x00IEND\xaeB`\x82")


def test_a_banner_above_the_title(tmp_path):
    (tmp_path / "Jak To Robili baner.png").write_bytes(PNG)
    import base64
    embedded = f'<img class="banner" src="data:image/png;base64,{base64.b64encode(PNG).decode()}" alt="">'
    # a name with spaces as written; quotes around it go
    for line in ("!banner: Jak To Robili baner.png", '!banner: "Jak To Robili baner.png"',
                 "!layout: cards !banner: Jak To Robili baner.png"):
        page, builder = build(tmp_path, f"{line}\n# Series\n{ID1}\n")
        assert f'{embedded}\n<h1 class="title" data-text="Series">Series</h1>' in page, line
        assert not [n for n in builder.console_notes(advice=False) if "banner" in n]
    assert index.read_list_file(write_list(tmp_path, "!banner: x.png\n")).settings[
        "theme"] == "auto"                                      # the others as before
    # none: nothing
    assert 'class="banner"' not in html(tmp_path, f"# Series\n{ID1}\n")
    # cards: the cards' corners; the other layouts square
    assert ".index .banner{display:block;width:100%;height:auto;margin:0 0 16px}" in index.INDEX_CSS
    assert ".index.layout-cards .banner{border-radius:8px}" in index.INDEX_CSS


def test_a_banner_not_there_is_a_note(tmp_path):
    page, builder = build(tmp_path, f"// x\n!banner: missing.jpg\n{ID1}\n")
    assert 'class="banner"' not in page
    assert builder.console_notes(advice=False)[0] == (
        f"line 2: !banner: no such file: missing.jpg (looked for in {tmp_path}); "
        "the index is made without it")
    (tmp_path / "notes.txt").write_text("not an image", encoding="utf-8")
    page, builder = build(tmp_path, f"!banner: notes.txt\n{ID1}\n")
    assert 'class="banner"' not in page
    assert builder.console_notes(advice=False)[0] == (
        "line 1: !banner: not an image: notes.txt; the index is made without it")


@pytest.mark.parametrize("text, message", [
    ("!banner:\n", "line 1: !banner names an image file in the output folder, "
                   "e.g. !banner: Banner.jpg"),
    ('!banner: ""\n', "!banner names an image file"),
    ("!banner: a.jpg\n!banner: b.jpg\n", "line 2: !banner is given twice"),
    (f"{ID1}\n!banner: a.jpg\n", "line 2: !banner: a.jpg: settings go at the top of the file"),
])
def test_banner_errors(tmp_path, text, message):
    with pytest.raises(index.ListFileError, match=re.escape(message)):
        index.read_list_file(write_list(tmp_path, text))


@pytest.mark.browser
def test_the_banner_in_the_browser(tmp_path, chromium):
    import struct, zlib
    def png(width, height):
        def chunk(kind, data):
            return (struct.pack(">I", len(data)) + kind + data
                    + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))
        raw = b"".join(b"\0" + b"\x80\x40\x20" * width for _ in range(height))
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2,
                                                                0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    (tmp_path / "b.png").write_bytes(png(600, 100))
    for layout, radius in (("cards", "8px"), ("plain", "0px"), ("compact", "0px")):
        path = tmp_path / "index.html"
        path.write_text(html(tmp_path, f"!layout: {layout} !banner: b.png\n# Series\n{ID1}\n"),
                        encoding="utf-8")
        page = chromium.new_page(viewport={"width": 1280, "height": 900})
        try:
            page.goto(path.as_uri())
            banner, title = page.locator(".banner"), page.locator("h1.title")
            box, main = banner.bounding_box(), page.locator("main").bounding_box()
            assert banner.evaluate("e => getComputedStyle(e).borderTopLeftRadius") == radius, layout
            assert abs(box["width"] / box["height"] - 6) < 0.05              # not cropped
            assert title.bounding_box()["y"] - (box["y"] + box["height"]) >= 16
            pad = page.evaluate("parseFloat(getComputedStyle(document.querySelector('main'))"
                                ".paddingLeft) + parseFloat(getComputedStyle(document."
                                "querySelector('main')).paddingRight)")
            assert abs(box["width"] - (main["width"] - pad)) < 1               # the column's width
        finally:
            page.close()
