"""A voice per language, chosen per person (zimi/voices.py).

Pinned here:
  - Several voices of one tag install side by side, keyed by model id; an
    old manifest keyed by tag still reads (cori included).
  - choose() follows a person's pick when that voice is here (Piper or a
    Kokoro speaker), two people can hear different voices for one language,
    and a pick whose voice is gone falls back to the default.
  - The audio address (stamp) and the audio cache change with a pick.
  - Every offered voice has a licence that passes the allowlist and a clip
    on disk; an excluded voice is never offered.
  - A pick is kept with the person's settings and announced to their windows;
    a download finishing is heard by every window, signed in or not.
  - The sample route answers 200 with audio for an offered voice and 404 for
    anything else, and makes no outbound call.

Run: pytest tests/test_voices_picks.py -v
"""

import json
import os
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest

from tests.kit_voices import REPO, data, fake_piper, install  # noqa: E402,F401

sys.path.insert(0, REPO)

from zimi import changes, users, voices  # noqa: E402

ALBA = "en_GB-alba-medium"
NORTHERN = "en_GB-northern_english_male-medium"
CORI = "en_GB-cori-medium"
ALLOWED_LICENSES = ("CC0", "CC BY", "public domain", "Unlicense", "Apache-2.0")  # CC BY covers -SA and the versions
FORBIDDEN_WORDS = ("NC", "ND", "research", "unknown", "reserved")


@pytest.fixture
def piper(data, monkeypatch):
    """The fake Piper as Zimi's Piper; no Kokoro, ``say`` or espeak-ng."""
    monkeypatch.setenv(voices.PIPER_CMD_ENV, fake_piper(data))
    monkeypatch.setattr(voices, "kokoro_command", lambda: None)
    monkeypatch.setattr(voices, "_say_voices", lambda: {})
    monkeypatch.setattr(voices, "_espeak_voices", lambda: {})
    voices._reset_for_tests()  # an engine looked up between data's reset and the patches above would stay found as none
    return data


@pytest.fixture
def british(piper):
    """Alba and Northern English both on disk under en-GB."""
    install("en-GB")
    install("en-GB", NORTHERN)


def _pick(model):
    return {"en-GB": "piper:" + model}


# ── two voices of one tag ─────────────────────────────────────────────────


def test_two_voices_of_one_tag_install_side_by_side(british):
    have = voices.installed()
    assert set(have) == {ALBA, NORTHERN}
    assert {r["tag"] for r in have.values()} == {"en-GB"}
    assert list(voices._read_manifest(voices.PIPER)) == [ALBA, NORTHERN], "keyed by model id"
    assert voices.choose("en-GB") == ("piper", "en-GB"), "the default says it with no pick"
    assert voices._request("piper", "en-GB")["model"].endswith(ALBA + ".onnx")


def test_the_only_voice_here_says_the_tag_even_when_it_is_not_the_default(piper):
    install("en-GB", CORI)
    assert voices.choose("en-GB") == ("piper", "en-GB")
    assert voices._request("piper", "en-GB")["model"].endswith(CORI + ".onnx")


def test_an_old_manifest_keyed_by_tag_reads_by_model_id(piper):
    folder = voices._engine_dir(voices.PIPER)
    os.makedirs(folder)
    for name in (ALBA + ".onnx", ALBA + ".onnx.json"):
        open(os.path.join(folder, name), "wb").close()
    with open(os.path.join(folder, voices.MANIFEST), "w") as f:
        json.dump({"en-GB": {"id": ALBA, "revision": voices.PIPER_REVISION, "bytes": 1, "voice": None}}, f)
    have = voices.installed()
    assert list(have) == [ALBA] and have[ALBA]["tag"] == "en-GB"
    assert voices.choose("en-GB") == ("piper", "en-GB")
    # The next write leaves the manifest keyed by id, the old record in it.
    install("en-GB", NORTHERN)
    assert set(voices._read_manifest(voices.PIPER)) == {ALBA, NORTHERN}
    assert voices._read_manifest(voices.PIPER)[ALBA]["tag"] == "en-GB"


# ── choose() and the person's pick ────────────────────────────────────────


def test_choose_follows_the_pick_and_two_people_hear_two_voices(british):
    a, b = _pick(ALBA), _pick(NORTHERN)
    assert voices.choose("en-GB", picks=a) == ("piper", "en-GB")
    engine, token = voices.choose("en-GB", picks=b)
    assert engine == "piper" and token == "en-GB:" + NORTHERN
    assert voices._request("piper", token)["model"].endswith(NORTHERN + ".onnx")
    assert voices.choose("en-GB", picks=None) == ("piper", "en-GB"), "no pick: the default"
    assert voices.choose("en", "GB", picks=b)[1] == "en-GB:" + NORTHERN, "by accent too"


def test_a_pick_for_one_language_leaves_the_others_alone(british):
    install("en-US")
    got = voices.choose("en-US", picks=_pick(NORTHERN))
    assert got == ("piper", "en-US")


def test_a_pick_falls_back_when_its_voice_is_removed(british):
    b = _pick(NORTHERN)
    assert voices.choose("en-GB", picks=b)[1] == "en-GB:" + NORTHERN
    assert voices.remove("piper:" + NORTHERN)
    assert voices.choose("en-GB", picks=b) == ("piper", "en-GB")
    assert voices.installed_tag("en-GB")["id"] == ALBA


def test_a_pick_of_a_voice_not_here_is_ignored_until_it_is(piper):
    install("en-GB")
    b = _pick(NORTHERN)
    assert voices.choose("en-GB", picks=b) == ("piper", "en-GB")
    install("en-GB", NORTHERN)
    assert voices.choose("en-GB", picks=b)[1] == "en-GB:" + NORTHERN


def test_a_kokoro_speaker_pick(piper, monkeypatch):
    monkeypatch.setattr(voices, "kokoro_command", lambda: ["kokoro-runner"])
    install("kokoro")
    assert voices.choose("en-GB") == ("kokoro", "en-GB")
    assert voices._request("kokoro", "en-GB")["voice"] == "bf_emma"
    got = voices.choose("en-GB", picks={"en-GB": "kokoro:bm_george"})
    assert got == ("kokoro", "en-GB:bm_george")
    assert voices._request("kokoro", got[1])["voice"] == "bm_george"
    assert voices._request("kokoro", got[1])["lang"] == "en-gb"
    # A speaker of another language is not this tag's to be picked.
    assert voices.choose("en-GB", picks={"en-GB": "kokoro:af_heart"}) == ("kokoro", "en-GB")
    assert voices.choose("en-GB", picks={"en-GB": "kokoro:../etc"}) == ("kokoro", "en-GB")


def test_a_pick_that_names_nothing_real_never_reaches_the_engines(british):
    for bad in ("piper:../../x", "piper:", "nonsense", "kokoro:bf_emma", "say:Nobody"):
        assert voices.choose("en-GB", picks={"en-GB": bad}) == ("piper", "en-GB"), bad


# ── the audio address and the cache follow the pick ───────────────────────


def test_the_stamp_and_the_cache_change_with_a_pick(british):
    have = voices.installed()
    none, a, b = (voices._stamp(have, p) for p in (None, _pick(ALBA), _pick(NORTHERN)))
    assert len({none, a, b}) == 3, "a new address for every pick"
    assert voices._stamp(have, _pick(NORTHERN)) == b, "the same pick, the same address"
    assert voices.page_payload(_pick(NORTHERN))["stamp"] == b
    path_a = voices._audio("water", "en", "GB", picks=_pick(ALBA))[3]
    path_b = voices._audio("water", "en", "GB", picks=_pick(NORTHERN))[3]
    assert path_a != path_b and ALBA in path_a and NORTHERN in path_b
    assert voices._audio("water", "en", "GB")[3] == path_a, "no pick: the default's audio"


def test_two_people_never_share_audio_for_different_voices(british):
    wav_a = voices.speak("water", "en", "GB", picks=_pick(ALBA), fetch=False)
    wav_b = voices.speak("water", "en", "GB", picks=_pick(NORTHERN), fetch=False)
    assert wav_a[:4] == wav_b[:4] == b"RIFF"
    cache = voices._cache_root()
    folders = sorted(os.listdir(cache))
    assert any(ALBA in f for f in folders) and any(NORTHERN in f for f in folders)


# ── what is offered ───────────────────────────────────────────────────────


def _pinned():
    return [(t, p) for t, pins in voices.VOICES.items() for p in pins]


def test_every_offered_voice_has_a_licence_that_passes_the_allowlist():
    for tag, pin in _pinned():
        assert pin.license.startswith(ALLOWED_LICENSES), (tag, pin.id, pin.license)
        assert not any(w in pin.license for w in FORBIDDEN_WORDS), (tag, pin.id)
        assert pin.credit, (tag, pin.id)
        if voices.needs_credit(pin.license):
            assert pin.credit, pin.id


def test_cori_is_credited_to_the_dataset_that_licenses_it():
    (cori,) = [p for _t, p in _pinned() if p.id == CORI]
    assert cori.license == "CC BY 4.0"
    assert "Hi-Fi" in cori.credit and "NVIDIA" in cori.credit


def test_an_excluded_voice_is_never_offered():
    ids = {p.id for _t, p in _pinned()}
    assert ids.isdisjoint(voices.EXCLUDED)
    for vid in (
        "en_GB-semaine-medium", "en_US-hfc_female-medium", "en_US-hfc_male-medium",
        "en_US-l2arctic-medium", "en_US-ryan-high", "en_US-lessac-medium",
        "en_GB-alan-medium", "en_US-amy-medium", "en_US-danny-low",
        "en_US-kusal-medium", "en_US-arctic-medium",
    ):  # fmt: skip
        assert voices.EXCLUDED.get(vid), vid
    offered = {v["id"] for t in voices.manage_payload()["tags"] for v in t["voices"]}
    assert not {"piper:" + v for v in voices.EXCLUDED} & offered


def test_every_pinned_voice_has_a_name_and_the_accent_words_exist():
    for tag, pin in _pinned():
        assert pin.name and pin.name == pin.name.strip(), pin.id
    words = {p.accent for _t, p in _pinned() if p.accent}
    assert words == {"voices_accent_scottish", "voices_accent_northern", "voices_accent_southern"}
    for lang in ("en", "ar", "de", "es", "fr", "he", "hi", "pt", "ru", "zh"):
        with open(os.path.join(REPO, "zimi", "static", "i18n", lang + ".json"), encoding="utf-8") as f:
            table = json.load(f)
        assert all(table.get(w) for w in words), lang


def test_every_piper_voice_has_a_clip_on_disk():
    missing = [
        v for v in voices.clip_voice_ids()
        if v.startswith("piper:") and not os.path.isfile(os.path.join(voices.SAMPLES_DIR, voices.sample_name(v)))
    ]  # fmt: skip
    assert not missing, missing


@pytest.mark.xfail(
    reason="Kokoro is not installed on the build machine, so its speakers' clips are not rendered yet (scripts/voice_samples.py)",
    strict=False,
)
def test_every_kokoro_speaker_has_a_clip_on_disk():
    missing = [
        v for v in voices.clip_voice_ids()
        if v.startswith("kokoro:") and not os.path.isfile(os.path.join(voices.SAMPLES_DIR, voices.sample_name(v)))
    ]  # fmt: skip
    assert not missing, missing


def test_a_clip_is_small_mono_aac_of_about_four_seconds():
    for vid in voices.clip_voice_ids():
        path = voices.sample_file(vid)
        if path is None:
            continue
        size = os.path.getsize(path)
        assert 4_000 < size < 40_000, (vid, size)
        with open(path, "rb") as f:
            head = f.read(12)
        assert head[4:8] == b"ftyp", vid


# ── the payload the pane reads ────────────────────────────────────────────


def test_the_picker_payload_lists_every_voice_of_a_tag_with_the_pick(british):
    row = {t["tag"]: t for t in voices.manage_payload(_pick(NORTHERN))["tags"]}["en-GB"]
    assert row["lang"] == "en" and row["region"] == "GB"
    ids = [v["id"] for v in row["voices"]]
    assert ids[:3] == ["piper:" + ALBA, "piper:" + NORTHERN, "piper:" + CORI]
    assert {k for v in row["voices"] for k in v} >= {
        "id", "name", "accent", "kind", "here", "bytes", "license", "credit", "sample",
    }  # fmt: skip
    by = {v["id"]: v for v in row["voices"]}
    assert by["piper:" + ALBA]["here"] and by["piper:" + NORTHERN]["here"]
    assert not by["piper:" + CORI]["here"] and by["piper:" + CORI]["bytes"] > 60_000_000
    assert by["piper:" + ALBA]["name"] == "Alba" and by["piper:" + ALBA]["accent"] == "voices_accent_scottish"
    assert by["piper:" + ALBA]["sample"] == "/dictionary/voices/sample/piper:" + ALBA
    assert row["pick"] == "piper:" + NORTHERN and row["saying"] == "piper:" + NORTHERN
    nopick = {t["tag"]: t for t in voices.manage_payload()["tags"]}["en-GB"]
    assert nopick["pick"] is None and nopick["saying"] == "piper:" + ALBA
    stale = {t["tag"]: t for t in voices.manage_payload({"en-GB": "piper:" + CORI})["tags"]}["en-GB"]
    assert stale["pick"] == "piper:" + CORI and stale["saying"] == "piper:" + ALBA, "picked, not here yet"


# ── a pick belongs to a person, and the windows hear it ───────────────────


class _Handler:
    def __init__(self):
        self.status, self.body, self.headers = None, None, {}

    def _json(self, status, body, retry_after=None):
        self.status, self.body = status, body


def _choose(data, monkeypatch, name, body):
    from zimi import manage

    monkeypatch.setattr(users, "request_data_owner", lambda handler: name)
    h = _Handler()
    manage._handle_voice_pick(h, body)
    return h


def test_a_signed_in_persons_pick_is_kept_with_their_settings(british, monkeypatch):
    start = changes.resume_from(None)
    h = _choose(british, monkeypatch, "alice", {"lang": "en-GB", "voice": "piper:" + NORTHERN, "client": "tab-1"})
    assert h.status == 200 and h.body["pick"] == "piper:" + NORTHERN
    assert voices.person_picks("alice") == {"en-GB": "piper:" + NORTHERN}
    assert voices.person_picks("bob") == {}, "someone else hears the default"
    assert voices.choose("en-GB", picks=voices.person_picks("alice"))[1] == "en-GB:" + NORTHERN
    assert voices.choose("en-GB", picks=voices.person_picks("bob")) == ("piper", "en-GB")
    saved = users.load_settings("alice")["settings"][voices.PICKS_SETTING]["v"]
    assert json.loads(saved) == {"en-GB": "piper:" + NORTHERN}
    heard = {(c["topic"], c["by"]) for c in changes.wait(start, "alice", 0)[1]}
    assert ("voices", "tab-1") in heard
    assert changes.wait(start, "bob", 0)[1] == [], "a pick is one account's to hear"
    # Clearing it goes back to the default.
    h = _choose(british, monkeypatch, "alice", {"lang": "en-GB", "voice": None})
    assert h.status == 200 and voices.person_picks("alice") == {}


def test_a_pick_the_picker_does_not_offer_is_refused(british, monkeypatch):
    for body in (
        {"lang": "en-GB", "voice": "piper:no_such-voice-medium"},
        {"lang": "en-GB", "voice": "kokoro:af_heart"},
        {"lang": "xx", "voice": "piper:" + ALBA},
        {"lang": "../..", "voice": "piper:" + ALBA},
        {"lang": "en-GB", "voice": 7},
    ):
        h = _choose(british, monkeypatch, "alice", body)
        assert h.status in (400, 409), body
    assert voices.person_picks("alice") == {}


def test_a_window_with_no_account_keeps_its_own_pick(british, monkeypatch):
    start = changes.resume_from(None)
    h = _choose(british, monkeypatch, None, {"lang": "en-GB", "voice": "piper:" + NORTHERN})
    assert h.status == 200 and h.body["picks"] is None, "nothing is kept for it here"
    assert changes.wait(start, None, 0)[1] == []
    h = _choose(british, monkeypatch, None, {"lang": "en-GB", "voice": "piper:no_such-voice-medium"})
    assert h.status == 409


def test_parse_picks_keeps_only_well_formed_pairs():
    good = {"en-GB": "piper:" + ALBA, "fr": "kokoro:ff_siwis"}
    assert voices.parse_picks(good) == good
    assert voices.parse_picks(json.dumps(good)) == good
    assert voices.parse_picks("{not json") == {}
    assert voices.parse_picks(None) == {} and voices.parse_picks([1]) == {}
    mixed = dict(good, **{"../x": "piper:a", "en": "nonsense", "de": 3})
    assert voices.parse_picks(mixed) == good
    many = {chr(97 + i // 26) + chr(97 + i % 26): "piper:a" for i in range(500)}
    assert len(voices.parse_picks(many)) == voices._PICKS_MAX


def test_a_language_only_a_system_voice_says_follows_its_pick(piper, monkeypatch):
    """Japanese has no pinned voice: the picker lists it under "ja", and the pick it saves is the one said."""
    monkeypatch.setattr(voices, "_say_voices", lambda: {"ja": {"JP": "Kyoko", "": "Otoya"}})
    assert "ja" in voices.picker_tags()
    assert voices.pick_tag("ja-JP", "say:Otoya") == "ja", "a regional ask is kept under the language"
    assert voices.choose("ja", picks={"ja": "say:Otoya"}) == (voices.SAY, "Otoya")


def test_two_picks_at_once_are_both_kept(british, monkeypatch):
    """Two windows of one account pick for two languages at the same moment: neither loses the other's."""
    import time

    monkeypatch.setattr(voices, "pick_tag", lambda lang, voice: lang)
    real = voices.person_picks

    def slow(name):
        got = real(name)
        time.sleep(0.05)  # both read before either writes, unless the read-change-write is one step
        return got

    monkeypatch.setattr(voices, "person_picks", slow)
    ts = [
        threading.Thread(target=voices.set_pick, args=("alice", tag, "piper:" + ALBA))
        for tag in ("en-GB", "en-US")
    ]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert real("alice") == {"en-GB": "piper:" + ALBA, "en-US": "piper:" + ALBA}


def test_the_voices_topic_is_announced_when_a_download_lands(piper, monkeypatch):
    import io

    monkeypatch.setitem(
        voices.VOICES, "fr", (voices._piper("fr_FR-siwis-medium", 10, 4, "CC BY 4.0", "SIWIS"),)
    )

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_open(req, timeout, context=None):
        return Resp(b"{}{}" if req.full_url.endswith(".json") else b"0123456789")

    monkeypatch.setattr(voices.urllib.request, "urlopen", fake_open)
    start = changes.resume_from(None)
    voices._download.update({"tag": "fr", "done": 0, "total": 14})
    voices._fetch_voice("fr", voices.VOICES["fr"][0])
    assert voices.installed_tag("fr")
    assert {"topic": "voices", "by": None} in changes.wait(start, None, 0)[1], "heard with no account"
    assert {"topic": "voices", "by": None} in changes.wait(start, "alice", 0)[1]


def test_the_voices_topic_is_announced_when_a_voice_is_removed_or_a_setting_changes(british):
    start = changes.resume_from(None)
    assert voices.remove("piper:" + NORTHERN)
    assert {"topic": "voices", "by": None} in changes.wait(start, None, 0)[1]
    mid = changes.resume_from(None)
    voices.set_region("en", "GB")
    assert {"topic": "voices", "by": None} in changes.wait(mid, None, 0)[1]


# ── the sample route ──────────────────────────────────────────────────────


@pytest.fixture
def served(piper, monkeypatch):
    from http.server import ThreadingHTTPServer

    from zimi.http import ZimHandler

    monkeypatch.delenv("ZIMI_APPS", raising=False)
    real = urllib.request.urlopen

    def local_only(req, *a, **k):
        url = req if isinstance(req, str) else req.full_url
        assert url.startswith("http://127.0.0.1:"), "an outbound call: " + url
        return real(req, *a, **k)

    monkeypatch.setattr(urllib.request, "urlopen", local_only)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()


def _get(url):
    try:
        r = urllib.request.urlopen(url)
        return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def test_the_sample_route_answers_audio_for_an_offered_voice_and_404_for_the_rest(served, monkeypatch):
    monkeypatch.setenv("ZIMI_OFFLINE", "1")
    code, headers, body = _get(served + "/dictionary/voices/sample/piper:" + ALBA)
    assert code == 200 and headers["Content-Type"] == "audio/mp4"
    assert body[4:8] == b"ftyp" and len(body) > 4000
    assert "max-age=" in headers["Cache-Control"] and "public" in headers["Cache-Control"]
    for other in (
        "piper:nobody-medium", "piper:../../etc/passwd", "piper:%2e%2e%2f%2e%2e%2fsecret",
        "say:Samantha", "kokoro:nobody", "x", "piper:", "piper:" + ALBA + ".m4a",
    ):  # fmt: skip
        code, _h, _b = _get(served + "/dictionary/voices/sample/" + other)
        assert code == 404, other


def test_a_sample_asked_for_one_voice_is_said_by_that_voice(served, monkeypatch):
    """Hear on a Natural row says the sample in that row's speaker, not the
    person's pick; a voice the picker does not offer changes nothing."""
    monkeypatch.setattr(voices, "kokoro_command", lambda: ["kokoro-runner"])
    install("kokoro")
    asked = []

    def spy(text, lang, accent="", engine=None, limit=None, fetch=True, picks=None):
        asked.append(picks)
        return b"RIFF....WAVE"

    monkeypatch.setattr(voices, "speak", spy)
    base = served + "/dictionary/speak?sample=1&engine=kokoro&lang=en-GB&text=Hello&picks="
    mine = urllib.parse.quote(json.dumps({"en-GB": "kokoro:bf_emma"}))
    assert _get(base + mine + "&voice=kokoro:bm_george")[0] == 200
    assert asked[-1] == {"en-GB": "kokoro:bm_george"}
    assert _get(base + mine + "&voice=kokoro:af_heart")[0] == 200
    assert asked[-1] == {"en-GB": "kokoro:bf_emma"}, "an unoffered speaker leaves the pick alone"
    assert _get(served + "/dictionary/speak?engine=kokoro&lang=en-GB&text=Hello&voice=kokoro:bm_george")[0] == 200
    assert asked[-1] == {}, "only a sample may name the voice"


def test_the_voices_payload_follows_the_requesters_picks(served, monkeypatch):
    install("en-GB")
    install("en-GB", NORTHERN)
    monkeypatch.setattr(users, "request_data_owner", lambda handler: None)
    pick = json.dumps({"en-GB": "piper:" + NORTHERN})
    url = served + "/dictionary/voices?all=1&picks=" + urllib.request.quote(pick)
    got = json.loads(_get(url)[2])
    row = {t["tag"]: t for t in got["tags"]}["en-GB"]
    assert row["pick"] == "piper:" + NORTHERN and row["saying"] == "piper:" + NORTHERN
    plain = json.loads(_get(served + "/dictionary/voices?all=1")[2])
    assert {t["tag"]: t for t in plain["tags"]}["en-GB"]["pick"] is None
    assert plain["stamp"] != got["stamp"]
    # A signed-in person's own picks win over anything sent.
    voices_picks = {"en-GB": "piper:" + ALBA}
    monkeypatch.setattr(users, "request_data_owner", lambda handler: "alice")
    monkeypatch.setattr(voices, "person_picks", lambda name: voices_picks)
    got = json.loads(_get(url)[2])
    assert {t["tag"]: t for t in got["tags"]}["en-GB"]["pick"] == "piper:" + ALBA


def test_the_offline_voices_row_reads_installed_records_keyed_by_model_id(piper):
    """Ready for offline counts languages by each record's tag, never by its
    model id (Kokoro's id is no language), and sums the records' bytes."""
    from zimi import offline

    install("de")
    install(voices.KOKORO_TAG)
    have = voices.installed()
    assert set(have) == {"de_DE-thorsten-medium", voices.KOKORO_ID}, "keyed by model id"
    row = offline._voices_row("de")
    assert row["here"] and row["have_langs"] == ["de"]
    assert row["bytes"] == sum(r["bytes"] for r in have.values()) == 2
