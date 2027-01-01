"""Shared test helpers: synthetic YouTube data and fakes for the network.

All data here is made up, but shaped like the real structures seen on the
reference videos listed in README.md (section B). No test touches the
network unless it is marked "online" and pytest runs with --online; tests
marked "browser" (Chromium with Playwright) run only with --browser.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import re
import time
import urllib.parse

import pytest

from yt2html import cli, common, fetching, transcripts


# Chromium for the tests marked "browser" (one per test module)

@pytest.fixture(scope="module")
def chromium():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except sync_api.Error:
            try:   # without Playwright's own Chromium: an installed Chrome
                browser = playwright.chromium.launch(channel="chrome")
            except sync_api.Error as error:
                pytest.skip(f"no Chromium for Playwright ({error.message.splitlines()[0]}); "
                            "run: uv run --group browser playwright install chromium")
        yield browser
        browser.close()


# --------------------------------------------------------------------------
# pytest options: online tests are skipped unless --online is given, browser
# tests unless --browser is given
# --------------------------------------------------------------------------

def pytest_addoption(parser):
    parser.addoption("--online", action="store_true",
                     help="also run tests that download real pages from YouTube")
    parser.addoption("--browser", action="store_true",
                     help="also run tests that click pages in Chromium (Playwright)")


SKIPPED = {"online": "needs --online (downloads from YouTube)",
           "browser": "needs --browser (Chromium with Playwright)"}


def pytest_collection_modifyitems(config, items):
    for mark, reason in SKIPPED.items():
        if config.getoption(f"--{mark}"):
            continue
        skip = pytest.mark.skip(reason=reason)
        for item in items:
            if mark in item.keywords:
                item.add_marker(skip)


# --------------------------------------------------------------------------
# No network and no waiting in offline tests
# --------------------------------------------------------------------------

REAL_CONNECTED = fetching.connected   # (the tests of it: test_connection.py)
REAL_FETCH_IMAGE = fetching.fetch_image   # (the tests of it: test_sections.py)


@pytest.fixture(autouse=True)
def offline(monkeypatch, request):
    """Images are never downloaded and time.sleep does not wait; no run of a
    test writes to the service log of the computer the tests run on (tests
    of the log set YT2HTML_LOG themselves)."""
    monkeypatch.delenv(cli.SERVICE_LOG_ENV, raising=False)
    monkeypatch.setattr(transcripts, "caption_cache", {})   # each test downloads afresh
    monkeypatch.setattr(transcripts, "last_translation", None)   # no translation asked for yet
    if "online" in request.keywords:
        return
    monkeypatch.setattr(fetching, "fetch_image", lambda url: None)
    monkeypatch.setattr(fetching, "connected", lambda: True)
    monkeypatch.setattr(time, "sleep", lambda seconds: None)


# --------------------------------------------------------------------------
# Small helpers several test files use (a file that needs its own variant
# under one of these names defines it itself)
# --------------------------------------------------------------------------

def run(capsys, *argv):
    """The command run in the test: its exit code and what it printed."""
    code = cli.main(list(argv))
    return code, capsys.readouterr().out


def url(n: int) -> str:
    return f"https://www.youtube.com/watch?v=TESTVIDEO0{n}"


def page(folder):
    """The test video's page in the folder."""
    return next(folder.glob("*[[]TESTVIDEO01[]].html"))


def row(html, name):
    """What a row of About this copy says."""
    return re.search(rf"<dt>{name}</dt><dd>(.*?)</dd>", html, re.S).group(1)


def vfmt(fid, height, vcodec, size, fps=25, **extra):
    """A video-only format as yt-dlp lists it."""
    return {"format_id": fid, "ext": "mp4", "height": height, "vcodec": vcodec,
            "acodec": "none", "fps": fps, "filesize": size, **extra}


# --------------------------------------------------------------------------
# Builders for YouTube structures (ytInitialData / player response)
# --------------------------------------------------------------------------

def runs(text: str) -> dict:
    return {"runs": [{"text": text}]}


def marker_panel(panel_id: str, title: str, items: list[tuple[int, str]],
                 info_row: bool = False) -> dict:
    """An engagement panel with a timestamp list (macroMarkersListRenderer)."""
    contents = []
    if info_row:
        contents.append({"macroMarkersInfoItemRenderer": {
            "infoText": runs("These chapters are auto-generated")}})
    for start, text in items:
        contents.append({"macroMarkersListItemRenderer": {
            "title": {"simpleText": text},
            "timeDescription": {"simpleText": common.format_duration(start)},
            "onTap": {"watchEndpoint": {"startTimeSeconds": start}},
        }})
    return {"engagementPanelSectionListRenderer": {
        "panelIdentifier": panel_id,
        "header": {"engagementPanelTitleHeaderRenderer": {"title": runs(title)}},
        "content": {"macroMarkersListRenderer": {"contents": contents}},
    }}


def player_bar(key: str, items: list[tuple[int, str]]) -> dict:
    """playerOverlays with chapters marked on the progress bar."""
    chapters = [{"chapterRenderer": {"title": {"simpleText": text},
                                     "timeRangeStartMillis": start * 1000}}
                for start, text in items]
    return {"playerOverlayRenderer": {"decoratedPlayerBarRenderer": {
        "decoratedPlayerBarRenderer": {"playerBar": {"multiMarkersPlayerBarRenderer": {
            "markersMap": [{"key": key, "value": {"chapters": chapters}}]}}}}}}


def structured_description(items: list[dict]) -> dict:
    return {"engagementPanelSectionListRenderer": {
        "panelIdentifier": "engagement-panel-structured-description",
        "content": {"structuredDescriptionContentRenderer": {"items": items}}}}


def comments_panel(count_text: str) -> dict:
    return {"engagementPanelSectionListRenderer": {
        "panelIdentifier": "engagement-panel-comments-section",
        "header": {"engagementPanelTitleHeaderRenderer": {"contextualInfo": runs(count_text)}}}}


def summary_item(*paragraphs: str) -> dict:
    return {"expandableMetadataRenderer": {
        "header": {"collapsedLabel": {"simpleText": "Summary"},
                   "expandedTitle": {"simpleText": "AI-generated video summary"}},
        "expandedContent": {"videoSummaryContentViewModel": {"paragraphs": [
            {"videoSummaryParagraphViewModel": {"text": {"content": p}}} for p in paragraphs]}}}}


INFO_TEXT = "These people are mentioned in the video. Accuracy may vary. Learn more or send feedback"


def people_item(people: list[tuple[str, str]]) -> dict:
    dialog = {"dialogViewModel": {"content": {"basicContentViewModel": {"paragraphs": [{"text": {
        "content": INFO_TEXT,
        "commandRuns": [
            {"startIndex": 60, "length": 10, "onTap": {"innertubeCommand": {
                "urlEndpoint": {"url": "https://support.google.com/youtube/answer/12825599"}}}},
            {"startIndex": 74, "length": 13, "onTap": {"innertubeCommand": {
                "userFeedbackEndpoint": {"hack": True}}}},
        ]}}]}}}}
    return {"videoAttributesSectionViewModel": {
        "headerTitle": "People mentioned",
        "headerSubtitle": f"{len(people)} people",
        "headerInfoButton": {"buttonViewModel": {"onTap": {"innertubeCommand": {
            "showDialogCommand": {"panelLoadingStrategy": {"inlineContent": dialog}}}}}},
        "videoAttributeViewModels": [
            {"videoAttributeViewModel": {"image": {"sources": [{"url": f"https://img.test/p{i}"}]},
                                         "title": name, "subtitle": about}}
            for i, (name, about) in enumerate(people)],
    }}


def podcast_item() -> dict:
    return {"videoDescriptionCourseSectionRenderer": {
        "sectionTitle": runs("Explore the podcast"),
        "mediaLockups": [{"structuredDescriptionPlaylistLockupRenderer": {
            "title": {"simpleText": "Test Podcast"},
            "shortBylineText": {"simpleText": "Test Channel"},
            "videoCountShortText": {"runs": [{"text": "123"}, {"text": " episodes"}]},
            "navigationEndpoint": {"browseEndpoint": {"browseId": "VLPLtest123"}},
            "thumbnail": {"thumbnails": [{"url": "https://img.test/c240", "width": 240},
                                         {"url": "https://img.test/c480", "width": 480}]},
        }}],
        "topicLink": {"topicLinkRenderer": {"title": runs("Podcasts")}},
    }}


def license_contents(text: str, url: str) -> dict:
    return {"twoColumnWatchNextResults": {"results": {"results": {"contents": [
        {"videoPrimaryInfoRenderer": {}},
        {"videoSecondaryInfoRenderer": {"metadataRowContainer": {"metadataRowContainerRenderer": {
            "rows": [{"metadataRowRenderer": {
                "title": runs("License"),
                "contents": [{"runs": [{"text": text, "navigationEndpoint": {
                    "urlEndpoint": {"url": url}}}]}]}}]}}}},
    ]}}}}


def watch_page(initial_data: dict, player_response: dict | None = None) -> str:
    """A minimal watch page as YouTube embeds the data in it."""
    page = "<html><script>var ytInitialData = " + json.dumps(initial_data) + ";</script>"
    if player_response is not None:
        page += ("<script>var ytInitialPlayerResponse = " + json.dumps(player_response)
                 + ";var meta = 1;</script>")
    return page + "</html>"


# Chapters used by several tests
CHAPTERS = [(0, "Intro"), (110, "Second part"), (264, "Third part")]
CHAPTER_DESCRIPTION = ("Some text.\n\nTIMESTAMPS\n0:00 Intro\n1:50 Second part\n"
                       "4:24 Third part\n\nFollow me at 12:00 noon")


# --------------------------------------------------------------------------
# Captions (json3) and a fake yt-dlp for downloads
# --------------------------------------------------------------------------

ORIGINAL_CAPTIONS = {"events": [
    {"tStartMs": 0, "segs": [{"utf8": "Hello"}, {"utf8": " and welcome"}]},
    {"tStartMs": 3000, "aAppend": 1, "segs": [{"utf8": "\n"}]},
    {"tStartMs": 6000, "segs": [{"utf8": "first line\nsecond line"}]},
    {"tStartMs": 120000, "segs": [{"utf8": "[Music]"}]},
]}


def translated_captions(language: str) -> dict:
    return {"events": [
        {"tStartMs": 0, "segs": [{"utf8": f"{language}: hello"}]},
        {"tStartMs": 6000, "segs": [{"utf8": f"{language}: lines"}]},
        {"tStartMs": 120000, "segs": [{"utf8": f"{language}: music"}]},
    ]}


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeHTTPError(Exception):
    def __init__(self, status: int):
        super().__init__(f"HTTP Error {status}")
        self.status = status


class FakeYDL:
    """Stands in for yt_dlp.YoutubeDL.urlopen: captions, translations, pages."""

    def __init__(self, fail_translations: int = 0, empty_translation: bool = False,
                 webpage: str | None = None):
        self.fail_translations = fail_translations
        self.empty_translation = empty_translation
        self.webpage = webpage
        self.urls: list[str] = []

    def urlopen(self, url: str):
        self.urls.append(url)
        if "/watch?" in url and self.webpage is not None:
            return FakeResponse(self.webpage.encode())
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        if "tlang" in query:
            if self.fail_translations:
                self.fail_translations -= 1
                raise FakeHTTPError(429)
            if self.empty_translation:
                return FakeResponse(b"")
            return FakeResponse(json.dumps(translated_captions(query["tlang"][0])).encode())
        return FakeResponse(json.dumps(ORIGINAL_CAPTIONS).encode())


def caption_formats(name: str, url: str = "https://www.youtube.com/api/timedtext?v=X&lang=en") -> list[dict]:
    return [{"ext": "json3", "url": url + "&fmt=json3", "name": name},
            {"ext": "vtt", "url": url + "&fmt=vtt", "name": name}]


@pytest.fixture
def fake_ydl():
    return FakeYDL


# --------------------------------------------------------------------------
# A complete info dict (as yt-dlp returns it, plus yt2html's own keys)
# --------------------------------------------------------------------------

def make_comment(cid, parent, author, text, days_ago, time_text, **extra):
    now = 1_800_000_000
    comment = {"id": cid, "parent": parent, "author": author, "text": text,
               "timestamp": now - days_ago * 86400, "_time_text": time_text,
               "author_thumbnail": f"https://yt3.ggpht.test/{author}=s88-c-k-c0x00ffffff-no-rj",
               "like_count": 0}
    comment.update(extra)
    return comment


def make_comments() -> list[dict]:
    """Comments in yt-dlp's order with comment_sort=new: pinned first, then
    newest to oldest, each followed by its replies (oldest first)."""
    return [
        make_comment("P", "root", "@Channel", "Pinned by the creator", 700, "1 year ago",
                     is_pinned=True, author_is_uploader=True, like_count=1520),
        make_comment("N1", "root", "@newest", "Newest comment", 2, "2 days ago"),
        make_comment("N2", "root", "@middle", "Middle comment", 400, "1 year ago", like_count=12345),
        make_comment("N2r1", "N2", "@reply_a", "@middle first reply", 390, "1 year ago"),
        make_comment("N2r2", "N2", "@Channel", "@reply_a reply by creator", 30, "1 month ago",
                     author_is_uploader=True),
        make_comment("N2r2a", "N2r2", "@reply_b", "nested reply <b>&</b>", 1, "1 day ago (edited)"),
        make_comment("N3", "root", "@oldest", "Oldest comment", 3000, "8 years ago",
                     is_favorited=True, author_thumbnail=None),
    ]


@pytest.fixture
def info() -> dict:
    """A full info dict for rendering tests (no network needed)."""
    return {
        "id": "TESTVIDEO01", "title": 'Test: "video" | part 1 / <2>?',
        "webpage_url": "https://www.youtube.com/watch?v=TESTVIDEO01",
        "uploader": "Channel", "uploader_url": "https://www.youtube.com/@Channel",
        "channel_is_verified": True, "channel_follower_count": 1_230_000,
        "view_count": 23_456_789, "like_count": 345_678, "comment_count": 7,
        "duration": 597, "timestamp": 1_212_060_266, "upload_date": "20080529",
        "thumbnail": "https://i.ytimg.test/vi/TESTVIDEO01/maxresdefault.jpg",
        "description": "Description with https://example.org and 1:23.\n" + CHAPTER_DESCRIPTION,
        "comments": make_comments(),
        common.ARCHIVED_KEY: "2026-11-05",
        common.LIMIT_KEY: None,
        common.YT_COUNT_KEY: "9",
        common.MARKERS_KEY: [
            {"id": "chapters", "title": "Chapters", "source": "description",
             "items": [{"start_time": s, "time_text": common.format_duration(s), "title": t}
                       for s, t in CHAPTERS]},
            {"id": "engagement-panel-macro-markers-problem-walkthroughs",
             "title": "Walkthroughs", "source": None,
             "items": [{"start_time": 21, "time_text": "0:21", "title": "What is a test?"}]},
        ],
        common.EXTRAS_KEY: [],
        common.LICENSE_KEY: None,
        common.TRANSCRIPT_KEY: {
            "language": "en", "name": "English", "kind": "auto",
            "cues": transcripts.parse_json3_captions(ORIGINAL_CAPTIONS),
            "translations": {"pl": {"language": "pl", "name": "Polish",
                                    "cues": transcripts.parse_json3_captions(translated_captions("pl"))}},
        },
    }


@pytest.fixture
def info_file(tmp_path, info):
    """The info dict saved as an .info.json file, as --json add writes it,
    in the folder "pages" the tests make the pages in (data and pages stay
    in one folder)."""
    (tmp_path / "pages").mkdir(exist_ok=True)
    path = tmp_path / "pages" / "test.info.json"
    path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return path


# Info cards, shaped like the data of the reference videos (07.11.2026)
def thumbnails(name: str) -> dict:
    return {"thumbnails": [{"url": f"https://img.test/{name}-112", "width": 112, "height": 64},
                           {"url": f"https://img.test/{name}-224", "width": 224, "height": 128}]}


def video_card(video_id="0KMYAEIXVzA", title="The Largest Rail System In the World") -> dict:
    return {"structuredDescriptionVideoLockupRenderer": {
        "thumbnail": thumbnails(video_id), "title": {"simpleText": title},
        "shortBylineText": {"simpleText": "by RMTransit"},
        "metadataDetails": {"simpleText": "840K views · 4 years ago"},
        "navigationEndpoint": {"watchEndpoint": {"videoId": video_id}},
        "lengthText": {"simpleText": "22:25"}}}


def playlist_card() -> dict:
    return {"structuredDescriptionPlaylistLockupRenderer": {
        "thumbnail": thumbnails("playlist"), "title": {"simpleText": "Level Builder Updates"},
        "shortBylineText": {"simpleText": "by Semag Games"},
        "videoCountShortText": {"simpleText": "6"},
        "navigationEndpoint": {"watchEndpoint": {"videoId": "wQaMf80NiGg",
                                                 "playlistId": "PLCGaK2yqfY2J-3SZSNY6f7b2_PWbuIXHa"}}}}


def channel_card() -> dict:
    return {"structuredDescriptionChannelLockupRenderer": {
        "thumbnail": thumbnails("channel"), "title": {"simpleText": "Nonstop Eurotrip"},
        "subscriberCountText": {"simpleText": "165K subscribers"},
        "navigationEndpoint": {"browseEndpoint": {"browseId": "UCBqWe9KKYUavknEaaZLk7cQ"}}}}


def link_card(title="NordPass", subtitle="Password manager") -> dict:
    return {"mediaLockupRenderer": {
        "title": {"simpleText": title}, "subtitle": {"simpleText": subtitle},
        "thumbnailDetails": thumbnails("link"),
        "endpoint": {"urlEndpoint": {"url": "https://www.youtube.com/redirect?event=infocard"
                                            "&redir_token=TOKEN", "target": "TARGET_NEW_WINDOW"}}}}


def infocards_item(*contents: dict) -> dict:
    return {"videoDescriptionInfocardsSectionRenderer": {
        "sectionTitle": {"simpleText": "RMTransit"},
        "infocards": [{"compactInfocardRenderer": {"content": c}} for c in contents]}}


def cards_collection(*cues: tuple[int, str]) -> dict:
    return {"cardCollectionRenderer": {
        "headerText": {"simpleText": "More from RMTransit"},
        "cards": [{"cardRenderer": {
            "teaser": {"simpleCardTeaserRenderer": {"message": {"simpleText": message}}},
            "cueRanges": [{"startCardActiveMs": str(ms), "endCardActiveMs": "0",
                           "teaserDurationMs": "6000"}]}} for ms, message in cues]}}


# --------------------------------------------------------------------------
# Saved data and a faked YouTube for --json add and --json refresh
# (test_update.py, test_unavailable.py)
# --------------------------------------------------------------------------

@pytest.fixture
def saved(tmp_path, info):
    """Saved data in the output folder (as --json add leaves them), with a
    refused Polish translation and German that YouTube does not offer."""
    info[common.CAPTION_KEY] = {"language": "en", "kind": "asr"}
    info[common.TRANSLATIONS_KEY] = {"pl": "Polish", "fr": "French"}
    transcript = info[common.TRANSCRIPT_KEY]
    french = {"language": "fr", "name": "French", "cues": transcript["cues"]}
    transcript["translations"] = {"fr": french}      # already there: kept, not asked for
    info[common.NOT_SAVED_KEY] = {
        "transcript pl": {"reason": "YouTube refused to send it (HTTP 429 Too Many Requests)",
                          "date": "2026-11-05", "again": True},
        "transcript de": {"reason": "YouTube offers no translation of this transcript into 'de'",
                          "date": "2026-11-05", "again": False}}
    folder = tmp_path / "out"
    folder.mkdir()
    path = folder / "Title [TESTVIDEO01].info.json"
    path.write_text(json.dumps(info), encoding="utf-8")
    return path


@pytest.fixture
def youtube(monkeypatch):
    """Fresh player data (yt-dlp faked) and the caption requests; a full
    download (fetch_info) is not expected unless a test allows it."""
    seen = {"extracted": 0, "fail_translations": 0}

    class FakeYoutubeDL(FakeYDL):
        def __init__(self, opts):
            super().__init__(fail_translations=seen["fail_translations"])
            seen["opts"] = opts
            seen["ydl"] = self

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download):
            seen["extracted"] += 1
            assert (url == "https://www.youtube.com/watch?v=TESTVIDEO01" and not download
                    and not seen["opts"].get("getcomments"))
            return {"id": "TESTVIDEO01",
                    "automatic_captions": {"en-orig": caption_formats("English (Original)")}}

        def sanitize_info(self, info):
            return info

    real = cli.yt_dlp.YoutubeDL      # still names the page (output_path)
    monkeypatch.setattr(cli.yt_dlp, "YoutubeDL",
                        lambda opts: FakeYoutubeDL(opts) if "skip_download" in opts else real(opts))
    monkeypatch.setattr(cli, "fetch_info", lambda s, a: pytest.fail("no full download"))
    return seen


@pytest.fixture
def refreshed(saved, youtube, monkeypatch, info):
    """Fresh data for --json refresh: N2r2a deleted, a new comment, N1 edited,
    more views."""
    asked = []

    def fetch_info(source, args):
        asked.append((source, args.transcript))
        fresh = json.loads(json.dumps(info))
        fresh["comments"] = [c for c in fresh["comments"] if c["id"] != "N2r2a"]
        fresh["comments"].insert(1, {**fresh["comments"][1], "id": "NEW", "text": "Fresh one"})
        next(c for c in fresh["comments"] if c["id"] == "N1")["text"] = "Edited"
        fresh["comment_count"] = len(fresh["comments"])
        fresh["view_count"] = 30_000_000
        fresh[common.YT_COUNT_KEY] = "10"
        fresh[common.ARCHIVED_KEY] = dt.date.today().isoformat()
        fresh["automatic_captions"] = {"en-orig": caption_formats("English (Original)")}
        if args.no_comments:
            del fresh["comments"]
        return fresh

    monkeypatch.setattr(cli, "fetch_info", fetch_info)
    return asked
