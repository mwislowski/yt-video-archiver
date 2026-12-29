"""Description extras (summary, People mentioned, podcast), license, comment
count, facts, themes and the channel avatar."""

import base64
import datetime as dt
import re
import json
from pathlib import Path

import pytest

import yt2html
from conftest import (comments_panel, license_contents, people_item, podcast_item,
                      structured_description, summary_item, watch_page)

DAY = dt.date(2026, 11, 5)


def extras(*items):
    return yt2html.parse_description_extras({"engagementPanels": [structured_description(
        [{"expandableVideoDescriptionBodyRenderer": {}}, *items,
         {"videoDescriptionTranscriptSectionRenderer": {}}])]})


def test_summary():
    result = extras(summary_item("First paragraph.", "Second one."))
    assert result == [{"type": "video_summary", "title": "AI-generated video summary",
                       "paragraphs": ["First paragraph.", "Second one."]}]


def test_people_mentioned():
    people = extras(people_item([("Person One", ""), ("Person Two", "Example description")]))[0]
    assert people["type"] == "people" and people["subtitle"] == "2 people"
    assert people["people"][1] == {"name": "Person Two", "description": "Example description",
                                   "image": "https://img.test/p1"}
    # only the web link is kept, "send feedback" stays text
    assert people["info"]["links"] == [{"start": 60, "length": 10,
                                        "url": "https://support.google.com/youtube/answer/12825599"}]
    html = yt2html.render_attributed(people["info"])
    assert '>Learn more</a> or send feedback' in html


def test_relative_and_scheme_less_links_become_addresses():
    """Links of YouTube's attributed texts as full addresses (review B15:
    "/t/terms" stayed relative, a file:// link on the saved page)."""
    node = {"content": "Terms and more",
            "commandRuns": [{"startIndex": 0, "length": 5, "onTap": {"innertubeCommand": {
                                "urlEndpoint": {"url": "/t/terms"}}}},
                            {"startIndex": 10, "length": 4, "onTap": {"innertubeCommand": {
                                "urlEndpoint": {"url": "//example.com/more"}}}}]}
    assert [link["url"] for link in yt2html.attributed_text(node)["links"]] == [
        "https://www.youtube.com/t/terms", "https://example.com/more"]


def test_an_image_address_without_its_scheme(monkeypatch):
    """"//yt3.ggpht.com/…" gets https: (review C2: the video FAILED); an
    address urllib cannot open is no image, not an error."""
    from conftest import REAL_FETCH_IMAGE
    asked = []

    class Response:
        headers = type("H", (), {"get_content_type": lambda self: "image/png"})()
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"\x89PNGdata"

    def urlopen(request, timeout):
        asked.append(request.full_url)
        return Response()

    monkeypatch.setattr(yt2html.urllib.request, "urlopen", urlopen)
    assert REAL_FETCH_IMAGE("//yt3.ggpht.com/a").startswith("data:image/png;base64,")
    assert asked == ["https://yt3.ggpht.com/a"]
    assert REAL_FETCH_IMAGE("yt3.ggpht.com/a") is None and len(asked) == 1


def test_podcast():
    podcast = extras(podcast_item())[0]
    assert podcast["title"] == "Explore the podcast"
    assert podcast["items"][0] == {"title": "Test Podcast",
                                   "url": "https://www.youtube.com/playlist?list=PLtest123",
                                   "byline": "Test Channel", "count": "123 episodes",
                                   "image": "https://img.test/c240"}


# Z8lf5oWKfj0 (23.11.2026): YouTube's newer podcast card, as the page saved in
# the user's browser has it (tracking fields left out)
PODCAST_CARD = json.loads((Path(__file__).parent / "data" / "podcast_card.json")
                          .read_text(encoding="utf-8"))


def test_podcast_card():
    podcast = extras(PODCAST_CARD)
    assert podcast == [{"type": "playlists", "title": "Podcast", "items": [{
        "title": "The AI Automation Society Podcast",
        "url": "https://www.youtube.com/playlist?list=PLvQWpZ46MVvhlLM0uLWEGNk4x2Gq_rfxD",
        "byline": None, "count": "8 episodes",
        # the smallest cover at least 240 px wide (they are square: 240, 480, 720)
        "image": PODCAST_CARD["itemSectionRenderer"]["contents"][0]["cardViewModel"]
                 ["background"]["heroCardBackgroundViewModel"]["image"]["sources"][0]["url"]}]}]


def card(**changes):
    """The podcast card with parts changed: a key path joined by dots, the new value."""
    item = json.loads(json.dumps(PODCAST_CARD))
    for path, value in changes.items():
        node = item["itemSectionRenderer"]["contents"][0]
        *parents, last = path.split(".")
        for key in parents:
            node = node[int(key)] if key.isdigit() else node[key]
        node[last] = value
    return item


ROWS = ("cardViewModel.bodyContent.heroCardBodyViewModel.bodyContent.linearLayoutViewModel"
        ".items.0.contentMetadataViewModel.metadataRows")


def test_podcast_card_with_parts_missing():
    def first(**changes):
        result = extras(card(**changes))
        return result[0] if result else None
    # no badge, no link, no count, no cover: what there is
    podcast = first(**{"cardViewModel.bodyContent.heroCardBodyViewModel.topContent": {},
                       "cardViewModel.rendererContext": {},
                       ROWS: [{"metadataParts": [{"text": {"content": "Only a title"}}]}],
                       "cardViewModel.background": {}})
    assert podcast == {"type": "playlists", "title": "Podcast", "items": [{
        "title": "Only a title", "url": None, "byline": None, "count": None, "image": None}]}
    # parts of one row
    podcast = first(**{ROWS: [{"metadataParts": [{"text": {"content": "Title"}}]},
                              {"metadataParts": [{"text": {"content": "8 episodes"}},
                                                 {"text": {"content": "Updated today"}}]}]})
    assert podcast["items"][0]["count"] == "8 episodes · Updated today"
    # a playlist id without "VL" is taken as it is
    podcast = first(**{"cardViewModel.rendererContext.commandContext.onTap.innertubeCommand"
                       ".browseEndpoint.browseId": "PLbare"})
    assert podcast["items"][0]["url"] == "https://www.youtube.com/playlist?list=PLbare"
    # no title: nothing to show
    assert first(**{ROWS: []}) is None
    assert first(**{ROWS: [{"metadataParts": []}]}) is None
    # another card, or an item section of something else ("Video details")
    assert first(**{"cardViewModel.accessibilityId": "something_else"}) is None
    assert extras({"itemSectionRenderer": {"contents": [{"linearLayoutViewModel": {}}]}}) == []
    # the card after another card in the same section
    item = json.loads(json.dumps(PODCAST_CARD))
    item["itemSectionRenderer"]["contents"].insert(0, {"cardViewModel": {"accessibilityId": "x"}})
    assert extras(item)[0]["items"][0]["count"] == "8 episodes"


def test_podcast_card_on_the_page(info):
    info[yt2html.EXTRAS_KEY] = extras(summary_item("S"), PODCAST_CARD)
    html = yt2html.render_page(info, None, {}, DAY)
    section = re.search(r'<section class="desc-extra playlists">.*?</section>', html).group(0)
    assert section.startswith('<section class="desc-extra playlists"><h2>Podcast</h2>')
    assert "The AI Automation Society Podcast</a></div><div class=\"meta\">8 episodes</div>" in section
    assert section.count('class="meta"') == 1        # no author line


def test_extras_keep_youtube_order():
    result = extras(summary_item("S"), people_item([("A", "")]), podcast_item())
    assert [e["type"] for e in result] == ["video_summary", "people", "playlists"]


def test_page_order_of_sections(info):
    info[yt2html.EXTRAS_KEY] = extras(summary_item("S"), people_item([("A", "")]), podcast_item())
    info[yt2html.LICENSE_KEY] = {"title": "License", "runs": [{"text": "CC BY", "url": "https://x.test"}]}
    html = yt2html.render_page(info, None, {}, DAY)
    order = ["AI-generated video summary", "<h2>Chapters", "<h2>Walkthroughs", "People mentioned",
             "Explore the podcast", "<h2>Transcript", "<h2>License", "<h2>Comments"]
    positions = [html.index(marker) for marker in order]
    assert positions == sorted(positions)


def test_people_photo_placeholder_and_full_description(info):
    info[yt2html.EXTRAS_KEY] = extras(people_item([("Person Two", "A rather long description")]))
    html = yt2html.render_page(info, None, {}, DAY, extra_images={})
    assert 'class="photo img-placeholder"' in html
    assert '<div class="about">A rather long description</div>' in html


def test_license():
    data = {"contents": license_contents("Creative Commons Attribution license (reuse allowed)",
                                         "https://www.youtube.com/t/creative_commons")}
    assert yt2html.parse_license(data) == {"title": "License", "runs": [
        {"text": "Creative Commons Attribution license (reuse allowed)",
         "url": "https://www.youtube.com/t/creative_commons"}]}
    assert yt2html.parse_license({}) is None


def test_license_falls_back_to_yt_dlp_text():
    assert yt2html.license_of({"license": "CC"})["runs"] == [{"text": "CC", "url": None}]


def test_license_falls_back_when_the_video_page_could_not_be_read():
    info = {"license": "CC", **dict.fromkeys(yt2html.PAGE_KEYS),
            yt2html.NOT_SAVED_KEY: {"watch page": {"reason": "could not be read", "again": False}}}
    assert yt2html.license_of(info)["runs"] == [{"text": "CC", "url": None}]
    del info[yt2html.NOT_SAVED_KEY]
    info[yt2html.EXTRAS_KEY] = []  # read: no license row
    assert yt2html.license_of(info) is None
    page_read = {yt2html.LICENSE_KEY: None, yt2html.EXTRAS_KEY: [], "license": "CC"}
    assert yt2html.license_of(page_read) is None


def test_redirect_links_are_unwrapped():
    url = "https://www.youtube.com/redirect?event=x&q=https%3A%2F%2Fcreativecommons.org%2F"
    assert yt2html.unwrap_redirect(url) == "https://creativecommons.org/"


def comment_section(*contents):
    return {"contents": {"twoColumnWatchNextResults": {"results": {"results": {"contents": [
        {"videoPrimaryInfoRenderer": {}},
        {"itemSectionRenderer": {"sectionIdentifier": "other", "contents": [
            {"messageRenderer": {"text": {"runs": [{"text": "Not this"}]}}}]}},
        {"itemSectionRenderer": {"sectionIdentifier": "comment-item-section",
                                 "contents": list(contents)}}]}}}}}


def test_comments_message_from_page():
    # as on okT1dSP6gQQ (13.11.2026): the message and a "Learn more" link
    message = {"messageRenderer": {"text": {"runs": [
        {"text": "Comments are turned off. "},
        {"text": "Learn more", "navigationEndpoint": {"urlEndpoint": {
            "url": "https://support.google.com/youtube/answer/9706180?hl=en"}}}]}}}
    assert yt2html.parse_comments_message(comment_section(message)) == "Comments are turned off."
    # comments (a continuation) in the section, or no section: no message
    assert yt2html.parse_comments_message(comment_section({"continuationItemRenderer": {}})) is None
    assert yt2html.parse_comments_message(comment_section({"messageRenderer": {}})) is None
    assert yt2html.parse_comments_message({}) is None


def test_comment_count_from_page():
    assert yt2html.parse_comment_count({"engagementPanels": [comments_panel("116")]}) == "116"
    assert yt2html.youtube_comment_count({yt2html.YT_COUNT_KEY: "1,234"}) == ("1 234", 1234)
    assert yt2html.youtube_comment_count({yt2html.YT_COUNT_KEY: "1.2K"}) == ("1.2K", 1200)


CHANNEL_BY_ID = "https://www.youtube.com/channel/UCw3L8lysSdQpNaeGLBqnr5A"


def test_the_channel_link_is_by_id_not_by_handle(info):
    """A handle can change and pass to another channel; the id stays."""
    info["channel_url"] = CHANNEL_BY_ID
    def name(page):
        return re.search(r'<div class="name">(.*?)</div>', page).group(1)
    assert name(yt2html.render_page(info, None, {}, DAY)).startswith(
        f'<a href="{CHANNEL_BY_ID}" target="_blank" rel="noopener noreferrer">Channel</a>')
    del info["channel_url"]                     # only the handle known: still a link
    assert name(yt2html.render_page(info, None, {}, DAY)).startswith(
        '<a href="https://www.youtube.com/@Channel" target="_blank" '
        'rel="noopener noreferrer">Channel</a>')


# The like count as YouTube's player data give it (seen 20.11.2026): "0" on a
# video nobody liked yet (vNCutsX1MgQ, allowRatings true); no field at all
# when the author hides the count (KmcZktECUYQ, allowRatings false).
def player_likes(count=None, allow_ratings=True):
    renderer = {"title": {"simpleText": "Title"}, "viewCount": "4"}
    if count is not None:
        renderer["likeCount"] = count
    return {"videoDetails": {"videoId": "x", "allowRatings": allow_ratings},
            "microformat": {"playerMicroformatRenderer": renderer}}


@pytest.mark.parametrize("count, expected", [
    ("0", 0), ("1234", 1234), (None, None), ("1.2K", None), ("", None), (5, None)])
def test_like_count_from_the_player_data(count, expected):
    assert yt2html.like_count(player_likes(count)) == expected
    assert yt2html.like_count({}) is None
    assert yt2html.like_count({"microformat": {}}) is None


def likes_tile(info):
    return re.search(r'<div class="value">([^<]*)</div><div class="label">Likes',
                     yt2html.render_page(info, None, {}, DAY)).group(1)


def test_zero_likes_shown_as_zero_and_hidden_ones_as_a_dash(info, fake_ydl):
    # yt-dlp gives None in both cases; the watch page tells them apart
    info["like_count"] = None
    yt2html.add_watch_page_data(fake_ydl(webpage=watch_page({}, player_likes("0"))), info)
    assert info["like_count"] == 0 and likes_tile(info) == "0"
    info["like_count"] = None
    yt2html.add_watch_page_data(
        fake_ydl(webpage=watch_page({}, player_likes(None, allow_ratings=False))), info)
    assert info["like_count"] is None and likes_tile(info) == "—"


def test_like_count_of_yt_dlp_wins_and_is_kept_without_the_page(info, fake_ydl):
    info["like_count"] = 7
    yt2html.add_watch_page_data(fake_ydl(webpage=watch_page({}, player_likes("9"))), info)
    assert info["like_count"] == 7
    info["like_count"] = None
    yt2html.add_watch_page_data(fake_ydl(webpage=watch_page({})), info)   # no player data
    assert info["like_count"] is None


def test_facts_and_snapshot(info):
    html = yt2html.render_page(info, None, {}, DAY)
    assert '<div class="fact extra"><div class="value">05.11.2026</div><div class="label">Snapshot' in html
    assert '<div class="value">9</div><div class="label">Comments' in html
    hidden = yt2html.render_page(info, None, {}, DAY, show_snapshot=False)
    assert 'class="label">Snapshot' not in hidden
    assert f"Snapshot 05.11.2026 · made with yt2html {yt2html.__version__}<" in hidden   # the date stays at the bottom


def test_themes(info):
    auto = yt2html.render_page(info, None, {}, DAY)
    assert '<meta name="color-scheme" content="dark light">' in auto
    assert "@media (prefers-color-scheme: light)" in auto
    light = yt2html.render_page(info, None, {}, DAY, theme="light")
    assert "@media (prefers-color-scheme: light)" not in light and "--bg:#ffffff" in light
    dark = yt2html.render_page(info, None, {}, DAY, theme="dark")
    assert "--bg:#ffffff" not in dark


def test_both_themes_set_the_same_colour_variables():
    # A variable missing from one theme (or misspelled there) keeps the other theme's colour.
    import re
    names = lambda css: set(re.findall(r"(--[\w-]+):", css))
    dark = names(yt2html.CSS.split("}", 1)[0]) - {"--player-w"}
    assert names(yt2html.LIGHT_VARIABLES) == dark - {"--on-accent"}
    assert {"--planned"} <= dark


def test_no_fixed_colours_outside_the_variables():
    # New styles must use CSS variables, or they break one of the themes.
    allowed = {"#0f0f0f", "#f1f1f1", "#aaaaaa", "#272727", "#3f3f3f", "#3ea6ff", "#3a3a3a",
               "#000", "#ff4e45", "#fff", "#0e8f85", "#3cc8b4",
               "#9cc3e8", "#ffd54a", "#6d5bd0",   # --planned, --chosen, --audio
               "#b4b4b4", "#2b2b2b",             # --tag-bg, --tag-fg
               "#3f2a2a", "#c09a9a",             # --warn-bg, --warn-fg
               "#c97a7a"}                        # --age
    import re
    assert set(re.findall(r"#[0-9a-fA-F]{3,6}\b", yt2html.CSS)) <= allowed


# Local video player ----------------------------------------------------------

def test_player_tile_panel_and_script(info):
    html = yt2html.render_page(info, None, {}, dt.date(2026, 11, 6))
    facts = html.split('<div class="facts">', 1)[1]
    assert facts.startswith('<button class="fact play" type="button"><div class="value">▶ Play'
                            '</div><div class="label">Player</div></button>')
    assert html.count('<aside class="player"') == 1
    assert 'data-extensions="mp4 webm m4v mkv"' in html
    assert [b.split('"')[0] for b in html.split('data-speed="')[1:]] == \
        ["0.25", "0.5", "0.75", "1", "1.25", "1.5", "1.75", "2"]
    assert html.count("<script>") == 1 and yt2html.PLAYER_JS in html


def test_player_knows_the_original_video_name(info):
    names = yt2html.video_names(info)
    assert names == [yt2html.output_path(info, Path(".")).stem]
    assert names[0].endswith("[TESTVIDEO01]")
    html = yt2html.render_page(info, None, {}, dt.date(2026, 11, 6))
    assert yt2html.esc(json.dumps(names, ensure_ascii=False)) in html


def test_videos_with_the_id_are_found_when_the_page_is_built(capsys, info, tmp_path):
    out = tmp_path / "pages"
    out.mkdir()
    (out / "042 renamed [TESTVIDEO01].MP4").write_text("x")
    (out / "Other [TESTVIDEO02].mp4").write_text("x")
    (out / "Notes [TESTVIDEO01].txt").write_text("x")
    saved = out / "x.info.json"
    saved.write_text(json.dumps(info), encoding="utf-8")
    yt2html.main(["--json", "use", str(saved), "-o", str(out)])
    html = next(out.glob("*.html")).read_text("utf-8")
    assert 'data-files="[&quot;042 renamed [TESTVIDEO01].MP4&quot;]"' in html
    # the page tries them first, then its own name and yt-dlp's name with every extension
    assert "var candidates = JSON.parse(panel.dataset.files || '[]').map(encodeURIComponent);" \
        in yt2html.PLAYER_JS
    (out / "Second [TESTVIDEO01].webm").write_text("x")
    assert yt2html.video_files_for(info, out) == ["042 renamed [TESTVIDEO01].MP4",
                                                  "Second [TESTVIDEO01].webm"]
    assert "Note: several videos for [TESTVIDEO01]" in capsys.readouterr().out


def test_player_tile_label_gets_the_quality_and_the_language(info):
    """The tile says "Player" until the script knows the file's size; then
    YouTube's quality name and the language of the audio in the video."""
    info["formats"] = [
        {"format_id": "137", "vcodec": "avc1.640028", "acodec": "none", "width": 1920,
         "height": 804, "format_note": "1080p", "filesize": 9},
        {"format_id": "136", "vcodec": "avc1.4d401f", "acodec": "none", "width": 1280,
         "height": 536, "filesize": 5},
        {"format_id": "140", "vcodec": "none", "acodec": "mp4a.40.2", "language": "en-US",
         "language_preference": 10, "filesize": 3}]
    html = yt2html.render_page(info, None, {}, dt.date(2026, 11, 6))
    assert ('data-qualities="{&quot;1920x804&quot;: &quot;1080p&quot;, '
            '&quot;1280x536&quot;: &quot;720p&quot;}" data-language="en-US"') in html
    info["formats"][2]["language"] = None   # no language in the data: the tile names none
    assert 'data-language=""' in yt2html.render_page(info, None, {}, dt.date(2026, 11, 6))
    del info["formats"]
    assert 'data-qualities="{}" data-language=""' in yt2html.render_page(info, None, {},
                                                                        dt.date(2026, 11, 6))
    js = yt2html.PLAYER_JS
    # the full code only if "1080p · CODE" fits, else the language alone; the
    # same size rule as quality_from_size()
    assert "tileLabel.textContent = '1080p · ' + code;" in js
    assert "if (tileLabel.scrollWidth > tileLabel.clientWidth) code = code.split('-')[0];" in js
    assert "Math.max(Math.min(w, h), Math.max(w, h) * 9 / 16)" in js
    assert f"var LADDER = {list(yt2html.QUALITY_LADDER)};" in js
    assert "if (video.videoWidth) labelTile();" in js
    # the label never widens the tile; what does not fit is cut off
    assert ".fact.play .label{opacity:.85}" in yt2html.CSS     # the rule of every tile:
    assert ".fact .value,.fact .label{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}" \
        in yt2html.CSS and "width:120px;height:60px;flex:none}" in yt2html.CSS


def test_player_is_hidden_until_a_video_is_found():
    # The tile and the panel show only after the script adds these classes.
    assert ".fact.play{display:none;" in yt2html.CSS
    assert ".has-video .fact.play{display:block}" in yt2html.CSS
    assert ".player{display:none}" in yt2html.CSS
    assert ".player-open .page > .thumbnail{display:none}" in yt2html.CSS


def test_every_timestamp_can_play_the_local_copy(info):
    info["comments"][0]["text"] = "Best part at 1:23"
    info["description"] = "Starts at 0:42 sharp."
    html = yt2html.render_page(info, None, {}, dt.date(2026, 11, 6),
                               transcript_spec=[("timed", None), ("dual", "pl")])
    import re
    links = re.findall(r'<a class="t" data-t="(\d+)" href="([^"]+)"', html)
    times = {int(t) for t, _ in links}
    assert {42, 83, 21} <= times                           # description, comment, walkthrough
    assert all(href.endswith(f"&amp;t={t}s") for t, href in links)
    # every link to a moment of the video is a player timestamp
    assert html.count("watch?v=TESTVIDEO01&amp;t=") == len(links)


def test_transcript_cues_carry_their_start(info):
    html = yt2html.render_page(info, None, {}, dt.date(2026, 11, 6),
                               transcript_spec=[("timed", None), ("plain", None),
                                                ("dual", "pl")])
    assert '<div class="cue" data-c="0"><span class="time">' in html
    assert '<div class="bi-row" data-c="0"><span class="time">' in html
    assert '<p><span data-c="0">' in html
    assert yt2html.cue_start({"start": 12.3456}) == "12.35"
    assert yt2html.cue_start({"start": 4.0}) == "4"


def test_player_has_follow_chapters_and_the_lines_under_the_video(info):
    html = yt2html.render_page(info, None, {}, dt.date(2026, 11, 6))
    assert 'data-do="follow"' in html and 'data-do="chapters"' in html
    assert 'data-do="unfollow"' not in html
    assert ('<div class="now-playing" title="Show in the transcript"><div class="chapter"></div>'
            '<div class="line prev2"></div><div class="line prev"></div><div class="line current"></div>'
            '<div class="line translation"></div><div class="line next"></div>'
            '<div class="line next2"></div></div>') in html


def test_player_buttons_repeat_and_no_pop_out(info):
    html = yt2html.render_page(info, None, {}, dt.date(2026, 11, 6))
    row = html[html.index('<div class="buttons">'):html.index('<div class="buttons speed">')]
    assert re.findall(r'data-do="(\w+)"', row) == ["start", "back", "repeat", "toggle", "next",
                                                    "forward", "end"]
    assert ">↺</button>" in row and "(Shift+S)" in row and 'aria-label="Repeat sentence"' in row
    assert ">↻</button>" in row and "(Shift+D)" in row and 'aria-label="Next sentence"' in row
    assert 'data-do="pip"' not in html and "requestPictureInPicture" not in yt2html.PLAYER_JS
    # the browser's own picture-in-picture still switches the page's layout
    assert "enterpictureinpicture" in yt2html.PLAYER_JS


def player_function(name):
    """A function of the page's player, as its source text (they end with
    "  }" on a line of its own), to run in the browser on its own."""
    js = yt2html.PLAYER_JS
    start = js.index(f"  function {name}(")
    return js[start:js.index("\n  }\n", start) + 4]


@pytest.mark.browser
def test_repeat_goes_to_the_current_sentence_and_at_once_to_the_previous(chromium):
    """↺ (the user, 29.11.2026): the start of the current sentence; in its
    first half second (of the listener's time, whatever the speed: the user,
    29.12.2026) the previous one, so clicks in a row go back one by one;
    more than 20 s back or before the first sentence: 5 s back."""
    times = [10, 13, 17, 50]
    cases = [(15.5, 1, 13),     # in the middle of a sentence: its start
             (13.0, 1, 10),     # just after a jump to its start: the previous one
             (12.97, 1, 10),    # the jump landed a little early
             (13.4, 1, 10),     # in its first half second
             (13.5, 1, 13),     # half a second in: the current one again
             (13.9, 1, 13),     # (until 29.12.2026 still the previous one)
             (13.9, 2, 10),     # at 2x speed 0.9 s of the video is 0.45 s of listening
             (13.3, 0.5, 13),   # at 0.5x 0.3 s of the video is 0.6 s
             (10.4, 1, 10),     # the first sentence: its start, there is no previous
             (30.0, 1, 17),     # 13 s since the sentence began (a pause after it): its start
             (37.0, 1, 17),     # exactly 20 s since it began: still its start
             (40.0, 1, 35),     # 23 s since it began: 5 s back
             (50.2, 1, 45.2),   # just after a long pause: the previous one is too far, 5 s back
             (5.0, 1, 0)]       # before the first sentence: 5 s back
    page = chromium.new_page()
    try:
        got = page.evaluate("(cases) => {" + player_function("indexAt") + player_function("repeatTarget")
                            + f"return cases.map(c => repeatTarget({times}, c[0], c[1])); }}", cases)
    finally:
        page.close()
    assert got == [target for _, _, target in cases]
    assert ("repeat: function () {\n      var t = video.currentTime;\n"
            "      jump(source ? repeatTarget(source.times, t, video.playbackRate) : t - 5);"
            ) in yt2html.PLAYER_JS


@pytest.mark.browser
def test_next_goes_to_the_next_sentence_however_far(chromium):
    """↻ (the user, 29.12.2026): the start of the sentence after the current
    one, however far; before the first, the first; after the last 5 s on."""
    times = [10, 13, 17, 50]
    cases = [(11.0, 13),     # in a sentence: the next one
             (12.97, 17),    # landed a little early on a sentence: the one after it
             (13.0, 17),     # at a sentence's start: the next one
             (20.0, 50),     # a long pause after it: on to the next words
             (3.0, 10),      # before the first: the first
             (55.0, 60)]     # after the last: 5 s forward
    page = chromium.new_page()
    try:
        got = page.evaluate("(cases) => {" + player_function("indexAt") + player_function("nextTarget")
                            + f"return cases.map(c => nextTarget({times}, c[0])); }}", cases)
    finally:
        page.close()
    assert got == [target for _, target in cases]
    assert ("next: function () {\n      var t = video.currentTime;\n"
            "      jump(source ? nextTarget(source.times, t) : t + 5);") in yt2html.PLAYER_JS


def test_keys_of_the_player():
    js = yt2html.PLAYER_JS
    for key, action in (("' '", "['toggle']"), ("'ArrowLeft'", "['back']"),
                        ("'ArrowRight'", "['forward']"), ("'Shift+ArrowLeft'", "['back', SHORT_STEP]"),
                        ("'Shift+ArrowRight'", "['forward', SHORT_STEP]"), ("'Shift+S'", "['repeat']"), ("'Shift+D'", "['next']"),
                        ("'Ctrl+ArrowLeft'", "['start']"), ("'Ctrl+ArrowRight'", "['end']")):
        assert f"{key}: {action}" in js
    assert "var SHORT_STEP = 3;" in js


def test_follow_cycles_through_the_transcripts_and_then_off():
    js = yt2html.PLAYER_JS
    assert "else if (follow + 1 < lists.length) setFollow(follow + 1);" in js
    assert "else { setFollow(-1); lastFollow = 0; }" in js


def test_css_has_only_printable_characters():
    # A backslash escape in the Python string (e.g. "\2013") once put a control
    # character and a "3" on the page instead of the intended mark.
    for css in (yt2html.CSS, yt2html.LIGHT_VARIABLES):
        assert all(ch.isprintable() or ch in "\n\t" for ch in css)
        assert "\\" not in css


def test_speaker_mark_is_a_grey_bubble():
    assert ".transcript .speaker{color:var(--muted)}" in yt2html.CSS
    rule = yt2html.CSS.split(".transcript .cue .speaker::before", 1)[1].split("}", 1)[0]
    assert 'content:""' in rule and "background:currentColor" in rule and "mask:url(" in rule


def test_subtitles_cycle_and_language_buttons(info):
    html = yt2html.render_page(info, None, {}, dt.date(2026, 11, 6))
    assert ('data-do="subtitles" aria-pressed="false" title="Show the current sentence under the '
            'video; again: with one line before and after, with two, off">Subtitles'
            '<span class="dots"></span></button><span class="langs"></span></div>') in html
    js = yt2html.PLAYER_JS
    assert "subtitles: function () { setSubtitles((subtitles + 1) % 4); }" in js
    assert "['', '<i></i>', '<i class=\"full\"></i>', '<i class=\"full\"></i><i class=\"full\"></i>'][mode]" in js
    # the dots are drawn in CSS: hollow and filled ones have the same size
    assert ".player .dots i{width:6px;height:6px;border-radius:50%;border:1.5px solid currentColor;" in yt2html.CSS
    assert ".player .dots i.full{background:currentColor}" in yt2html.CSS
    assert "bilinguals.map(function (group, i)" in js           # one language button per language
    assert "box.hidden = true;" in js                           # nothing under the video at first
    assert ".player .now-playing .line{color:var(--muted);font-size:18px;" in yt2html.CSS
    # the translation stands out from the original lines, faintly, only through the variables
    assert "color:color-mix(in srgb,var(--accent-text) 30%,var(--muted))" in yt2html.CSS


def test_chapters_toggle_keeps_its_line_and_buttons_only_when_useful():
    js = yt2html.PLAYER_JS
    assert "boxPart.chapter.classList.toggle('off', !showChapters);" in js
    assert ".player .now-playing .chapter.off{visibility:hidden}" in yt2html.CSS  # reserved line
    chapter = yt2html.CSS.split(".player .now-playing .chapter{", 1)[1].split("}", 1)[0]
    assert "color:var(--accent-text)" in chapter and "opacity:.75" in chapter
    assert "white-space:nowrap" in chapter and "text-overflow:ellipsis" in chapter
    rule = yt2html.CSS.split(".player .now-playing{", 1)[1].split("}", 1)[0]
    assert "border" not in rule
    assert "if (!lists.length) { followButton.remove(); subtitlesButton.remove(); langs.remove(); }" in js
    assert "if (!chapters.length) chaptersButton.remove();" in js
    assert "subtitlesButton.textContent = 'Chapters'" not in js   # the old label trick is gone
    # each button its own lines: Chapters alone shows no sentence
    assert "boxPart.current.textContent = subtitles ? cue(i) : '';" in js


# Channel avatar: from the owner row under the video, else from an uploader's comment

def owner_data(*urls: str) -> dict:
    sizes = [48, 88, 176]
    return {"contents": {"twoColumnWatchNextResults": {"results": {"results": {"contents": [
        {"videoPrimaryInfoRenderer": {}},
        {"videoSecondaryInfoRenderer": {"owner": {"videoOwnerRenderer": {
            "title": {"runs": [{"text": "Channel"}]},
            "thumbnail": {"thumbnails": [{"url": u, "width": w, "height": w}
                                         for u, w in zip(urls, sizes)]}}}}},
    ]}}}}}


def test_channel_avatar_is_read_from_the_owner_row():
    data = owner_data("https://yt3.ggpht.test/a=s48", "https://yt3.ggpht.test/a=s88",
                      "https://yt3.ggpht.test/a=s176")
    assert yt2html.parse_channel_avatar(data) == "https://yt3.ggpht.test/a=s176"  # largest
    assert yt2html.parse_channel_avatar(owner_data("//yt3.ggpht.test/b=s48")) == \
        "https://yt3.ggpht.test/b=s48"
    assert yt2html.parse_channel_avatar(owner_data()) is None
    assert yt2html.parse_channel_avatar({}) is None


def channel_row(html: str) -> str:
    return html[html.index('<div class="channel">'):html.index('<div class="facts">')]


def test_channel_avatar_without_a_comment_of_the_uploader(info):
    info["comments"] = [c for c in info["comments"] if not c.get("author_is_uploader")]
    info[yt2html.CHANNEL_AVATAR_KEY] = "https://yt3.ggpht.test/owner=s176"
    html = yt2html.render_page(info, None, {"https://yt3.ggpht.test/owner=s176":
                                            "data:image/png;base64,AAAA"}, DAY)
    assert 'class="avatar av0"' in channel_row(html)
    assert '.av0{background-image:url("data:image/png;base64,AAAA")}' in html


def test_channel_avatar_prefers_the_watch_page_and_falls_back_to_a_comment(info):
    uploader_comment = "https://yt3.ggpht.test/@Channel=s88-c-k-c0x00ffffff-no-rj"
    assert yt2html.channel_avatar_url(info) == uploader_comment       # older JSON: no key
    info[yt2html.CHANNEL_AVATAR_KEY] = None                            # page not read
    assert yt2html.channel_avatar_url(info) == uploader_comment
    info[yt2html.CHANNEL_AVATAR_KEY] = "https://yt3.ggpht.test/owner=s176"
    assert yt2html.channel_avatar_url(info) == "https://yt3.ggpht.test/owner=s176"
    info["comments"] = []
    info[yt2html.CHANNEL_AVATAR_KEY] = None
    assert yt2html.channel_avatar_url(info) is None
    html = yt2html.render_page(info, None, {}, DAY)
    assert '<span class="avatar" style="--hue:' in channel_row(html)  # a letter


def test_watch_page_gives_the_channel_avatar(info, fake_ydl):
    yt2html.add_watch_page_data(fake_ydl(webpage=watch_page(
        owner_data("https://yt3.ggpht.test/o=s48"), {})), info)
    assert info[yt2html.CHANNEL_AVATAR_KEY] == "https://yt3.ggpht.test/o=s48"


def test_channel_avatar_is_downloaded_small_also_with_no_avatars(capsys, info, tmp_path,
                                                                 monkeypatch):
    info["comments"] = [dict(c, author_is_uploader=False) for c in info["comments"]]
    info[yt2html.CHANNEL_AVATAR_KEY] = "https://yt3.ggpht.test/owner=s176"
    for folder in ("a", "b"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "x.info.json").write_text(json.dumps(info), encoding="utf-8")
    requested = []
    monkeypatch.setattr(yt2html, "fetch_image",
                        lambda url: requested.append(url) or "data:image/png;base64,AAAA")
    yt2html.main(["--json", "use", "x.info.json", "-o", str(tmp_path / "a")])
    assert f"https://yt3.ggpht.test/owner=s{yt2html.AVATAR_SIZE}" in requested
    assert any("@newest" in url for url in requested)
    requested.clear()
    # --no-avatars leaves out the comment authors' avatars, not the channel's
    yt2html.main(["x.info.json", "-o", str(tmp_path / "b"), "--json", "use", "--page", "avatars:no"])
    avatars = [url for url in requested if "yt3.ggpht" in url]   # not the thumbnail
    assert avatars == [f"https://yt3.ggpht.test/owner=s{yt2html.AVATAR_SIZE}",
                       "https://yt3.ggpht.test/owner=s0"]       # and at full size
    html = next((tmp_path / "b").glob("*.html")).read_text("utf-8")
    assert 'class="avatar av0" data-full' in html[html.index('<div class="channel">'):]


def test_an_unknown_channel_or_author_gets_a_placeholder_without_a_letter(info):
    for key in ("uploader", "channel"):
        info.pop(key, None)
    info["comments"] = [{"id": "c1", "text": "Hi", "parent": "root"}]
    html = yt2html.render_page(info, None, {}, dt.date(2026, 11, 18))
    assert "(unknown channel)" in html
    assert re.search(r'<div class="channel"><span class="avatar" style="--hue:\d+" '
                     r'aria-hidden="true"></span>', html)
    assert re.search(r'<article class="comment" id="comment-c1">\n<span class="avatar" '
                     r'style="--hue:\d+" aria-hidden="true"></span>', html)


def svg(width, height):
    """An image of that size, as a data address."""
    text = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
            f'<rect width="{width}" height="{height}" fill="#468"/></svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(text.encode()).decode()


@pytest.mark.browser
def test_explore_covers_keep_their_shape(info, chromium, tmp_path):
    """A course's 16:9 cover is not cut to a square (the user, 20.11.2026):
    160 px wide like the info cards' images, as tall as its shape makes it."""
    items = [{"title": t, "url": None, "byline": "Channel", "count": "16 lessons",
              "image": image} for t, image in (("Course " + "with a long title " * 8, "https://i.test/wide.jpg"),
                                               ("Podcast", "https://i.test/square.jpg"),
                                               ("Not downloaded " * 12, "https://i.test/none.jpg"))]
    info[yt2html.EXTRAS_KEY] = [{"type": "playlists", "title": "Explore this course",
                                 "items": items}]
    html = yt2html.render_page(info, None, {}, DAY, extra_images={
        "https://i.test/wide.jpg": svg(320, 180), "https://i.test/square.jpg": svg(240, 240)})
    path = tmp_path / "page.html"
    path.write_text(html, encoding="utf-8")
    sizes = []
    for width in (1280, 360):        # narrow, with a long title: the cover is not squeezed
        page = chromium.new_page(viewport={"width": width, "height": 800})
        page.goto(path.as_uri())
        sizes.append(page.evaluate("""() => [...document.querySelectorAll('.playlist .cover')]
            .map(c => { const r = c.getBoundingClientRect(); return [r.width, r.height]; })"""))
        page.close()
    assert sizes == [[[160, 90], [160, 160], [160, 90]]] * 2


# The channel avatar at full size (the user, 13.12.2026) ----------------------

def png(width: int, height: int) -> str:
    """A real PNG of that size, as a data URI (for the browser)."""
    import struct
    import zlib

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))
    raw = b"".join(b"\0" + b"\x80\x40\x20" * width for _ in range(height))
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def test_the_full_avatar_address():
    assert (yt2html.full_avatar_url("https://yt3.ggpht.com/abc=s176-c-k-c0x00ffffff-no-rj")
            == "https://yt3.ggpht.com/abc=s0-c-k-c0x00ffffff-no-rj")
    assert yt2html.full_avatar_url("https://yt3.ggpht.com/owner=s88") == \
        "https://yt3.ggpht.com/owner=s0"
    assert yt2html.full_avatar_url("https://example.org/a.png") is None   # no size: none
    assert yt2html.full_avatar_url(None) is None


def test_the_full_avatar_is_kept_in_the_page_and_taken_from_it(capsys, info, tmp_path,
                                                               monkeypatch):
    # (YouTube's image server: taken from the page made again without asking)
    info[yt2html.CHANNEL_AVATAR_KEY] = "https://yt3.ggpht.com/owner=s176"
    (tmp_path / "x.info.json").write_text(json.dumps(info), encoding="utf-8")
    requested = []
    monkeypatch.setattr(yt2html, "fetch_image",
                        lambda url: requested.append(url) or "data:image/png;base64,AAAA")
    yt2html.main(["x.info.json", "-o", str(tmp_path), "--json", "use"])
    assert "https://yt3.ggpht.com/owner=s0" in requested
    page = next(tmp_path.glob("*.html"))
    html = page.read_text("utf-8")
    channel = html[html.index('<div class="channel">'):html.index('<div class="facts">')]
    key = yt2html.image_key("https://yt3.ggpht.com/owner=s0")
    assert ' data-full aria-hidden="true"' in channel
    assert (f'<template class="full-avatar"><img class="full-avatar" '
            f'src="data:image/png;base64,AAAA" data-key="{key}" alt=""></template>') in channel
    assert "channel avatar, also at full size" in html
    assert yt2html.PLAYER_JS + yt2html.AVATAR_JS in html     # one script
    # made again: taken from the page, YouTube not asked
    requested.clear()
    yt2html.main(["x.info.json", "-o", str(tmp_path), "--json", "use"])
    assert not [url for url in requested if "owner" in url]
    assert f'data-key="{key}"' in page.read_text("utf-8")
    # not downloaded: the small one only, no click, a note
    page.unlink()
    monkeypatch.setattr(yt2html, "fetch_image",
                        lambda url: None if "=s0" in url else "data:image/png;base64,AAAA")
    yt2html.main(["x.info.json", "-o", str(tmp_path), "--json", "use"])
    html = page.read_text("utf-8")
    before_script = html.split("<script>")[0]
    assert "data-full" not in before_script and "full-avatar" not in before_script
    assert "channel avatar full size" in yt2html.page_image_notes(page)


@pytest.mark.browser
def test_a_click_opens_the_full_avatar_in_a_new_tab(info, chromium, tmp_path):
    info[yt2html.CHANNEL_AVATAR_KEY] = "https://yt3.ggpht.com/owner=s176"
    small, big = "https://yt3.ggpht.com/owner=s176", "https://yt3.ggpht.com/owner=s0"
    path = tmp_path / "Title [TESTVIDEO01].html"
    path.write_text(yt2html.render_page(info, None, {small: png(8, 8)}, DAY,
                                        extra_images={big: png(30, 20)}), encoding="utf-8")
    page = chromium.new_page()
    try:
        page.goto(path.as_uri())   # opened from the disk, as the user does
        avatar = page.locator(".channel .avatar")
        assert avatar.get_attribute("title") == "Open the full-size avatar"
        assert avatar.evaluate("e => getComputedStyle(e).cursor") == "pointer"
        assert avatar.bounding_box()["width"] == 40       # shown as before
        with page.expect_popup() as opened:
            avatar.click()
        tab = opened.value
        tab.wait_for_load_state()
        assert tab.url.startswith("blob:")
        assert tab.evaluate("[document.images[0].naturalWidth, document.images[0].naturalHeight]") \
            == [30, 20]
        tab.close()
    finally:
        page.close()
    # without the full one: no title, nothing to click
    path.write_text(yt2html.render_page(info, None, {small: png(8, 8)}, DAY),
                    encoding="utf-8")
    page = chromium.new_page()
    try:
        page.goto(path.as_uri())
        assert page.locator(".channel .avatar").get_attribute("title") is None
    finally:
        page.close()


# A video made together (YouTube's Collaborations; the user, 10.12 and 13.12.2026) ----

def collaboration_data():
    return json.loads((Path(__file__).parent / "data" / "collaboration_owner.json")
                      .read_text(encoding="utf-8"))


OWNER_AVATAR = ("https://yt3.ggpht.com/md6sasZiZefY3eGda9Zv87BOcjZwT4KEOjReSU-A2PLWPWKDsmOyPwRK29"
                "-Jt9Qjv-EtFhByliY=s88-c-k-c0x00ffffff-no-rj")
REID_AVATAR = ("https://yt3.ggpht.com/EW2Zwi9-6P2KOUSLRu96UtN-yzmSrjUxFGHShCPwQ9smxhzh2n1dZXZDqE"
               "Ij58FIDd0rSo0-=s88-c-k-c0x00ffffff-no-rj")


def test_the_channels_of_a_video_made_together():
    # x7Z_1miRWB8 "Masters of Scale and Reid Hoffman", from the watch page of 10.12.2026
    assert yt2html.parse_collaborators(collaboration_data()) == [
        {"name": "Masters of Scale", "channel_id": "UCiemDAS1bXMBTx3jIIOukFg",
         "handle": "@MastersofScale_", "subscribers": 161_000, "verified": True,
         "avatar": OWNER_AVATAR},
        {"name": "Reid Hoffman", "channel_id": "UCmeNQxKCoV3cULPuPbcj7Ag",
         "handle": "@reidhoffman", "subscribers": 118_000, "verified": False,
         "avatar": REID_AVATAR}]
    assert yt2html.parse_collaborators({}) is None                   # one channel: none
    for text, number in (("161K subscribers", 161_000), ("1.23M subscribers", 1_230_000),
                         ("987 subscribers", 987), ("1 subscriber", 1), ("2B subscribers", 2e9),
                         ("No subscribers", None), ("", None), ("1.2.3K subscribers", None)):
        assert yt2html.subscriber_number(text) == number, text


def test_the_owner_from_the_channels_not_from_yt_dlp():
    # yt-dlp: 161 (from "161 thousand subscribers"), no badge, no avatar
    info = {"channel_follower_count": 161, "channel_is_verified": None,
            yt2html.CHANNEL_AVATAR_KEY: None}
    channels = yt2html.parse_collaborators(collaboration_data())
    yt2html.set_collaborators(info, channels)
    assert info == {"channel_follower_count": 161_000, "channel_is_verified": True,
                    yt2html.CHANNEL_AVATAR_KEY: OWNER_AVATAR,
                    yt2html.COLLABORATORS_KEY: channels}
    yt2html.set_collaborators(info, None)        # a video of one channel: no key
    assert yt2html.COLLABORATORS_KEY not in info and info["channel_follower_count"] == 161_000


def test_a_refresh_reads_the_channels_from_the_watch_page_read_now():
    channels = yt2html.parse_collaborators(collaboration_data())
    info = {"channel_follower_count": 161}       # saved before
    fresh = {yt2html.MARKERS_KEY: [], yt2html.COLLABORATORS_KEY: channels,
             "channel_follower_count": 161_000, "comments": None}
    yt2html.refresh_saved(info, fresh)
    assert info[yt2html.COLLABORATORS_KEY] == channels and info["channel_is_verified"] is True
    assert info["channel_follower_count"] == 161_000
    # the watch page not read now (MARKERS_KEY None): the saved channels stay
    yt2html.refresh_saved(info, {yt2html.MARKERS_KEY: None, "comments": None})
    assert info[yt2html.COLLABORATORS_KEY] == channels


def together(info):
    info.update(uploader="Masters of Scale", channel="Masters of Scale",
                channel_url="https://www.youtube.com/channel/UCiemDAS1bXMBTx3jIIOukFg",
                channel_follower_count=161, channel_is_verified=None)
    info[yt2html.CHANNEL_AVATAR_KEY] = None
    info["comments"] = []
    yt2html.set_collaborators(info, yt2html.parse_collaborators(collaboration_data()))
    return info


def test_each_channel_under_the_video_as_one_alone(info):
    info = together(info)
    small = {OWNER_AVATAR: "data:image/png;base64,AAAA", REID_AVATAR: "data:image/png;base64,BBBB"}
    full = {yt2html.full_avatar_url(OWNER_AVATAR): "data:image/png;base64,CCCC",
            yt2html.full_avatar_url(REID_AVATAR): "data:image/png;base64,DDDD"}
    html = yt2html.render_page(info, None, small, DAY, extra_images=full)
    row = html[html.index('<div class="channels">'):html.index('<div class="facts">')]
    blocks = row.split('<div class="channel">')[1:]
    assert len(blocks) == 2
    assert ('<a href="https://www.youtube.com/channel/UCiemDAS1bXMBTx3jIIOukFg" target="_blank" '
            'rel="noopener noreferrer">Masters of Scale</a> <span class="badge" title="Verified">✓'
            '</span></div><div class="subs">161K subscribers</div>') in blocks[0]
    assert ('<a href="https://www.youtube.com/channel/UCmeNQxKCoV3cULPuPbcj7Ag" target="_blank" '
            'rel="noopener noreferrer">Reid Hoffman</a></div><div class="subs">118K subscribers'
            '</div>') in blocks[1]
    assert all("data-full" in block and 'class="full-avatar"' in block for block in blocks)
    assert "channel avatars 2 of 2, also at full size" in html
    assert yt2html.avatar_urls(info) == {OWNER_AVATAR, REID_AVATAR}
    # one of them missing: counted
    gaps = yt2html.image_gaps(info, "t", "c", {OWNER_AVATAR: "x"}, {}, False)
    assert gaps["channel avatar"]["reason"] == "1 of 2 channel avatars could not be downloaded"
    assert gaps["channel avatar full size"]["reason"] == ("2 of 2 full-size channel avatars "
                                                          "could not be downloaded")
    html = yt2html.render_page(info, None, small, DAY,
                               extra_images={yt2html.full_avatar_url(REID_AVATAR): "data:x;base64,"})
    assert "channel avatars 2 of 2, at full size 1" in html


@pytest.mark.browser
def test_each_channel_opens_its_own_full_avatar(info, chromium, tmp_path):
    info = together(info)
    small = {OWNER_AVATAR: png(8, 8), REID_AVATAR: png(8, 8)}
    full = {yt2html.full_avatar_url(OWNER_AVATAR): png(30, 20),
            yt2html.full_avatar_url(REID_AVATAR): png(12, 34)}
    path = tmp_path / "Title [TESTVIDEO01].html"
    path.write_text(yt2html.render_page(info, None, small, DAY, extra_images=full),
                    encoding="utf-8")
    for width, side_by_side in ((1280, True), (360, False)):
        page = chromium.new_page(viewport={"width": width, "height": 900})
        try:
            page.goto(path.as_uri())
            boxes = [b.bounding_box() for b in page.locator(".channel").all()]
            assert (boxes[0]["y"] == boxes[1]["y"]) is side_by_side   # on a phone, one under the other
            if side_by_side:
                assert boxes[1]["x"] - (boxes[0]["x"] + boxes[0]["width"]) == 24
            for avatar, size in ((page.locator(".channel .avatar").nth(0), [30, 20]),
                                 (page.locator(".channel .avatar").nth(1), [12, 34])):
                with page.expect_popup() as opened:
                    avatar.click()
                tab = opened.value
                tab.wait_for_load_state()
                assert tab.evaluate("[document.images[0].naturalWidth, "
                                    "document.images[0].naturalHeight]") == size
                tab.close()
        finally:
            page.close()


def test_the_channels_read_with_care():
    data = collaboration_data()
    owner = data["contents"]["twoColumnWatchNextResults"]["results"]["results"]["contents"][0][
        "videoSecondaryInfoRenderer"]["owner"]["videoOwnerRenderer"]
    items = owner["attributedTitle"]["commandRuns"][0]["onTap"]["innertubeCommand"][
        "showDialogCommand"]["panelLoadingStrategy"]["inlineContent"]["dialogViewModel"][
        "customContent"]["listViewModel"]["listItems"]
    # a subtitle without a handle: the count all the same, no handle
    items[1]["listItemViewModel"]["subtitle"]["content"] = "⁨118K subscribers⁩"
    second = yt2html.parse_collaborators(data)[1]
    assert second["handle"] is None and second["subscribers"] == 118_000
    # a window with one channel only: not a video made together
    del items[1:]
    assert yt2html.parse_collaborators(data) is None


def test_a_verified_channel_beside_the_owner_has_its_badge(info):
    info = together(info)
    info[yt2html.COLLABORATORS_KEY][1]["verified"] = True
    html = yt2html.render_page(info, None, {}, DAY)
    second = html[html.index('<div class="channels">'):].split('<div class="channel">')[2]
    assert 'Reid Hoffman</a> <span class="badge" title="Verified">✓</span>' in second


# Avatars by the number of comments (the user, 27.12.2026) ------------------------------

def by_many(info, n):
    info["comments"] = [{"id": f"c{i}", "text": "Hi", "author": f"@a{i}", "parent": "root",
                         "author_thumbnail": f"https://yt3.ggpht.test/a{i}=s88",
                         "timestamp": 1700000000 - i} for i in range(n)]
    info["comment_count"] = n
    info[yt2html.LIMIT_KEY] = yt2html.DEFAULT_COMMENTS
    info[yt2html.LIMIT_GIVEN_KEY] = False   # the default
    info[yt2html.CHANNEL_AVATAR_KEY] = "https://yt3.ggpht.test/owner=s176"   # in the page too
    return info


def made(capsys, tmp_path, monkeypatch, info, folder, *page):
    """The page made from the data in a folder; the comment avatars asked
    for, the console and the Command row."""
    (tmp_path / folder).mkdir(exist_ok=True)
    (tmp_path / folder / "x.info.json").write_text(json.dumps(info), encoding="utf-8")
    requested = []
    monkeypatch.setattr(yt2html, "fetch_image",
                        lambda url: requested.append(url) or "data:image/png;base64,AAAA")
    assert yt2html.main(["x.info.json", "-o", str(tmp_path / folder), "--json", "use",
                         *(["--page", *page] if page else [])]) == 0
    html = next((tmp_path / folder).glob("*.html")).read_text("utf-8")
    command = re.search(r'<code class="command">(.*?)</code>', html).group(1)
    return [u for u in requested if "/a" in u and "yt3" in u], capsys.readouterr().out, command


def test_avatars_with_up_to_500_comments_by_default(capsys, tmp_path, monkeypatch, info):
    asked, _, command = made(capsys, tmp_path, monkeypatch, by_many(info, 500), "a")
    assert len(asked) == 500 and command.endswith("--page comments:500,cards:no,avatars:yes")
    asked, out, command = made(capsys, tmp_path, monkeypatch, by_many(info, 501), "b")
    assert asked == [] and command.endswith("--page comments:5000,cards:no,avatars:no")
    assert "Note:" not in out   # no page had them
    # given on purpose, either way
    asked, _, command = made(capsys, tmp_path, monkeypatch, by_many(info, 501), "c",
                             "avatars:yes")
    assert len(asked) == 501 and command.endswith("comments:5000,cards:no,avatars:yes")
    asked, _, _ = made(capsys, tmp_path, monkeypatch, by_many(info, 3), "d", "avatars:no")
    assert asked == []
    # the comments the page shows count: narrowed to 500, with avatars
    asked, _, command = made(capsys, tmp_path, monkeypatch, by_many(info, 501), "e",
                             "comments:500")
    assert len(asked) == 500 and command.endswith("comments:500,cards:no,avatars:yes")


def test_a_note_when_the_default_leaves_out_avatars_the_page_had(capsys, tmp_path,
                                                                 monkeypatch, info):
    made(capsys, tmp_path, monkeypatch, by_many(info, 500), "a")
    asked, out, _ = made(capsys, tmp_path, monkeypatch, by_many(info, 501), "a")
    assert asked == []
    assert ("Note: the page has 501 comments, more than 500, so by default it is made "
            "without the comment avatars the existing page had; --page avatars:yes "
            "keeps them.") in out
    html = next((tmp_path / "a").glob("*.html")).read_text("utf-8")
    assert "data:image/png;base64,AAAA" not in html[html.index('<section class="comments">'):]
    # given on purpose: no note; and none when the page had none
    made(capsys, tmp_path, monkeypatch, by_many(info, 500), "b")
    _, out, _ = made(capsys, tmp_path, monkeypatch, by_many(info, 501), "b", "avatars:no")
    assert "Note:" not in out
    _, out, _ = made(capsys, tmp_path, monkeypatch, by_many(info, 502), "b")
    assert "Note:" not in out
