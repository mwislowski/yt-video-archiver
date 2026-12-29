"""--json refresh and the top of the page (the user, 29.12.2026): what the
watch page read now gives, the refresh keeps (the description extras, the
license, the channel's avatar, the info cards), not the transcript's track
and languages, which go with the saved transcript."""

import datetime as dt
import json

import yt2html

SUMMARY = {"type": "video_summary", "title": "AI-generated video summary",
           "paragraphs": ["A fresh summary."]}
LICENSE = {"title": "License", "runs": [{"text": "Creative Commons", "url": None}]}
AVATAR = "https://yt3.ggpht.test/fresh=s176"
CARD = [{"title": "A card", "url": "https://www.youtube.com/watch?v=CARDVIDEO01"}]


def run(capsys, *argv):
    code = yt2html.main(list(argv))
    return code, capsys.readouterr().out


def read_now(**more):
    """Fresh data whose watch page was read now."""
    return {"id": "TESTVIDEO01", yt2html.MARKERS_KEY: [], yt2html.EXTRAS_KEY: [SUMMARY],
            yt2html.LICENSE_KEY: LICENSE, yt2html.CHANNEL_AVATAR_KEY: AVATAR,
            yt2html.CAPTION_KEY: {"language": "de", "kind": "asr"},
            yt2html.ORIGINAL_AUDIO_KEY: "de", yt2html.TRANSLATIONS_KEY: {"xx": "X"}, **more}


def test_a_watch_page_read_now_gives_the_top(info):
    info.update({yt2html.EXTRAS_KEY: [], yt2html.LICENSE_KEY: {"title": "License", "runs": []},
                 yt2html.CHANNEL_AVATAR_KEY: "https://yt3.ggpht.test/old",
                 yt2html.CAPTION_KEY: {"language": "en", "kind": "asr"},
                 yt2html.ORIGINAL_AUDIO_KEY: "en", yt2html.TRANSLATIONS_KEY: {"pl": "Polish"},
                 yt2html.NOT_SAVED_KEY: {"cards": {"reason": "the video page was not read"},
                                         "watch page": {"reason": "could not be read (x)"}}})
    yt2html.refresh_saved(info, read_now(**{yt2html.CARDS_KEY: CARD}))
    assert info[yt2html.EXTRAS_KEY] == [SUMMARY] and info[yt2html.LICENSE_KEY] == LICENSE
    assert info[yt2html.CHANNEL_AVATAR_KEY] == AVATAR and info[yt2html.CARDS_KEY] == CARD
    # the cards came: their note goes; the page's own note is the download's
    assert set(info[yt2html.NOT_SAVED_KEY]) == {"watch page"}
    # the transcript's track and languages stay those of the saved transcript
    assert info[yt2html.CAPTION_KEY] == {"language": "en", "kind": "asr"}
    assert (info[yt2html.ORIGINAL_AUDIO_KEY], info[yt2html.TRANSLATIONS_KEY]) == ("en", {"pl": "Polish"})
    assert not any(key in entry for entry in info.get(yt2html.PREVIOUS_KEY) or []
                   for key in (yt2html.EXTRAS_KEY, yt2html.LICENSE_KEY))   # no history of these
    # no license now: none; the avatar not found: the saved one; the cards not asked: kept
    yt2html.refresh_saved(info, read_now(**{yt2html.LICENSE_KEY: None,
                                            yt2html.CHANNEL_AVATAR_KEY: None}))
    assert info[yt2html.LICENSE_KEY] is None and info[yt2html.CHANNEL_AVATAR_KEY] == AVATAR
    assert info[yt2html.CARDS_KEY] == CARD
    yt2html.refresh_saved(info, read_now(**{yt2html.CARDS_KEY: []}))   # none now: none
    assert info[yt2html.CARDS_KEY] == []


def test_a_watch_page_not_read_now_changes_nothing(info):
    info.update({yt2html.EXTRAS_KEY: [SUMMARY], yt2html.LICENSE_KEY: LICENSE,
                 yt2html.CHANNEL_AVATAR_KEY: AVATAR, yt2html.CARDS_KEY: CARD})
    before = json.loads(json.dumps(info))
    yt2html.refresh_saved(info, {"id": "TESTVIDEO01", yt2html.MARKERS_KEY: None,
                                 yt2html.EXTRAS_KEY: None, yt2html.LICENSE_KEY: None,
                                 yt2html.CHANNEL_AVATAR_KEY: None, yt2html.CARDS_KEY: None})
    for key in (yt2html.EXTRAS_KEY, yt2html.LICENSE_KEY, yt2html.CHANNEL_AVATAR_KEY,
                yt2html.CARDS_KEY):
        assert info[key] == before[key]


def test_the_page_after_a_refresh_shows_them(capsys, saved, youtube, monkeypatch, info):
    def fetch_info(source, args):
        fresh = json.loads(json.dumps(info))
        fresh.update(read_now())
        fresh[yt2html.ARCHIVED_KEY] = dt.date.today().isoformat()
        return fresh
    monkeypatch.setattr(yt2html, "fetch_info", fetch_info)
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "refresh",
                    "--transcript")
    assert code == 0, out
    data = json.loads(saved.read_text("utf-8"))
    assert data[yt2html.EXTRAS_KEY] == [SUMMARY] and data[yt2html.LICENSE_KEY] == LICENSE
    html = next(saved.parent.glob("*[[]TESTVIDEO01[]].html")).read_text("utf-8")
    assert "A fresh summary." in html and "Creative Commons" in html
