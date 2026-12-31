"""Numbers, dates, durations, file names and turning text into links."""

import copy
import datetime as dt
from pathlib import Path

import pytest

from yt2html import common, fetching, render, videofile


@pytest.mark.parametrize("value, expected", [
    (987, "987"), (1000, "1K"), (1234, "1.23K"), (12345, "12.3K"), (123456, "123K"),
    (1_230_000, "1.23M"), (45_600_000, "45.6M"), (2_100_000_000, "2.1B"), (None, "—"),
])
def test_format_compact_like_youtube(value, expected):
    assert common.format_compact(value) == expected


def test_format_int_uses_no_break_space():
    assert common.format_int(23_456_789) == "23 456 789"
    assert common.format_int(None) == "—"


@pytest.mark.parametrize("seconds, expected", [(59, "0:59"), (597, "9:57"), (3725, "1:02:05")])
def test_format_duration(seconds, expected):
    assert common.format_duration(seconds) == expected


def test_published_date_falls_back_to_upload_date():
    assert common.published_date({"upload_date": "20080529"}) == "29.05.2008"
    assert common.published_date({}) == "—"


def test_resize_avatar_url():
    url = "https://yt3.ggpht.com/ytc/abc=s88-c-k-c0x00ffffff-no-rj"
    assert fetching.resize_avatar_url(url) == "https://yt3.ggpht.com/ytc/abc=s80-c-k-c0x00ffffff-no-rj"


def test_output_file_name_is_sanitised_like_yt_dlp(info, tmp_path):
    path = videofile.output_path(info, tmp_path)
    assert path.parent == tmp_path
    assert path.name.endswith("[TESTVIDEO01].html")
    for forbidden in ':"|/<>?':
        assert forbidden not in path.name


def test_default_output_folder_is_current_folder():
    assert Path(common.DEFAULT_OUTPUT_DIR) == Path(".")


class TestLinkify:
    def render(self, text, duration=600):
        return common.linkify(text, "VID", duration)

    def test_line_and_paragraph_separators_end_a_line(self):
        # the user's choice 20.12.2026 (B): U+2028 and U+2029 from YouTube are
        # shown as a new line (a browser shows them as a space, also with
        # pre-wrap), as the index does; U+200B stays (an author may put it in
        # on purpose, so that an address is no link)
        assert self.render("one\u2028two\u2029three") == "one\ntwo\nthree"
        assert self.render("Zoom\u200bInfo") == "Zoom\u200bInfo"

    def test_url_ends_at_quotes_and_full_width_marks(self):
        # „…”, «…», 「…」 and the full-width full stop are not part of an address (B14)
        for text, url in [("zob. „https://example.com/a” dalej", "https://example.com/a"),
                          ("«https://example.com/b» ok", "https://example.com/b"),
                          ("見て https://example.com/c。次", "https://example.com/c"),
                          ("「www.example.com/d」", "https://www.example.com/d")]:
            assert f'<a href="{url}"' in self.render(text)
        assert '<a href="https://pl.wikipedia.org/wiki/Łódź"' in self.render(
            "https://pl.wikipedia.org/wiki/Łódź")                 # letters stay in it

    def test_an_at_sign_without_a_handle_is_text(self):
        assert self.render("czekaj @... dalej") == "czekaj @... dalej"     # B14
        assert '<a href="https://www.youtube.com/@abc"' in self.render("@abc")

    def test_url_with_trailing_punctuation(self):
        html = self.render("See https://example.org/page.")
        assert '<a href="https://example.org/page"' in html
        assert html.endswith("</a>.")

    def test_url_in_parentheses_keeps_balanced_brackets(self):
        html = self.render("(https://en.wikipedia.org/wiki/Foo_(bar))")
        assert 'href="https://en.wikipedia.org/wiki/Foo_(bar)"' in html

    def test_www_address_gets_https(self):
        assert 'href="https://www.example.com/x?a=1"' in self.render("www.example.com/x?a=1")

    def test_timestamps_link_to_the_video(self):
        html = self.render("at 1:23 and 1:02:03")
        assert 'href="https://www.youtube.com/watch?v=VID&amp;t=83s"' in html
        assert "t=3723s" not in html  # longer than the video

    def test_invalid_timestamp_is_plain_text(self):
        assert "<a" not in self.render("99:99")

    def test_hashtags_but_not_numbers(self):
        html = self.render("#Animation #3D #1")
        assert 'href="https://www.youtube.com/hashtag/animation"' in html
        assert 'href="https://www.youtube.com/hashtag/3d"' in html
        assert ">#1<" not in html

    def test_handles_but_not_email_addresses(self):
        html = self.render("Mail info@example.org or @SomeChannel.")
        assert 'href="https://www.youtube.com/@SomeChannel"' in html
        assert "@example.org" in html and 'href="https://www.youtube.com/@example' not in html

    def test_html_is_escaped(self):
        html = self.render("<script>alert(1)</script> & more")
        assert "<script>" not in html
        assert "&lt;script&gt;" in html and "&amp; more" in html


def test_the_letter_on_a_placeholder():
    assert [common.initial_of(n) for n in
            ("@kasia", "(unknown)", "😀 ola", "łukasz", "123 Studio", "!!!", "", None)] == \
        ["K", "U", "O", "Ł", "1", "", "", ""]


def test_youtube_texts_break_at_line_separators_and_the_data_stay(info):
    info["description"] = "first\u2028second"
    info["comments"][0]["text"] = "one\u2029two"
    info[common.EXTRAS_KEY] = [{"type": "video_summary", "title": "Summary",
                               "paragraphs": ["a\u2028b"]}]
    before = copy.deepcopy(info)
    html = render.render_page(info, None, {}, dt.date(2026, 11, 5),
                              built=dt.datetime(2026, 11, 8, 15, 40))
    assert '<section class="description">first\nsecond' in html
    assert '<div class="text">one\ntwo</div>' in html
    assert "<p>a\nb</p>" in html
    assert "\u2028" not in html and "\u2029" not in html
    assert info == before   # the data as YouTube sent them

