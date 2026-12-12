"""Shared by the modules that build on tube: what they take from it lives here, so no test module imports another."""

import json
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zimi.server as srv  # noqa: E402
from zimi import tube  # noqa: E402


def _library(tmp_path, monkeypatch, zims):
    from conftest_zim import build_fixture_zim

    zdir = tmp_path / "zims"
    zdir.mkdir()
    for filename, metadata, files, *main in zims:
        build_fixture_zim(str(zdir / filename), metadata, files=files, **({"main_path": main[0]} if main else {}))
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    tube._reset_for_tests()
    srv.load_cache(force=True)


WEBM = b"\x1a\x45\xdf\xa3webm"


def _yt3_video(vid, title, **extra):
    v = {
        "id": vid,
        "title": title,
        "description": f"About {title}.",
        "author": {"channelId": "UC1", "channelTitle": "Blender Studio"},
        "publicationDate": "2010-09-30T13:28:21Z",
        "videoPath": f"videos/{vid}/video.webm",
        "thumbnailPath": f"videos/{vid}/video.webp",
        "subtitlePath": f"videos/{vid}",
        "subtitleList": [],
        "chaptersPath": None,
        "chapterList": [],
        "duration": "PT14M48S",
    }
    v.update(extra)
    return json.dumps(v).encode()


def _yt3_playlist(slug, videos):
    return json.dumps(
        {
            "id": "PL" + slug,
            "slug": slug,
            "author": {"channelTitle": "Blender Studio"},
            "title": slug,
            "videos": [
                {
                    "slug": s,
                    "id": i,
                    "title": t,
                    "thumbnailPath": f"videos/{i}/video.webp",
                    "duration": d,
                }
                for s, i, t, d in videos
            ],
        }
    ).encode()


YT3_FILES = {
    "index.html": b"<!doctype html><html><body><div id='app'></div></body></html>",
    "channel.json": json.dumps(
        {"id": "UC1", "title": "Blender Studio films", "channelName": "Blender Studio"}
    ).encode(),
    "playlists.json": json.dumps(
        {"playlists": [{"slug": "open_movies-tNCz"}, {"slug": "shorts-aB12"}]}
    ).encode(),
    "playlists/open_movies-tNCz.json": _yt3_playlist(
        "open_movies-tNCz",
        [
            ("sintel-eRsG", "eRsGyueVLvQ", "Sintel", "PT14M48S"),
            ("spring-WhWc", "WhWc3b3KhnY", "Spring", "PT7M45S"),
        ],
    ),
    # A second playlist repeats a video: one row, not two.
    "playlists/shorts-aB12.json": _yt3_playlist(
        "shorts-aB12",
        [
            ("spring-WhWc", "WhWc3b3KhnY", "Spring", "PT7M45S"),
            ("gone-XXXX", "XXXXgone", "Gone", "PT1M"),
        ],
    ),
    "videos/sintel-eRsG.json": _yt3_video(
        "eRsGyueVLvQ",
        "Sintel",
        subtitleList=[
            {"code": "en", "name": "English - en"},
            {"code": "nl-3qLcwtbWM-Y", "name": "Dutch - nl"},
        ],
    ),
    "videos/spring-WhWc.json": _yt3_video(
        "WhWc3b3KhnY",
        "Spring",
        duration="PT7M45S",
        publicationDate="2019-04-04T00:00:00Z",
    ),
    "videos/gone-XXXX.json": _yt3_video("XXXXgone", "Gone"),
    "index/sintel-eRsG": b'<html><head><meta http-equiv="refresh" content="0;URL=\'../index.html#/watch/sintel-eRsG\'" /></head><body></body></html>',
    "videos/eRsGyueVLvQ/video.webm": WEBM,
    "videos/eRsGyueVLvQ/video.webp": b"RIFF....WEBP",
    "videos/eRsGyueVLvQ/video.en.vtt": b"WEBVTT\n",
    "videos/eRsGyueVLvQ/video.nl-3qLcwtbWM-Y.vtt": b"WEBVTT\n",
    "videos/WhWc3b3KhnY/video.webm": WEBM,
    "assets/ogvjs/ogv.js": b"/* ogv */",
}


def _yt3_library(tmp_path, monkeypatch, name="yt3desc"):
    _library(tmp_path, monkeypatch, [(f"{name}.zim", {"Scraper": "youtube2zim 3.5.0", "Name": name}, YT3_FILES, "index.html")])
    return name
