"""The Dictionary's Say, spoken by the server (zimi/voices.py).

Pinned here:
  - Kokoro first, then Piper, then macOS ``say``, then espeak-ng, unless
    Manage chose another for the language; an accent asks first for an
    engine with that region's voice; no engine, no audio (404); a word asked
    of one engine is said by it or not at all.
  - The text is a word or a short phrase, reaches the engine on stdin and
    never a shell or its arguments, and the child is always reaped.
  - Audio is cached per engine and voice, and the cache keeps under its cap,
    oldest first.
  - Voices for Dictionary is Ask first / Automatically / Never, like the
    other things Zimi fetches; Never and ZIMI_OFFLINE refuse a download and
    take the Dictionary's download line away.
  - Removing a Piper voice falls back to the next engine at once and clears
    that voice's audio.
  - /dictionary/speak answers a range, as Safari asks for one.
  - Every pinned voice carries its licence and credit; non-commercial and
    unstated licences stay out; Chinese is Kokoro, then ``say``, then
    espeak-ng; removing Kokoro clears its model and audio; the desktop
    helper is found beside a frozen Zimi; Zimi never imports an engine.

A fake Piper (a script that writes a known WAV) stands in for the real one;
no test here reaches the network.

Run: pytest tests/test_voices.py -v
"""

from tests.kit_voices import RATE, REPO, _fake_build, bare, data, fake_piper, install  # noqa: E402,F401

import io
import json
import os
import stat
import sys
import threading
import time
import urllib.error
import urllib.request
import wave

import pytest

sys.path.insert(0, REPO)

import zimi.server as server  # noqa: E402
from zimi import outbound, voices  # noqa: E402









@pytest.fixture
def piper(data, monkeypatch):
    """The fake Piper as Zimi's Piper; no ``say`` and no espeak-ng."""
    monkeypatch.setenv(voices.PIPER_CMD_ENV, fake_piper(data))
    monkeypatch.setattr(voices, "kokoro_command", lambda: None)
    monkeypatch.setattr(voices, "_say_voices", lambda: {})
    monkeypatch.setattr(voices, "_espeak_voices", lambda: {})
    return data


def engines(monkeypatch, piper=None, say=None, espeak=None, kokoro=None):
    monkeypatch.setattr(voices, "_choices", {})  # none made, none read from disk
    monkeypatch.setattr(voices, "_piper_voices", lambda: piper or {})
    monkeypatch.setattr(voices, "_kokoro_voices", lambda: kokoro or {})
    monkeypatch.setattr(voices, "_say_voices", lambda: say or {})
    monkeypatch.setattr(voices, "_espeak_voices", lambda: espeak or {})


# ── which engine ──────────────────────────────────────────────────────────


def test_piper_comes_first_then_say_then_espeak(monkeypatch):
    engines(
        monkeypatch,
        piper={"en": {"US": "en-US"}},
        say={"en": {"US": "Samantha"}, "fr": {"FR": "Thomas"}},
        espeak={"en": {"US": "en-us"}, "fr": {"FR": "fr-fr"}, "mt": {"": "mt"}},
    )
    assert voices.choose("en") == ("piper", "en-US")
    assert voices.choose("fr") == ("say", "Thomas")
    assert voices.choose("mt") == ("espeak", "mt")
    assert voices.choose("xx") is None


def test_an_accent_asks_first_for_its_own_region(monkeypatch):
    engines(
        monkeypatch,
        piper={"en": {"US": "en-US"}},
        say={"en": {"GB": "Daniel", "US": "Samantha"}},
    )
    assert voices.choose("en", "GB") == (
        "say",
        "Daniel",
    ), "the region's voice, from a later engine"
    assert voices.choose("en", "US") == ("piper", "en-US")
    # No engine has the region: the language's first engine says it.
    assert voices.choose("en", "AU") == ("piper", "en-US")


def test_a_language_without_an_accent_is_said_in_its_home_region(monkeypatch):
    engines(
        monkeypatch,
        say={
            "en": {"GB": "Daniel", "US": "Samantha"},
            "pt": {"PT": "Joana", "BR": "Luciana"},
        },
    )
    assert voices.choose("en") == ("say", "Samantha")
    assert voices.choose("pt") == ("say", "Luciana")


def test_the_page_names_one_language_by_one_code(monkeypatch):
    engines(monkeypatch, espeak={"nb": {"": "nb"}, "zh": {"CN": "cmn", "HK": "yue"}})
    assert voices.choose("no") == ("espeak", "nb")
    assert voices.choose("zh-CN") == ("espeak", "cmn")
    assert voices.choose("zh-HK") == ("espeak", "yue")


def test_what_the_server_can_say(monkeypatch):
    engines(
        monkeypatch,
        piper={"en": {"US": "en-US"}},
        say={"en": {"GB": "Daniel"}, "fr": {"FR": "Thomas"}},
    )
    assert voices.can_say() == {
        "en": {"engine": "piper", "engines": ["piper", "say"], "regions": ["GB", "US"]},
        "fr": {"engine": "say", "engines": ["say"], "regions": ["FR"]},
    }


def test_installed_voices_need_piper_to_count(data, monkeypatch):
    install("fr")
    monkeypatch.setenv(voices.PIPER_CMD_ENV, "/nowhere/piper")
    assert voices._piper_voices() == {}
    voices._reset_for_tests()
    monkeypatch.setenv(voices.PIPER_CMD_ENV, fake_piper(data))
    assert voices._piper_voices() == {"fr": {"FR": "fr"}}


# ── the text ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "text, ok",
    [
        ("water", "water"),
        ("  ice   cream ", "ice cream"),
        ("x" * voices.TEXT_MAX, "x" * voices.TEXT_MAX),
        ("x" * (voices.TEXT_MAX + 1), None),
        ("", None),
        ("   ", None),
        ("bell\x07", None),
        ("a\x00b", None),
    ],
)
def test_text_is_a_word_or_a_short_phrase(text, ok):
    assert voices.clean_text(text) == ok


def test_a_sentence_may_be_longer_than_a_word():
    """Discover's quote of the day: up to SENTENCE_MAX, asked for as such."""
    quote = "x" * voices.SENTENCE_MAX
    assert voices.clean_text(quote) is None
    assert voices.clean_text(quote, voices.TEXT_LIMITS["sentence"]) == quote
    assert voices.clean_text(quote + "x", voices.SENTENCE_MAX) is None


@pytest.mark.parametrize(
    "lang, accent, ok",
    [
        ("en", "", True),
        ("en-US", "GB", True),
        ("zh-HK", "", True),
        ("gem-pro", "", True),
        ("en;rm -rf", "", False),
        ("", "", False),
        ("en", "G B", False),
        ("e", "", False),
    ],
)
def test_the_language_and_accent_are_codes(lang, accent, ok):
    assert voices.valid_lang(lang, accent) is ok


def test_the_text_reaches_the_engine_on_stdin_never_a_shell(piper, monkeypatch):
    install("en-US")
    seen = []
    real = voices.subproc.popen

    def spy(cmd, **kw):
        seen.append((list(cmd), kw))
        return real(cmd, **kw)

    monkeypatch.setattr(voices.subproc, "popen", spy)
    word = "$(touch pwned); `id` | water"
    body = voices.speak(word, "en")
    assert body and body[:4] == b"RIFF"
    ((cmd, kw),) = seen
    assert not kw.get("shell"), "never through a shell"
    assert all(word not in a for a in cmd), "never in the arguments"
    assert kw.get("stdin") is not None
    folder = voices._cache_dir("piper", "en_US-ljspeech-medium")
    (said,) = [f for f in os.listdir(folder) if f.endswith(".said")]
    with open(os.path.join(folder, said)) as f:
        assert f.read() == word, "the engine read the word, as it is, from stdin"
    assert not os.path.exists(os.path.join(os.getcwd(), "pwned"))


def test_an_engine_that_hangs_is_stopped_and_reaped(piper, monkeypatch):
    install("en-US")
    hang = os.path.join(str(piper), "hang")
    with open(hang, "w") as f:
        f.write("#!/bin/sh\nsleep 30\n")
    os.chmod(hang, 0o755)
    monkeypatch.setattr(voices, "piper_command", lambda: [hang])
    stopped = []
    real_stop = voices.subproc.stop
    monkeypatch.setattr(
        voices.subproc,
        "stop",
        lambda p, **kw: stopped.append(p) or real_stop(p, grace=1),
    )
    assert (
        voices._run(
            voices._command("piper", "en-US", str(piper / "x.wav")),
            "water",
            str(piper / "x.wav"),
            timeout=1,
        )
        is False
    )
    assert stopped and stopped[0].returncode is not None, "reaped"


# ── the cache ─────────────────────────────────────────────────────────────


def test_a_word_said_twice_is_made_once(piper, monkeypatch):
    install("en-US")
    runs = []
    real = voices._run
    monkeypatch.setattr(voices, "_run", lambda *a, **k: runs.append(a) or real(*a, **k))
    first = voices.speak("water", "en")
    again = voices.speak("water", "en")
    assert first == again and len(runs) == 1
    w = wave.open(io.BytesIO(first))
    assert w.getframerate() == RATE and w.getnframes() == RATE // 4


def test_the_cache_keeps_under_its_cap_oldest_first(data):
    folder = voices._cache_dir("say", "Samantha")
    os.makedirs(folder)
    for i in range(5):
        p = os.path.join(folder, "%d.wav" % i)
        with open(p, "wb") as f:
            f.write(b"x" * 1000)
        os.utime(p, (1000 + i, 1000 + i))
    voices._trim_cache(limit=2500)
    assert sorted(os.listdir(folder)) == ["3.wav", "4.wav"]


# ── no engine ─────────────────────────────────────────────────────────────


def test_no_engine_no_audio(data, monkeypatch):
    engines(monkeypatch)
    assert voices.speak("water", "en") is None


# ── the setting and downloads ─────────────────────────────────────────────


def test_voices_are_ask_first_by_default_and_listed(data):
    assert voices.POLICY.mode() == ("ask", None)
    row = {r["id"]: r for r in outbound.inventory()["rows"]}["voices"]
    assert row["state"] == "ask" and row["hosts"] == ["huggingface.co", "github.com"]
    assert outbound.SOURCES["voices"] == ("voices",)


def test_never_and_offline_refuse_a_download(piper, monkeypatch):
    fetched = []
    monkeypatch.setattr(voices, "_fetch_voice", lambda tag, pin=None: fetched.append(tag))
    voices.POLICY.set("never")
    assert voices.start_download("fr") == (False, "never")
    voices.POLICY.set("ask")
    monkeypatch.setenv("ZIMI_OFFLINE", "1")
    assert voices.POLICY.mode() == ("never", "offline")
    assert voices.start_download("fr") == (False, "never")
    assert {r["id"]: r for r in outbound.inventory()["rows"]}["voices"][
        "state"
    ] == "off"
    assert fetched == []


def test_the_env_var_wins(piper, monkeypatch):
    monkeypatch.setenv(voices.DOWNLOADS_ENV, "never")
    assert voices.POLICY.mode() == ("never", "env")
    assert voices.POLICY.set("auto") == (None, "env")


def test_ask_first_downloads_only_when_asked(piper, monkeypatch):
    fetched = []
    monkeypatch.setattr(
        voices.threading,
        "Thread",
        lambda target, args, **k: type(
            "T", (), {"start": lambda s: fetched.append(args[0])}
        )(),
    )
    voices.speak("eau", "fr")
    assert fetched == [], "saying a word fetches nothing under Ask first"
    assert voices.start_download("fr") == (True, None)
    assert fetched == ["fr"]
    voices._reset_for_tests()
    assert voices.start_download("xx") == (False, "unknown")
    assert voices.start_download(["fr"]) == (False, "unknown")
    assert voices.remove({"fr": 1}) is False


def test_automatically_fetches_a_languages_voice_when_a_word_is_said(
    piper, monkeypatch
):
    fetched = []
    monkeypatch.setattr(
        voices.threading,
        "Thread",
        lambda target, args, **k: type(
            "T", (), {"start": lambda s: fetched.append(args[0])}
        )(),
    )
    voices.POLICY.set("auto")
    voices.speak("Wasser", "de")
    assert fetched == ["de"]
    # Kokoro's languages fetch the one Kokoro download, where it can run.
    voices.speak("water", "en", "GB")
    assert fetched == ["de"], "no Kokoro runner here"
    monkeypatch.setattr(voices, "kokoro_command", lambda: ["kokoro-runner"])
    voices._download.clear()  # the stand-in thread never finished German
    voices.speak("water", "en", "GB")
    assert fetched == ["de", "kokoro"]


def test_a_download_lands_only_at_the_pinned_size(piper, monkeypatch):
    monkeypatch.setitem(
        voices.VOICES,
        "fr",
        (voices._piper("fr_FR-siwis-medium", 10, 4, "CC BY 4.0", "SIWIS"),),
    )
    bodies = {".onnx": b"0123456789", ".onnx.json": b"{}{}"}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_open(req, timeout, context=None):
        suffix = ".onnx.json" if req.full_url.endswith(".json") else ".onnx"
        assert req.full_url.startswith(
            voices.PIPER_BASE_URL + voices.PIPER_REVISION + "/fr/fr_FR/siwis/medium/"
        )
        return Resp(bodies[suffix])

    monkeypatch.setattr(voices.urllib.request, "urlopen", fake_open)
    voices._download.update({"tag": "fr", "done": 0, "total": 14})
    voices._fetch_voice("fr", voices.VOICES["fr"][0])
    assert voices.installed_tag("fr")["id"] == "fr_FR-siwis-medium"
    assert voices.downloading() == {}
    # Wrong size: nothing installed, nothing left behind.
    voices.remove("fr")
    bodies[".onnx"] = b"short"
    voices._download.update({"tag": "fr", "done": 0, "total": 14})
    voices._fetch_voice("fr", voices.VOICES["fr"][0])
    assert voices.installed_tag("fr") is None
    assert voices.downloading()["error"] == "fr" and voices.downloading()["tag"] is None
    assert not [f for f in os.listdir(voices._piper_dir()) if f.endswith(".part")]


def test_a_cancelled_download_leaves_nothing_and_no_error(piper, monkeypatch):
    """Cancel stops the fetch at its next chunk: no voice, no partial file,
    no failure to report, and the language can be fetched again."""
    monkeypatch.setitem(
        voices.VOICES,
        "fr",
        (voices._piper("fr_FR-siwis-medium", 10, 4, "CC BY 4.0", "SIWIS"),),
    )
    assert voices.cancel_download() is False, "nothing to cancel"

    class Resp:
        """Hands out one byte at a time; cancelled after the first."""

        def __init__(self):
            self.n = 0

        def read(self, _k):
            self.n += 1
            if self.n == 2:
                assert voices.cancel_download() is True
                assert voices.downloading() == {}, "cancelled is already gone"
            return b"0"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(
        voices.urllib.request, "urlopen", lambda req, timeout, context=None: Resp()
    )
    voices._download.update({"tag": "fr", "done": 0, "total": 14})
    voices._fetch_voice("fr", voices.VOICES["fr"][0])
    assert voices.installed_tag("fr") is None
    assert voices.downloading() == {}
    assert voices._download == {}, "free for the next download"
    assert not [f for f in os.listdir(voices._piper_dir()) if f.endswith(".part")]


def test_download_right_after_cancel_waits_for_the_old_one(piper, monkeypatch):
    """The cancelled fetch notices at its next chunk; a Download tapped in
    between waits for it instead of being refused as busy."""
    import time

    def fetch(tag, pin=None):
        while True:
            time.sleep(0.05)
            with voices._lock:
                if voices._download.get("cancel"):
                    voices._download.clear()
                    return

    monkeypatch.setattr(voices, "_fetch_voice", fetch)
    assert voices.start_download("fr") == (True, None)
    assert voices.cancel_download()
    assert voices.start_download("fr") == (True, None)
    assert voices.downloading()["tag"] == "fr"
    assert voices.cancel_download()
    voices._fetcher.join(5)


def test_removing_a_voice_falls_back_and_clears_its_audio(piper, monkeypatch):
    install("en-US")
    monkeypatch.setattr(voices, "_espeak_voices", lambda: {"en": {"US": "en-us"}})
    assert voices.speak("water", "en")
    cache = voices._cache_dir("piper", "en_US-ljspeech-medium")
    assert os.listdir(cache)
    assert voices.choose("en") == ("piper", "en-US")
    assert voices.remove("en-US") is True
    assert not os.path.exists(cache), "its audio went with it"
    assert voices.choose("en") == ("espeak", "en-us"), "the next engine, at once"
    assert not os.path.exists(
        os.path.join(voices._piper_dir(), "en_US-ljspeech-medium.onnx")
    )
    assert voices.remove("en-US") is False


def test_a_newer_pin_is_shown_never_fetched(piper, monkeypatch):
    install("fr")
    monkeypatch.setitem(
        voices.VOICES, "fr", (voices._piper("fr_FR-tom-medium", 1, 1, "CC0", "Tom"),)
    )
    row = {r["tag"]: r for r in voices.manage_payload()["voices"]}["fr"]
    assert row["installed"] and row["newer"]
    assert voices.choose("fr") == ("piper", "fr"), "the voice on disk still speaks"


def test_the_dictionary_line_follows_the_setting(piper, monkeypatch):
    """The page offers a clearer voice only where it could be fetched: Never
    and ZIMI_OFFLINE take every offer away, and so does a missing Piper."""
    assert "fr" in voices.page_payload()["offers"]
    install("fr")
    assert "fr" not in voices.page_payload()["offers"], "not for a voice already here"
    voices.POLICY.set("never")
    assert voices.page_payload()["offers"] == {}
    voices.POLICY.set("auto")
    assert voices.page_payload()["offers"]
    monkeypatch.setenv("ZIMI_OFFLINE", "1")
    assert voices.page_payload()["offers"] == {}
    monkeypatch.delenv("ZIMI_OFFLINE")
    voices._reset_for_tests()
    monkeypatch.setenv(voices.PIPER_CMD_ENV, "/nowhere/piper")
    assert voices.page_payload()["offers"] == {}


def test_pinned_voices_are_well_formed():
    for tag, pin in _all_pins():
        assert pin.engine in voices.DOWNLOADED, tag
        assert pin.name, tag
        assert pin.files and all(
            url.startswith("https://") and url.endswith(name) is not None and size > 0
            for name, url, size in pin.files
        ), tag
        if pin.engine == voices.PIPER:
            assert (
                voices._primary(tag) == voices._primary(pin.id.split("-")[0])
                or tag == "nb"
            ), tag
            assert pin.id.endswith("-medium") and pin.voice is None, tag
            onnx = [s for n, _u, s in pin.files if n.endswith(".onnx")]
            assert onnx and onnx[0] > 1e6, tag
            assert pin.files[1][1].startswith(
                voices.PIPER_BASE_URL + pin.revision + "/"
            ), tag
            assert pin.files[1][1] == voices._voice_url(pin.id, ".onnx", pin.revision)


# ── licences ──────────────────────────────────────────────────────────────


def _all_pins():
    """(tag, pin) for every pinned download."""
    return [(t, p) for t, pins in voices.VOICES.items() for p in pins]


def test_every_voice_carries_its_licence_and_credit(piper):
    """Eric: "Can we sort the licensing to cover all platforms and languages
    in some way??" Every pinned voice says its licence and whom to credit,
    and Manage shows the credit where the licence asks for it."""
    for tag, pin in _all_pins():
        assert pin.license and pin.credit, tag
        assert "NC" not in pin.license and "unknown" not in pin.license.lower(), tag
    payload = voices.manage_payload()
    rows = {r["tag"]: r for r in payload["voices"]}
    assert set(rows) == set(voices.VOICES), "one row per tag: its default voice"
    offered = {
        v["id"]: v for t in payload["tags"] for v in t["voices"] if v["kind"] != "say"
    }
    for tag, pin in _all_pins():
        got = rows[tag] if pin is voices.VOICES[tag][0] else None
        if got:
            assert got["voice"] == pin.id
            assert got["license"] == pin.license and got["credit"] == pin.credit
        if tag != voices.KOKORO_TAG:
            row = offered["piper:" + pin.id]
            assert row["license"] == pin.license and row["credit"] == pin.credit
            assert row["credit_required"] == voices.needs_credit(pin.license)
    for row in rows.values():
        assert row["credit_required"] == voices.needs_credit(row["license"])
    # The two voices Eric added, and Kokoro.
    assert voices.VOICES["it"][0].id == "it_IT-paola-medium"
    assert voices.VOICES["it"][0].license == "CC0" and not rows["it"]["credit_required"]
    assert voices.VOICES["hi"][0].id == "hi_IN-rohan-medium"
    assert rows["hi"]["credit_required"] and "IIT Madras" in rows["hi"]["credit"]
    kokoro = voices.VOICES[voices.KOKORO_TAG][0]
    assert kokoro.engine == voices.KOKORO and "hexgrad" in kokoro.credit
    assert kokoro.license == "Apache-2.0" and rows["kokoro"]["credit_required"]
    assert rows["fr"]["credit_required"] and rows["ca"]["credit_required"]
    assert not rows["de"]["credit_required"] and not rows["en-US"]["credit_required"]


def test_excluded_voices_stay_out():
    """Non-commercial and unstated licences never become a pin."""
    ids = {pin.id for _t, pin in _all_pins()}
    for vid in (
        "hi_IN-pratham-medium",
        "hi_IN-priyamvada-medium",
        "zh_CN-huayan-medium",
    ):
        assert vid in voices.EXCLUDED and vid not in ids
    assert not any("huayan" in i or "pratham" in i or "priyamvada" in i for i in ids)
    assert "ar" not in voices.VOICES, "Arabic keeps the basic voice"


def test_zimi_never_imports_a_speech_engine():
    """The GPL engines (and Kokoro, whose phonemizer loads espeak-ng) run as
    a separate program; voicehelper.py imports nothing of Zimi, so starting
    it never loads the server, and Zimi never imports it."""
    import ast

    engines = {"piper", "kokoro_onnx", "misaki", "espeakng_loader", "phonemizer"}

    def imported(path):
        tree = ast.parse(open(path, encoding="utf-8").read())
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module.split(".")[0])
        return names

    zimi_dir = os.path.join(REPO, "zimi")
    for name in os.listdir(zimi_dir):
        if name.endswith(".py") and name != voices.HELPER_SCRIPT:
            got = imported(os.path.join(zimi_dir, name))
            assert not got & engines, name
            assert "voicehelper" not in got, name
    assert "zimi" not in imported(os.path.join(zimi_dir, voices.HELPER_SCRIPT))


# ── Kokoro: one download, eight languages ─────────────────────────────────


def test_chinese_is_kokoro_then_say_then_espeak(monkeypatch):
    kokoro = {"zh": {"CN": "zh"}}
    say = {"zh": {"CN": "Tingting"}}
    espeak = {"zh": {"CN": "cmn"}}
    engines(monkeypatch, kokoro=kokoro, say=say, espeak=espeak)
    assert voices.choose("zh") == ("kokoro", "zh")
    assert voices.choose("zh-CN") == ("kokoro", "zh")
    engines(monkeypatch, say=say, espeak=espeak)
    assert voices.choose("zh") == ("say", "Tingting")
    engines(monkeypatch, espeak=espeak)
    assert voices.choose("zh") == ("espeak", "cmn")


def test_kokoro_speaks_through_its_runner_and_remove_clears_it(piper, monkeypatch):
    runner = fake_piper(piper)  # writes a WAV at -f, whatever else it is given
    monkeypatch.setattr(voices, "kokoro_command", lambda: [runner, "kokoro"])
    seen = []
    real = voices._run
    monkeypatch.setattr(
        voices,
        "_run",
        lambda cmd, text, out, **k: seen.append(cmd) or real(cmd, text, out, **k),
    )
    assert voices.choose("zh") is None
    install("kokoro")
    assert voices.choose("zh") == ("kokoro", "zh")
    said = {}
    for text, lang, speaker, code in (
        ("水", "zh", "zf_xiaobei", "zh"),
        ("water", "en", "af_heart", "en-us"),
        ("eau", "fr", "ff_siwis", "fr-fr"),
        ("água", "pt", "pf_dora", "pt-br"),
    ):
        body = voices.speak(text, lang)
        assert body and body[:4] == b"RIFF", lang
        cmd = seen[-1]
        assert cmd[:2] == [runner, "kokoro"]
        assert cmd[cmd.index("--voice") + 1] == speaker, lang
        assert cmd[cmd.index("--lang") + 1] == code, "espeak-ng's code, or misaki's"
        assert cmd[cmd.index("--model") + 1].endswith(voices.KOKORO_MODEL)
        assert text not in cmd, "the text goes on stdin"
        said[lang] = voices._cache_dir("kokoro", "kokoro-v1.0.int8-" + speaker)
        assert os.listdir(said[lang]), "cached per speaker"
    voices.speak("water", "en", "GB")
    assert seen[-1][seen[-1].index("--voice") + 1] == "bf_emma", "the UK accent"
    monkeypatch.setattr(voices, "_espeak_voices", lambda: {"zh": {"CN": "cmn"}})
    assert voices.remove("kokoro") is True
    assert not any(os.path.exists(c) for c in said.values()), "its audio went with it"
    folder = voices._engine_dir(voices.KOKORO)
    assert not os.path.exists(os.path.join(folder, voices.KOKORO_MODEL))
    assert not os.path.exists(os.path.join(folder, voices.KOKORO_VOICES))
    assert voices.choose("zh") == ("espeak", "cmn")
    assert voices.remove("kokoro") is False


def test_kokoro_is_offered_only_where_it_can_run(piper, monkeypatch):
    # A desktop build whose zimi-voice lacks Kokoro: nothing to set it up with.
    monkeypatch.setattr(voices, "_can_set_up", lambda: False)
    assert "zh" not in voices.page_payload()["offers"]
    assert voices.start_download("kokoro") == (False, "noengine")
    row = {r["tag"]: r for r in voices.manage_payload()["voices"]}["kokoro"]
    assert row["kind"] == "kokoro" and not row["runnable"]
    # Where Kokoro cannot run, Piper's voice is the offer for English.
    assert voices.page_payload()["offers"]["en"]["tag"] == "en-US"
    monkeypatch.setattr(voices, "kokoro_command", lambda: ["kokoro-runner"])
    offer = voices.page_payload()["offers"]["zh"]
    assert offer == {"tag": "kokoro", "bytes": 92361271 + 28214398}


def test_kokoro_comes_before_an_installed_piper_voice(piper, monkeypatch):
    """Kokoro beats Piper for its languages; Piper's English on disk still
    speaks while Kokoro is not here (Eric's ljspeech)."""
    runner = fake_piper(piper)
    install("en-US")
    assert voices.choose("en") == ("piper", "en-US"), "Piper, with no Kokoro"
    assert voices.speak("water", "en")
    monkeypatch.setattr(voices, "kokoro_command", lambda: [runner, "kokoro"])
    install("kokoro")
    assert voices.choose("en") == ("kokoro", "en-US")
    assert voices.choose("en", "GB") == ("kokoro", "en-GB")
    assert voices.choose("en", "US") == ("kokoro", "en-US")
    assert voices.choose("de") is None, "not one of Kokoro's"
    assert voices.can_say()["en"]["engines"] == ["kokoro", "piper"]


def test_kokoro_is_one_row_in_manage(piper, monkeypatch):
    monkeypatch.setattr(voices, "kokoro_command", lambda: ["kokoro-runner"])
    rows = voices.manage_payload()["voices"]
    kokoro = [r for r in rows if r["kind"] == "kokoro"]
    assert len(kokoro) == 1 and kokoro[0]["tag"] == "kokoro"
    assert kokoro[0]["langs"] == [
        "en-US",
        "en-GB",
        "es",
        "fr",
        "it",
        "pt-BR",
        "hi",
        "zh",
    ]
    assert kokoro[0]["bytes"] == 92361271 + 28214398 and kokoro[0]["runnable"]
    assert kokoro[0]["license"] == "Apache-2.0" and kokoro[0]["credit_required"]
    # Piper's voices for the same languages stay on offer beside it.
    tags = {r["tag"] for r in rows}
    assert {"en-US", "en-GB", "es-ES", "fr", "it", "pt-BR", "hi"} <= tags
    assert "zh" not in tags and "en" not in tags


def test_the_dictionary_offers_the_one_kokoro_download(piper, monkeypatch):
    """Every Kokoro language's line offers the same single download, never a
    Piper voice; other languages keep Piper's."""
    monkeypatch.setattr(voices, "kokoro_command", lambda: ["kokoro-runner"])
    offers = voices.page_payload()["offers"]
    for lang in ("en", "es", "fr", "it", "pt", "hi", "zh"):
        assert offers[lang] == {"tag": "kokoro", "bytes": 92361271 + 28214398}, lang
    assert offers["de"]["tag"] == "de"
    # A language a downloaded voice already says is offered nothing more.
    install("en-US")
    assert "en" not in voices.page_payload()["offers"]
    install("kokoro")
    offers = voices.page_payload()["offers"]
    assert not {"en", "es", "fr", "zh"} & set(offers) and offers["de"]["tag"] == "de"


def test_kokoro_downloaded_or_removed_is_a_new_address(piper, monkeypatch):
    monkeypatch.setattr(voices, "kokoro_command", lambda: ["kokoro-runner"])
    before = voices.page_payload()["stamp"]
    install("kokoro")
    during = voices.page_payload()["stamp"]
    assert during != before and "kokoro" in during
    voices.remove("kokoro")
    assert voices.page_payload()["stamp"] == before


def test_kokoro_installed_for_chinese_alone_is_the_one_download(piper, monkeypatch):
    """Before Kokoro said eight languages its record was Chinese's: the same
    model on disk is the one download now, and Remove takes it all."""
    monkeypatch.setattr(voices, "kokoro_command", lambda: ["kokoro-runner"])
    install("kokoro")
    folder = voices._engine_dir(voices.KOKORO)
    rec = voices._read_manifest(voices.KOKORO)[voices.KOKORO_ID]
    with open(os.path.join(folder, voices.MANIFEST), "w") as f:
        json.dump({"zh": dict(rec, voice="zf_xiaoxiao")}, f)
    have = voices.installed()
    assert list(have) == [voices.KOKORO_ID]
    assert have[voices.KOKORO_ID]["tag"] == "kokoro" and have[voices.KOKORO_ID]["voice"] is None
    row = {r["tag"]: r for r in voices.manage_payload()["voices"]}["kokoro"]
    assert row["installed"] and not row["newer"]
    assert voices.choose("en") == ("kokoro", "en-US")
    assert voices.remove("kokoro") is True and voices.installed() == {}


# ── which voice says a language: chosen in Manage ─────────────────────────


@pytest.fixture
def three(piper, monkeypatch):
    """English said by Kokoro, Piper and espeak-ng, all here."""
    monkeypatch.setattr(voices, "kokoro_command", lambda: [fake_piper(piper), "kokoro"])
    monkeypatch.setattr(voices, "_espeak_voices", lambda: {"en": {"US": "en-us"}})
    install("kokoro")
    install("en-US")
    return piper


def test_with_no_choice_the_best_here_says_it(three):
    assert voices.choices() == {}
    assert voices.choose("en") == ("kokoro", "en-US")
    picks = {c["lang"]: c for c in voices.manage_payload()["langs"]}
    assert picks["en"] == {
        "lang": "en",
        "engines": ["kokoro", "piper", "espeak"],
        "engine": "kokoro",
        "chosen": None,
        "regions": [
            {"region": "US", "here": True, "engines": ["kokoro", "piper", "espeak"], "tag": None, "bytes": 0},
            {"region": "GB", "here": True, "engines": ["kokoro"], "tag": None, "bytes": 0},
        ],
        "region": None,
        "pinned": True,
        "piper": None,
        "remove": "en-US",
    }
    assert picks["zh"]["engines"] == ["kokoro"], "one engine: a select of one"


def test_a_choice_overrides_the_order_and_is_saved(three):
    assert voices.set_choice("en", "piper") is True
    assert voices.choose("en") == ("piper", "en-US")
    assert voices.can_say()["en"]["engine"] == "piper"
    voices._reset_for_tests()  # read back from the prefs file
    assert voices.choices() == {"en": "piper"}
    assert voices.choose("en") == ("piper", "en-US")
    assert voices.choose("en", "GB") == ("kokoro", "en-GB"), "the accent's own voice"
    assert voices.set_choice("en", "espeak") and voices.choose("en") == (
        "espeak",
        "en-us",
    )
    # The best again, or none: no choice is kept.
    assert voices.set_choice("en", "kokoro") and voices.choices() == {}
    assert voices.set_choice("en", "say") is False, "no say here"
    assert voices.set_choice("de", "piper") is False
    assert voices.set_choice("../x", None) is False


def test_a_chosen_voice_removed_falls_back_to_the_best(three):
    voices.set_choice("en", "piper")
    voices.remove("en-US")
    assert voices.choose("en") == ("kokoro", "en-US")
    assert voices.can_say()["en"]["engine"] == "kokoro"
    picks = {c["lang"]: c for c in voices.manage_payload()["langs"]}
    assert picks["en"]["chosen"] is None and picks["en"]["engine"] == "kokoro"


def test_a_choice_is_a_new_address(three):
    before = voices.page_payload()["stamp"]
    voices.set_choice("en", "piper")
    after = voices.page_payload()["stamp"]
    assert after != before and "en=piper" in after
    voices.set_choice("en", None)
    assert voices.page_payload()["stamp"] == before


def test_a_word_asked_of_one_engine_is_said_by_it_or_not_at_all(three, monkeypatch):
    seen = []
    real = voices._run
    monkeypatch.setattr(
        voices,
        "_run",
        lambda cmd, text, out, **k: seen.append(cmd) or real(cmd, text, out, **k),
    )
    assert voices.speak("water", "en", engine="piper")
    assert "kokoro" not in seen[-1]
    assert voices.choose("en", engine="espeak") == ("espeak", "en-us")
    assert voices.speak("water", "en", engine="say") is None
    assert voices.speak("water", "en", engine="nonsense") is None
    assert voices.speak("water", "en")
    assert seen[-1][1] == "kokoro", "the default, as before"


def test_the_desktop_helper_is_found_beside_zimi(tmp_path, monkeypatch):
    """A frozen build runs Piper and Kokoro through zimi-voice beside its own
    executable; elsewhere voicehelper.py runs in Zimi's Python."""
    exe = ".exe" if os.name == "nt" else ""
    for name in ("Zimi" + exe, voices.HELPER_NAME + exe):
        p = tmp_path / name
        p.write_text("", encoding="utf-8")
        p.chmod(0o755)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / ("Zimi" + exe)))
    monkeypatch.delenv(voices.PIPER_CMD_ENV, raising=False)
    monkeypatch.setattr(voices.shutil, "which", lambda name: None)
    voices._reset_for_tests()
    helper = str(tmp_path / (voices.HELPER_NAME + exe))
    assert voices.helper_command() == [helper]
    assert voices.piper_command() == [helper, "piper"]
    assert voices.kokoro_command() == [helper, "kokoro"]
    os.remove(helper)
    voices._reset_for_tests()
    assert voices.piper_command() is None and voices.kokoro_command() is None
    monkeypatch.setattr(sys, "frozen", False)
    monkeypatch.setattr(voices, "_has_modules", lambda *names: True)
    voices._reset_for_tests()
    script = os.path.join(os.path.dirname(voices.__file__), voices.HELPER_SCRIPT)
    assert voices.kokoro_command() == [sys.executable, script, "kokoro"]
    voices._reset_for_tests()


def test_the_portable_spec_ships_the_helper_script_as_a_file():
    """#151: the voices venv's Python runs voicehelper.py as a script, and the portable
    build only had it inside the frozen archive. The path the code runs must be one the
    spec puts on disk: <bundle>/_internal/zimi/ is where the package's data files go."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = open(
        os.path.join(root, "packaging", "desktop", "zimi_portable.spec"), encoding="utf-8"
    ).read()
    assert "zimi/voicehelper.py'), 'zimi')" in spec
    assert os.path.isfile(os.path.join(root, "zimi", voices.HELPER_SCRIPT))
    smoke = open(os.path.join(root, ".github", "ci", "smoke_portable.sh"), encoding="utf-8").read()
    assert "_internal/zimi/voicehelper.py" in smoke


def test_a_frozen_build_without_the_script_has_no_runner(tmp_path, monkeypatch):
    """A venv Python is not handed a script path that is not there."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "zimi"))
    monkeypatch.setattr(voices, "_helper_script", lambda: str(tmp_path / "nope.py"))
    monkeypatch.setattr(voices, "_has_modules", lambda *names: True)
    voices._reset_for_tests()
    assert voices._runner(voices.PIPER) is None
    voices._reset_for_tests()


def test_the_portable_build_can_set_voices_up_with_the_machines_python(
    tmp_path, monkeypatch
):
    script = tmp_path / "voicehelper.py"
    script.write_text("", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "zimi"))
    monkeypatch.setattr(voices, "_helper_script", lambda: str(script))
    monkeypatch.delenv(voices.PIPER_CMD_ENV, raising=False)
    monkeypatch.setattr(
        voices.shutil,
        "which",
        lambda name: "/usr/bin/python3" if name == "python3" else None,
    )
    voices._reset_for_tests()
    plan = voices._setup_plan()
    assert plan.python == "/usr/bin/python3" and plan.engines == (voices.PIPER,)
    assert voices._can_set_up()
    voices._reset_for_tests()
    # No Python and no uv: say so, never a silent nothing.
    monkeypatch.setattr(voices.shutil, "which", lambda name: None)
    assert not voices._can_set_up()
    assert "Python 3 or uv" in voices.setup_problem()
    voices._reset_for_tests()


def test_a_noexec_mount_is_found_and_named(tmp_path, monkeypatch):
    """#151: numpy 'failed to map segment' is what a noexec mount gives."""

    class Stat:
        f_flag = voices.NOEXEC_FLAG | 1

    monkeypatch.setattr(voices.os, "statvfs", lambda p: Stat(), raising=False)
    monkeypatch.setattr(voices, "_mount_of", lambda p: "/mnt/usbdisk2")
    assert (
        voices.noexec_mount(str(tmp_path / "zims" / ".zimi" / "tools" / "voices"))
        == "/mnt/usbdisk2"
    )
    Stat.f_flag = 1
    assert voices.noexec_mount(str(tmp_path)) is None
    monkeypatch.setattr(
        voices.os, "statvfs", lambda p: (_ for _ in ()).throw(OSError("gone"))
    )
    assert voices.noexec_mount(str(tmp_path)) is None


def test_a_noexec_data_dir_refuses_the_download_with_the_mount_named(
    tmp_path, monkeypatch
):
    monkeypatch.delenv(voices.PIPER_CMD_ENV, raising=False)
    monkeypatch.setattr(voices, "noexec_mount", lambda p: "/mnt/usbdisk2")
    monkeypatch.setattr(voices, "runtime", lambda engine: None)
    monkeypatch.setattr(voices, "_usable", lambda engine: True)
    voices._reset_for_tests()
    msg = voices.setup_problem()
    assert "/mnt/usbdisk2" in msg and "noexec" in msg and "--data-dir" in msg
    tag = next(iter(voices.VOICES))
    assert voices.start_download(tag) == (False, "blocked")
    voices._reset_for_tests()


# ── over HTTP ─────────────────────────────────────────────────────────────


@pytest.fixture
def served(piper, monkeypatch):
    from http.server import ThreadingHTTPServer

    from zimi.http import ZimHandler

    monkeypatch.delenv("ZIMI_APPS", raising=False)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()


def _get(url, headers=None):
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}))
        return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def test_cancel_over_http_answers_the_list(served):
    """POST /manage/voices/cancel: the download in flight is gone from the
    answer at once, and with nothing in flight it is harmless."""

    def post():
        req = urllib.request.Request(
            served + "/manage/voices/cancel",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        r = urllib.request.urlopen(req)
        return r.status, json.loads(r.read())

    code, got = post()
    assert code == 200 and got["downloading"] == {} and got["voices"]
    voices._download.update({"tag": "fr", "done": 1, "total": 10})
    code, got = post()
    assert code == 200 and got["downloading"] == {}
    assert voices._download.get("cancel") is True
    voices._reset_for_tests()


def test_the_servers_voice_switch_clears_the_cache_and_other_modes_keep_it(served, monkeypatch):
    """Voices off for the server (the download setting at Never) clears what was said;
    Ask first and Automatically leave it."""
    monkeypatch.delenv(voices.DOWNLOADS_ENV, raising=False)

    def post(mode):
        req = urllib.request.Request(
            served + "/manage/voices",
            data=json.dumps({"mode": mode}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        return urllib.request.urlopen(req).status

    def keep_one():
        folder = voices._cache_dir("piper", "en_US-x")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "a.wav"), "wb") as f:
            f.write(b"x" * 10)

    keep_one()
    assert post("auto") == 200 and voices.cache_info()["count"] == 1
    assert post("ask") == 200 and voices.cache_info()["count"] == 1
    assert post("never") == 200 and voices.cache_info()["count"] == 0
    voices._reset_for_tests()


def test_speak_answers_a_wav_a_range_and_a_404(served):
    install("en-US")
    code, headers, body = _get(served + "/dictionary/speak?text=water&lang=en")
    assert (
        code == 200 and headers["Content-Type"] == "audio/wav" and body[:4] == b"RIFF"
    )
    assert headers["Accept-Ranges"] == "bytes"
    code, headers, part = _get(
        served + "/dictionary/speak?text=water&lang=en", {"Range": "bytes=0-1"}
    )
    assert (
        code == 206
        and part == b"RI"
        and headers["Content-Range"] == "bytes 0-1/%d" % len(body)
    )
    assert _get(served + "/dictionary/speak?text=eau&lang=fr")[0] == 404
    assert _get(served + "/dictionary/speak?text=&lang=en")[0] == 400
    assert _get(served + "/dictionary/speak?text=" + "x" * 200 + "&lang=en")[0] == 400
    # A sentence (Discover's quote) is said when asked for as one; a kind
    # that is none is refused.
    quote = "%20".join(["words"] * 30)
    assert _get(served + "/dictionary/speak?text=" + quote + "&lang=en")[0] == 400
    code, headers, body = _get(
        served + "/dictionary/speak?text=" + quote + "&lang=en&kind=sentence"
    )
    assert code == 200 and body[:4] == b"RIFF"
    assert _get(served + "/dictionary/speak?text=water&lang=en&kind=essay")[0] == 400
    code, _h, body = _get(served + "/dictionary/voices")
    got = json.loads(body)
    assert (
        got["langs"]["en"]["engine"] == "piper"
        and got["langs"]["en"]["engines"] == ["piper"]
        and got["mode"] == "ask"
        and "fr" in got["offers"]
    )
    # One engine asked for: that one, or 404; a name that is no engine, 400.
    assert _get(served + "/dictionary/speak?text=water&lang=en&engine=piper")[0] == 200
    assert _get(served + "/dictionary/speak?text=water&lang=en&engine=espeak")[0] == 404
    assert _get(served + "/dictionary/speak?text=water&lang=en&engine=rm")[0] == 400


def test_why_a_setup_failed_is_the_admins_to_read(served, monkeypatch):
    """A failed set-up's reason can quote pip or a path: a reader sees that it failed, an admin sees why."""
    from zimi import users

    monkeypatch.setattr(voices, "_download", {"error": "en-US", "reason": "pip: /home/someone/.local failed"})
    monkeypatch.setattr(users, "_request_is_admin", lambda handler: False)
    for path in ("/dictionary/voices", "/dictionary/voices?all=1"):
        got = json.loads(_get(served + path)[2])
        assert got["can_change"] is False and got["downloading"] == {"error": "en-US"}, path
    monkeypatch.setattr(server, "ZIMI_MANAGE", True)
    monkeypatch.setattr(users, "_request_is_admin", lambda handler: True)
    got = json.loads(_get(served + "/dictionary/voices?all=1")[2])
    assert got["can_change"] is True and got["downloading"]["reason"].startswith("pip:")


def test_a_choice_over_http(served, monkeypatch):
    install("en-US")
    monkeypatch.setattr(voices, "_espeak_voices", lambda: {"en": {"US": "en-us"}})

    def post(body):
        req = urllib.request.Request(
            served + "/manage/voices/choose",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            r = urllib.request.urlopen(req)
            return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, None

    code, got = post({"lang": "en", "engine": "espeak"})
    picks = {c["lang"]: c for c in got["langs"]}
    assert code == 200 and picks["en"]["engine"] == "espeak"
    assert post({"lang": "en", "engine": "say"})[0] == 409
    assert post({"lang": "en", "engine": None})[0] == 200 and voices.choices() == {}


def test_a_voice_downloaded_is_a_new_address_for_every_word(piper):
    """Eric, 2026-10-03: English downloaded "but it's still robotic": the
    phone kept the word's audio from the basic voice at the same address.
    The page puts the voices on disk in every word's address."""
    before = voices.page_payload()["stamp"]
    install("fr")
    after = voices.page_payload()["stamp"]
    assert before != after and "fr" in after


# ── the warm worker ───────────────────────────────────────────────────────
# A fake ``voicehelper.py serve``: the protocol, a WAV for each word, and a
# log of each start (its pid) and each load, beside it.
FAKE_SERVE = """import json, os, sys, time, wave
log = os.path.join(os.path.dirname(os.path.abspath(__file__)), "serve.log")
def note(s):
    with open(log, "a") as f:
        f.write(s + "\\n")
note("start %d" % os.getpid())
for line in sys.stdin:
    req = json.loads(line)
    text = req.get("text")
    if text is None:
        note("warm " + req["model"])
    elif text == "hang":
        time.sleep(30)
    elif text == "fail":
        print(json.dumps({"ok": False, "error": "no"}), flush=True)
        continue
    else:
        w = wave.open(req["out"], "wb")
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(b"\\x10\\x00" * 4000)
        w.close()
        note("said " + text)
    print(json.dumps({"ok": True}), flush=True)
"""


@pytest.fixture
def worker(piper, monkeypatch):
    """Piper's warm worker, the fake; yields its log's lines."""
    script = os.path.join(str(piper), "serve.py")
    with open(script, "w") as f:
        f.write(FAKE_SERVE)
    cmd = [sys.executable, script, "serve", "piper"]
    monkeypatch.setattr(
        voices, "_worker_command", lambda e: cmd if e == voices.PIPER else None
    )
    install("en-US")

    def log():
        try:
            with open(os.path.join(str(piper), "serve.log")) as f:
                return f.read().split("\n")[:-1]
        except OSError:
            return []

    yield log
    voices._stop_workers()


def _starts(log):
    return [line for line in log() if line.startswith("start")]


def test_the_worker_is_reused_restarted_when_killed_and_stopped_when_idle(
    worker, monkeypatch
):
    runs = []
    monkeypatch.setattr(voices, "_run", lambda *a, **k: runs.append(a) or False)
    for word in ("water", "fire", "earth"):
        assert voices.speak(word, "en")[:4] == b"RIFF"
    assert len(_starts(worker)) == 1 and runs == [], "one worker said all three"
    w = voices._workers[voices.PIPER]
    w.proc.kill()
    w.proc.wait()
    assert voices.speak("air", "en")[:4] == b"RIFF", "started again"
    assert len(_starts(worker)) == 2
    proc = w.proc
    assert voices._reap_idle(now=w.used + voices.WORKER_IDLE_S - 1) is True
    assert w.alive(), "not yet idle long enough"
    # A second past the line: (used + 600) - used can come out 599.99999.
    assert voices._reap_idle(now=w.used + voices.WORKER_IDLE_S + 1) is False
    assert w.proc is None and proc.returncode is not None, "stopped and reaped"
    assert voices.speak("stone", "en")[:4] == b"RIFF", "and back on the next word"
    assert worker()[-1] == "said stone" and len(_starts(worker)) == 3


def test_a_worker_that_hangs_is_stopped_and_the_word_is_busy(worker, monkeypatch):
    monkeypatch.setattr(voices, "SYNTH_TIMEOUT_S", 1)
    voices.speak("water", "en")
    w = voices._workers[voices.PIPER]
    with pytest.raises(voices.Busy):
        voices.speak("hang", "en")
    assert w.proc is None, "stopped: its late answer would go to the next word"
    assert voices.said("hang", "en") == {"made": False, "failed": False}
    with pytest.raises(voices.Failed):
        voices.speak("fail", "en")
    assert voices.said("fail", "en") == {"made": False, "failed": True}
    assert voices.speak("water", "en")[:4] == b"RIFF"
    assert voices.said("water", "en") == {"made": True, "failed": False}


def test_a_helper_with_no_serve_mode_says_each_word_afresh(piper, monkeypatch):
    """An older zimi-voice beside a newer Zimi: the worker never answers,
    and every word runs the engine as before."""
    install("en-US")
    monkeypatch.setattr(
        voices,
        "_worker_command",
        lambda e: [sys.executable, "-c", "import sys; sys.exit('usage')"],
    )
    assert voices.speak("water", "en")[:4] == b"RIFF"
    assert voices._workers[voices.PIPER].serves is False
    assert voices._worker(voices.PIPER) is None
    assert voices.speak("fire", "en")[:4] == b"RIFF"
    voices._stop_workers()


def test_a_queue_waits_and_one_more_is_busy_never_missing(piper, monkeypatch):
    install("en-US")
    monkeypatch.setattr(voices, "SYNTH_WAIT_S", 0.2)
    with voices._synth_locks[voices.PIPER]:  # a word being said
        with pytest.raises(voices.Busy):
            voices.speak("water", "en")  # waited its turn, too long
        monkeypatch.setitem(
            voices._synth_slots, voices.PIPER, threading.BoundedSemaphore(1)
        )
        voices._synth_slots[voices.PIPER].acquire()
        with pytest.raises(voices.Busy):
            voices.speak("fire", "en")  # the queue is full: told at once
        voices._synth_slots[voices.PIPER].release()
    # Another engine's full queue (a stalled Natural and its waiters) does not turn this one away.
    other = next(e for e in voices.ENGINES if e != voices.PIPER)
    monkeypatch.setitem(voices._synth_slots, other, threading.BoundedSemaphore(1))
    voices._synth_slots[other].acquire()
    try:
        assert (
            voices.speak("earth", "en")[:4] == b"RIFF"
        ), "a full queue for another voice is not this one's"
    finally:
        voices._synth_slots[other].release()
    assert voices.speak("water", "en")[:4] == b"RIFF", "then said"
    engines(monkeypatch)
    assert voices.speak("water", "en") is None, "no engine: no voice"


def test_busy_is_503_and_missing_is_404_over_http(served, monkeypatch):
    install("en-US")
    real = voices.speak

    def busy(text, lang, *a, **k):
        if voices.choose(lang) is None:
            return real(text, lang, *a, **k)
        raise voices.Busy("queue full")

    monkeypatch.setattr(voices, "speak", busy)
    code, headers, _ = _get(served + "/dictionary/speak?text=water&lang=en")
    assert code == 503 and headers["Retry-After"] == str(voices.RETRY_AFTER_S)
    assert "no-store" in headers["Cache-Control"]
    code, _h, body = _get(served + "/dictionary/speak?text=water&lang=en&check=1")
    assert code == 200 and json.loads(body) == {"made": False, "failed": False}
    assert _get(served + "/dictionary/speak?text=eau&lang=fr")[0] == 404
    assert _get(served + "/dictionary/speak?text=eau&lang=fr&check=1")[0] == 404

    def failed(*a, **k):
        raise voices.Failed("piper")

    monkeypatch.setattr(voices, "speak", failed)
    assert _get(served + "/dictionary/speak?text=water&lang=en")[0] == 500


def test_prewarm_loads_once_and_downloads_nothing(worker, monkeypatch):
    voices.POLICY.set("auto")  # a word said would fetch French's voice
    started = []
    monkeypatch.setattr(voices, "start_download", lambda tag: started.append(tag))
    try:
        assert voices.warm(["en", "fr", "xx", "not a tag", 7]) == ["piper"]
        w = voices._workers[voices.PIPER]
        for _ in range(200):
            if not w.warming:
                break
            threading.Event().wait(0.05)
        model = voices._request(voices.PIPER, "en-US")["model"]
        assert [x for x in worker() if x.startswith("warm")] == ["warm " + model]
        assert voices.warm(["en"]) == [], "already loaded: nothing"
        assert voices.speak("water", "en")[:4] == b"RIFF"
        assert len(_starts(worker)) == 1, "the word went to the loaded worker"
        assert started == [] and voices.downloading() == {}, "nothing fetched"
    finally:
        voices.POLICY.set("ask")


def test_prewarm_over_http(served, monkeypatch):
    asked = []
    monkeypatch.setattr(
        voices,
        "warm",
        lambda langs, engine=None: asked.append((langs, engine)) or ["piper"],
    )

    def post(body):
        req = urllib.request.Request(
            served + "/dictionary/voices/warm",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            r = urllib.request.urlopen(req)
            return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, None

    assert post({"langs": ["en"]}) == (200, {"warming": ["piper"], "saying": 0})
    assert asked == [(["en"], None)]
    assert post({"langs": "en"})[0] == 400
    # Read aloud warms the voice that will read, which may not be the
    # server's own pick (Natural too slow here, so Clear reads).
    assert post({"langs": ["en"], "engine": "piper"})[0] == 200
    assert asked[-1] == (["en"], "piper")
    assert post({"langs": ["en"], "engine": "nope"})[0] == 400


def test_the_helper_answers_line_by_line_until_stdin_ends():
    """voicehelper.py serve: a bad request is an answer, not the end; the
    end of stdin ends it; nothing but answers on stdout."""
    import subprocess

    from zimi import voicehelper

    script = voicehelper.__file__
    proc = subprocess.run(
        [sys.executable, script, "serve", "piper"],
        input=b"not json\n\n{}\n",
        capture_output=True,
        timeout=60,
    )
    answers = [json.loads(x) for x in proc.stdout.decode().splitlines()]
    assert proc.returncode == 0 and len(answers) == 2, proc.stderr
    assert all(a["ok"] is False and a["error"] for a in answers)
    bad = subprocess.run(
        [sys.executable, script, "serve", "nope"], capture_output=True, timeout=60
    )
    assert bad.returncode != 0 and b"usage" in bad.stderr


def test_a_pages_words_are_said_ahead_into_the_cache(piper, monkeypatch):
    """Eric, 2026-10-03: "Natural sounds great but takes forever". The page
    has its words said as it opens; a tap then finds them made. Capped,
    and a word that can't be said is skipped (of the first three asked)."""
    said = []
    monkeypatch.setattr(
        voices, "speak", lambda t, l, a="", engine=None: said.append((t, l, engine))
    )
    monkeypatch.setattr(
        voices.threading,
        "Thread",
        lambda target, args, **k: type(
            "T", (), {"start": lambda self: target(*args)}
        )(),
    )
    n = voices.presay(
        [
            {"text": "water", "lang": "en"},
            {"text": "eau", "lang": "fr", "engine": "piper"},
            {"text": "", "lang": "en"},
            {"text": "a", "lang": "en"},
            {"text": "b", "lang": "en"},
        ]
    )
    assert n == 2 and said == [("water", "en", None), ("eau", "fr", "piper")], said


# ── Settings' rows: versions and the sample sentence ──────────────────────


def test_each_engine_here_names_its_version_once(piper, monkeypatch, tmp_path):
    """Settings lists each engine with its version: Piper's package and its
    voices' pinned revision, Kokoro's package and model, espeak-ng's own
    word for itself, macOS for ``say``. Found once and kept."""
    runner = fake_piper(tmp_path)
    monkeypatch.setattr(voices, "kokoro_command", lambda: [runner, "kokoro"])
    monkeypatch.setattr(voices, "_say_voices", lambda: {"en": {"US": "Ava"}})
    asked = []
    monkeypatch.setattr(
        voices,
        "_package_versions",
        lambda: asked.append(1) or {"piper-tts": "1.3.0", "kokoro-onnx": "0.4.9"},
    )
    espeak = tmp_path / "espeak-ng"
    espeak.write_text(
        "#!/bin/sh\necho 'eSpeak NG text-to-speech: 1.51  Data at: /x'\n",
        encoding="utf-8",
    )
    espeak.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setattr("platform.mac_ver", lambda: ("15.6", ("", "", ""), ""))
    got = voices.versions()
    assert got["piper"] == "Piper 1.3.0, voices " + voices.PIPER_REVISION
    assert got["kokoro"] == "kokoro-onnx 0.4.9, " + voices.KOKORO_ID
    assert got["say"] == "macOS 15.6"
    assert got["espeak"] == "eSpeak NG 1.51"
    voices.versions()
    assert asked == [1], "asked once, then kept"
    assert voices.manage_payload()["versions"] == got


def test_the_helper_prints_its_versions_as_json():
    import subprocess

    out = subprocess.run(
        [sys.executable, os.path.join(REPO, "zimi", "voicehelper.py"), "versions"],
        capture_output=True,
        timeout=30,
    )
    assert out.returncode == 0 and isinstance(json.loads(out.stdout), dict)


def test_a_sample_sentence_is_said_under_its_own_cap(served):
    """Settings' Hear says a sentence: sample=1 lifts the word's cap to
    SAMPLE_MAX for that request alone, and the sentence is cached by text
    like any word."""
    from urllib.parse import quote

    install("en-US")
    sentence = "Some dictionary words are: water, river, ocean, island, lighthouse."
    assert voices.TEXT_MAX < len(sentence) <= voices.SAMPLE_MAX
    url = served + "/dictionary/speak?lang=en&text=" + quote(sentence)
    assert _get(url)[0] == 400
    code, _h, body = _get(url + "&sample=1")
    assert code == 200 and body[:4] == b"RIFF"
    assert voices.said(sentence, "en", limit=voices.SAMPLE_MAX)["made"]
    too_long = (
        served
        + "/dictionary/speak?lang=en&sample=1&text="
        + "x" * (voices.SAMPLE_MAX + 1)
    )
    assert _get(too_long)[0] == 400


# ── a pip or uv install sets the engines up itself ─────────────────────────






def test_a_python_install_without_engines_sets_them_up_on_the_first_download(
    bare, monkeypatch
):
    """#113: a uv install had no Piper or Kokoro, so nothing was offered and
    Automatically fetched nothing. The first download now installs them."""
    from zimi import importer

    calls = []
    monkeypatch.setattr(importer, "build_venv", _fake_build(calls))
    assert voices.piper_command() is None
    assert "fr" in voices.page_payload()["offers"], "offered with no engine yet"
    assert voices.start_download("fr")[0]
    voices._fetcher.join(10)
    assert calls == [list(voices.ENGINE_REQUIREMENTS)]
    assert voices.installed_tag("fr")["id"] == "fr_FR-siwis-medium"
    assert voices.downloading() == {}
    venv = voices.engines_dir()
    assert voices.piper_command() == [
        importer._venv_bin(venv, "python"),
        os.path.join(os.path.dirname(voices.__file__), voices.HELPER_SCRIPT),
        "piper",
    ]
    # Set up once: the next voice uses the engines already there.
    assert voices.remove("fr")
    assert voices.start_download("fr")[0]
    voices._fetcher.join(10)
    assert len(calls) == 1


def test_with_no_python_kokoro_runs_on_the_venv_is_piper_alone(bare, monkeypatch):
    """kokoro-onnx stops at Python 3.13: on a 3.14 with no older Python
    about, Piper is set up and Kokoro is not offered."""
    from zimi import importer

    calls = []
    monkeypatch.setattr(voices, "_kokoro_python", lambda: None)
    monkeypatch.setattr(importer, "build_venv", _fake_build(calls))
    assert (
        voices.page_payload()["offers"]["en"]["tag"] == "en-US"
    ), "Piper's, not Kokoro's"
    assert voices.start_download("kokoro") == (False, "noengine")
    assert voices.start_download("fr")[0]
    voices._fetcher.join(10)
    assert calls == [list(voices.PIPER_REQUIREMENTS)]
    assert voices.piper_command() and voices.kokoro_command() is None
    assert voices.start_download("kokoro") == (False, "noengine")


def test_with_uv_and_no_older_python_uv_brings_one_for_both_engines(bare, monkeypatch):
    """A uv install on Python 3.14 (#113): uv makes the venv with its own
    Python 3.12, so Kokoro is offered too, its size counting the engines."""
    from zimi import importer

    calls = []
    build = _fake_build(calls)
    monkeypatch.setattr(voices, "_kokoro_python", lambda: None)
    monkeypatch.setattr(
        voices.shutil, "which", lambda name: "/bin/uv" if name == "uv" else None
    )
    monkeypatch.setattr(importer, "build_venv", build)
    offer = voices.page_payload()["offers"]["en"]
    assert offer["tag"] == "kokoro"
    assert (
        offer["bytes"]
        == voices._bytes("kokoro") + voices.ENGINES_BYTES + voices.UV_PYTHON_BYTES
    )
    assert voices.start_download("fr")[0]
    voices._fetcher.join(10)
    assert (build.uv, build.python) == ("/bin/uv", voices.UV_PYTHON)
    assert calls == [list(voices.ENGINE_REQUIREMENTS)]
    assert voices.kokoro_command() and voices.piper_command()
    assert voices.page_payload()["offers"]["en"]["bytes"] == voices._bytes(
        "kokoro"
    ), "set up: the voice alone"


def test_engines_that_will_not_install_fail_the_download_and_leave_nothing(
    bare, monkeypatch
):
    from zimi import importer

    monkeypatch.setattr(importer, "build_venv", _fake_build([], ok=False))
    assert voices.start_download("fr")[0]
    voices._fetcher.join(10)
    assert voices.downloading()["error"] == "fr" and voices.downloading()["tag"] is None
    assert voices.installed_tag("fr") is None
    assert voices.piper_command() is None


def test_never_sets_nothing_up(bare, monkeypatch):
    from zimi import importer

    calls = []
    monkeypatch.setattr(importer, "build_venv", _fake_build(calls))
    monkeypatch.setenv("ZIMI_OFFLINE", "1")
    assert voices.start_download("fr") == (False, "never")
    assert calls == []


def test_the_engine_pins_agree_everywhere():
    """The venv Zimi sets up, the voices extra and the Docker image install
    the same engines."""
    import re
    import tomllib

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "pyproject.toml"), "rb") as f:
        extra = tomllib.load(f)["project"]["optional-dependencies"]["voices"]
    assert tuple(extra) == voices.ENGINE_REQUIREMENTS
    with open(os.path.join(root, "Dockerfile"), encoding="utf-8") as f:
        installs = [ln for ln in f if ln.startswith("RUN pip install")]
    docker = {pin for ln in installs for pin in re.findall(r'"([^"]+)"', ln)}
    # The add-ons image carries none of the big parts: the voice engines are set up on demand into the data folder, so the
    # image must NOT install them (the pins above are the venv's and the extra's).
    assert not (set(voices.ENGINE_REQUIREMENTS) & docker)


def test_a_cancel_during_setup_stops_pip_and_leaves_nothing(bare, monkeypatch):
    """Cancel during first-time setup used to wait out the whole install
    (about 77 s) before it was honoured. Every line pip prints is now a
    checkpoint: the command is stopped and the half-built venv removed."""
    from zimi import importer

    ran = []

    def run(cmd, say):
        os.makedirs(voices.engines_dir(), exist_ok=True)
        ran.append(cmd)
        say("Collecting piper-tts")
        voices.cancel_download()
        say("Collecting kokoro-onnx")  # raises: the cancel is seen here
        raise AssertionError("pip ran on after the cancel")

    monkeypatch.setattr(importer, "_run_stream", run)
    assert voices.start_download("fr")[0]
    voices._fetcher.join(10)
    assert len(ran) == 1, "the install command never started"
    assert not os.path.exists(voices.engines_dir())
    assert voices.downloading() == {} and voices.installed_tag("fr") is None
    assert voices.piper_command() is None


# ── how fast each engine is here ──────────────────────────────────────────

SENTENCE = "Water boils at a lower temperature high in the mountains."
READING = [
    "Water boils at about 100 °C (212 °F) at sea level.",
    SENTENCE,
    "Keep the pot covered: a lid saves fuel.",
]


def test_a_sentence_read_aloud_is_timed_and_a_word_is_not(piper, monkeypatch):
    install("en-US")
    monkeypatch.setattr(
        voices, "RTF_MIN_AUDIO_S", 0.1
    )  # the stand-in says a quarter second
    voices.speak("water", "en")
    assert voices.timings() == {}, "a Dictionary word is mostly start-up"
    voices.speak(SENTENCE, "en", limit=voices.SENTENCE_MAX)
    got = voices.timings()["piper"]
    assert got["n"] == 1 and got["first_s"] > 0 and got["rtf"] > 0
    assert "cold_s" not in got, "an engine run afresh each time is never cold"


def test_timings_are_a_moving_average_and_a_test_replaces_them(data):
    voices._note_timing("piper", 1.0, 0, 50, cold=False)
    voices._note_timing("piper", 2.0, 0, 50, cold=False)
    assert voices.timings()["piper"]["first_s"] == 1.3
    voices._note_timing("piper", 5.0, 0, 50, cold=True)
    voices._note_timing("piper", 0.5, 0, 50, cold=False, weight=1.0)
    got = voices.timings()["piper"]
    assert got["first_s"] == 0.5 and got["cold_s"] == 5.0 and got["n"] == 4
    voices._note_timing("piper", 9.0, 0, voices.FIRST_CHARS_MAX + 1, cold=False)
    assert (
        voices.timings()["piper"]["first_s"] == 0.5
    ), "only a first chunk's length counts"


def test_timings_outlive_a_restart_and_start_over_on_a_new_fingerprint(
    data, monkeypatch
):
    monkeypatch.setattr(voices, "_fingerprint", lambda: "this-machine")
    voices._note_timing("kokoro", 2.0, 4.0, 200, cold=False)
    voices._flush_timings()  # what exit does
    voices._reset_for_tests()  # a restart: read back from disk
    assert voices.timings()["kokoro"]["rtf"] == 0.5
    assert (
        voices.timings()["kokoro"]["cps"] == 50
    ), "how fast it speaks: Read aloud's wait"
    monkeypatch.setattr(voices, "_fingerprint", lambda: "a-new-release-or-machine")
    voices._forget_fingerprint()
    assert voices.timings() == {}


def test_the_fingerprint_follows_the_release_engines_and_machine(data, monkeypatch):
    base = voices._fingerprint()
    monkeypatch.setattr(server, "ZIMI_VERSION", "99.0.0")
    assert voices._fingerprint() != base
    monkeypatch.undo()
    monkeypatch.setattr(voices, "versions", lambda: {"piper": "Piper 9"})
    assert voices._fingerprint() != base
    monkeypatch.undo()
    hw = dict(voices._hardware(), cpus=voices._hardware()["cpus"] + 1)
    monkeypatch.setattr(voices, "_hardware", lambda: hw)
    assert voices._fingerprint() != base


def test_the_pauses_of_a_reading_follow_how_fast_chunks_are_made():
    # Each chunk is made after the one before it, while those play.
    chunks = [(1.0, 5.0), (6.0, 5.0)]
    assert voices._gaps(chunks, 1) == 1.0  # ready at 7, the first ended at 6
    assert voices._gaps(chunks, 2) == 3.5  # at 2x the first ends at 3.5
    assert voices._gaps([(1.0, 5.0), (1.0, 5.0), (1.0, 5.0)], 2) == 0.0


def _finish_test():
    for _ in range(200):
        if not voices.testing().get("engine"):
            return voices.testing()
        threading.Event().wait(0.05)
    raise AssertionError("the test never finished")


def test_test_all_reads_like_a_reading_and_leaves_the_audio_cache_alone(
    piper, monkeypatch
):
    install("en-US")
    runs = []
    real = voices._run
    monkeypatch.setattr(voices, "_run", lambda *a, **k: runs.append(a) or real(*a, **k))
    assert voices.start_test("en", READING) is True
    assert _finish_test() == {}, "done, no error"
    got = voices.timings()["piper"]
    # The first chunk after a rest, again warm, then the passages back to back.
    assert len(runs) == 1 + len(READING) and got["n"] == len(runs)
    assert (
        set(got["gaps"]) == {"0.75", "1", "1.25", "1.5", "1.75", "2", "2.5", "3"}
        and got["tested"]
        and got["first_s"] > 0
    )
    assert got["cold_s"] > 0, "after a rest, though Piper here has no warm worker"
    folder = voices._cache_dir("piper", "en_US-ljspeech-medium")
    assert not os.path.isdir(folder) or not [
        f for f in os.listdir(folder) if f.endswith(".wav")
    ]
    assert not [
        f for f in os.listdir(voices._dir(voices.TEST_DIR)) if f.endswith(".wav")
    ]
    voices.speak(SENTENCE, "en", limit=voices.SENTENCE_MAX)
    assert len(runs) == 2 + len(READING), "a Test's sentence was never the cache's"
    assert voices.manage_payload()["timings"]["piper"]["gaps"] == got["gaps"]


def test_test_all_takes_the_reading_settings_sends_with_a_long_first_sentence(piper):
    """Settings' reading opens with a 133 character sentence the page's chunker
    cannot cut: the Test used to refuse it (400, no numbers at all) and, taken,
    would have left the warm first words empty."""
    install("en-US")
    long_first = "Water boils at about 100 degrees at sea level, but at only about 90 degrees at three thousand metres, so food takes longer to cook there."
    assert len(long_first) > voices.FIRST_CHARS_MAX
    assert voices.start_test("en", [long_first, SENTENCE]) is True
    assert _finish_test() == {}
    got = voices.timings()["piper"]
    assert got["first_s"] > 0 and got["cold_s"] > 0 and "gaps" in got


def test_test_all_says_a_language_the_voice_has(piper):
    install("en-US")
    assert (
        voices.start_test("de", ["Hallo.", "Wasser kocht in den Bergen früher."])
        is True
    )  # no German voice: English, for its speed
    _finish_test()
    assert "gaps" in voices.timings()["piper"]


def test_test_all_needs_its_texts_and_runs_once_at_a_time(piper):
    install("en-US")
    assert voices.start_test("en", ["", SENTENCE]) is False
    assert voices.start_test("en", ["x" * (voices.SENTENCE_MAX + 1), SENTENCE]) is False
    assert voices.start_test("en", [SENTENCE]) is False, "one chunk is no reading"
    assert voices.start_test("en", [SENTENCE] * (voices.TEST_CHUNKS_MAX + 1)) is False
    assert (
        voices.start_test("en", "Hello. " + SENTENCE) is False
    ), "chunks, not a string"
    voices._testing.update(engine="piper", done=0, total=1)
    assert voices.start_test("en", READING) is None
    voices._testing.clear()


def test_a_fast_voice_does_not_wait_for_a_slow_voices_synthesis_in_flight(
    data, tmp_path, monkeypatch
):
    """Automatic gives way from a stalled Natural to Clear (#121): Clear's chunk must not queue behind Natural's."""
    gate = threading.Event()
    started = threading.Event()

    def audio(text, lang, accent="", engine=None, limit=voices.TEXT_MAX, picks=None):
        return engine, "v", text, str(tmp_path / engine / (text + ".wav"))

    def synthesize(engine, voice, text, out):
        if engine == voices.KOKORO:
            started.set()
            gate.wait(10)
        with open(out, "wb") as f:
            f.write(b"RIFF" + engine.encode())
        return voices.OK

    monkeypatch.setattr(voices, "_audio", audio)
    monkeypatch.setattr(voices, "_maybe_fetch", lambda *a: None)
    monkeypatch.setattr(voices, "_synthesize", synthesize)
    slow = threading.Thread(
        target=lambda: voices.speak("slow", "en", engine=voices.KOKORO), daemon=True
    )
    slow.start()
    assert started.wait(5)
    try:
        t0 = time.monotonic()
        assert voices.speak("fast", "en", engine=voices.PIPER)[:4] == b"RIFF"
        assert time.monotonic() - t0 < 0.4, "not queued behind the other engine's chunk"
        assert (
            voices._acquire_synth(voices.KOKORO, 0.1) is False
        ), "the same engine still queues"
    finally:
        gate.set()
        slow.join(5)


def test_say_ahead_makes_the_word_a_tap_would_get_and_never_fetches_or_waits(
    piper, monkeypatch
):
    install("en-US")
    fetched = []
    monkeypatch.setattr(voices, "_maybe_fetch", lambda *a: fetched.append(a))
    runs = []
    real = voices._run
    monkeypatch.setattr(voices, "_run", lambda *a, **k: runs.append(a) or real(*a, **k))
    assert voices.say_ahead("water", "en") is True
    assert len(runs) == 1 and not fetched, "said once, nothing fetched"
    assert voices.speak("water", "en") and len(runs) == 1, "a tap finds it made"
    assert (
        voices.say_ahead("water", "en") is True and len(runs) == 1
    ), "made already: nothing again"
    assert voices.say_ahead("Wasser", "de") is False, "no voice here for it: left alone"
    with voices._synth_locks[voices.PIPER]:
        assert (
            voices.say_ahead("river", "en") is False
        ), "a voice busy reading: left for the tap"
    assert len(runs) == 1


def test_test_all_ends_on_an_unexpected_error_instead_of_testing_for_good(
    piper, monkeypatch
):
    install("en-US")

    def full_disk(*a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(voices, "_test_engine", full_disk)
    assert voices.start_test("en", READING) is True
    assert _finish_test() == {"error": True}, "the button comes back, with the error"
    assert voices.start_test("en", READING) is True, "and a second Test may start"
    _finish_test()


def test_test_all_starts_with_the_quickest_voice(three, monkeypatch):
    order = []
    seen = []
    monkeypatch.setattr(
        voices,
        "_test_engine",
        lambda engine, lang, texts: order.append(engine)
        or seen.append(voices.testing()),
    )
    before = int(time.time())
    assert voices.start_test("en", READING) is True
    _finish_test()
    assert order[0] == "espeak" and order[-1] == "kokoro", order
    # When it began, so the page can tell a voice's new numbers from its old ones.
    assert all(
        s["engine"] == e and s["started"] >= before for s, e in zip(seen, order)
    ), seen


def test_espeak_leaves_out_its_fictional_and_test_voices(monkeypatch):
    """espeak-ng lists Klingon, Quenya, Sindarin, Pyash, Lang Belta and a
    test voice beside real languages; nothing in a library is written in
    them and no browser can name them, so Settings > Voices showed bare
    codes (Eric, 2026-10-20: "a few unmatched languages"). Constructed
    languages with a Wikipedia stay."""
    listing = "\n".join(
        [
            "Pty Language       Age/Gender VoiceName          File                 Other Languages",
            " 5  eo              --/M      Esperanto          art/eo",
            " 5  jbo             --/M      Lojban             art/jbo",
            " 5  piqd            --/M      Klingon            art/piqd",
            " 5  qya             --/M      Quenya             art/qya",
            " 5  sjn             --/M      Sindarin           art/sjn",
            " 5  py              --/M      Pyash              art/py",
            " 5  qdb             --/M      Lang_Belta         art/qdb",
            " 5  xex             --/M      xextan-test        art/xex",
            " 5  hyw             --/M      Armenian_(West_Armenia) ine/hyw              (hy-arevmda 5)(hy 8)",
            " 2  en-gb           --/M      English_(Great_Britain) gmw/en               (en 2)",
        ]
    )
    monkeypatch.setattr(voices.shutil, "which", lambda name: "/usr/bin/espeak-ng")
    monkeypatch.setattr(voices, "_list_output", lambda cmd: listing)
    monkeypatch.setattr(voices, "_found", {})
    langs = voices._espeak_voices()
    assert {"eo", "jbo", "hyw", "en"} <= set(langs)
    assert not {"piqd", "qya", "sjn", "py", "qdb", "xex"} & set(langs)


def test_an_engine_with_no_model_is_never_cold_so_its_cold_start_is_its_warm(data):
    with voices._timings_lock:
        t = voices._timings_now()
        t["engines"]["espeak"] = {"first_s": 0.04, "n": 3}
        t["engines"]["kokoro"] = {"first_s": 17.0, "n": 3}
    got = voices.timings()
    assert got["espeak"]["cold_s"] == 0.04, "eSpeak after a rest is eSpeak warm"
    assert (
        "cold_s" not in got["kokoro"]
    ), "a model that loads keeps its own, unknown until timed"


def test_a_sentences_timing_costs_no_disk_and_no_fingerprint_work(data, monkeypatch):
    """The per-sentence path holds no disk read or write: the fingerprint is
    found once, the samples sit in memory, and one flush writes them."""
    made, wrote = [], []
    monkeypatch.setattr(voices, "_fingerprint", lambda: made.append(1) or "fp")
    monkeypatch.setattr(
        voices, "_srv_write", lambda t: wrote.append(json.loads(json.dumps(t)))
    )
    for _ in range(5):
        voices._note_timing("piper", 1.0, 0, 50, cold=False)
    assert len(made) == 1, "the fingerprint is cached"
    assert wrote == [], "no write on the sentence's path"
    voices._flush_timings()
    assert len(wrote) == 1 and wrote[0]["engines"]["piper"]["n"] == 5
    voices._flush_timings()
    assert len(wrote) == 1, "nothing new, nothing written"


def test_a_voice_installed_or_removed_changes_the_cached_fingerprint(data, monkeypatch):
    seen = {"v": "Piper 1"}
    monkeypatch.setattr(voices, "versions", lambda: {"piper": seen["v"]})
    voices._note_timing("piper", 1.0, 0, 50, cold=False)
    first = voices._timings["fp"]
    seen["v"] = "Piper 2"
    voices._set_installed(voices.PIPER, "en-US", None)
    voices._note_timing("piper", 1.0, 0, 50, cold=False)
    assert voices._timings["fp"] != first and voices.timings()["piper"]["n"] == 1


def test_a_flush_outside_the_timer_disarms_the_timer(data):
    with voices._timings_lock:
        voices._timings_now()
    voices._save_timings_soon()
    armed = voices._timings_timer
    assert armed is not None
    voices._flush_timings()
    assert voices._timings_timer is None
    armed.join(1)
    assert (
        not armed.is_alive() and armed.finished.is_set()
    ), "the armed timer was cancelled, not left to fire later"


# ── the speed sample: rtf before the first tap (#121) ─────────────────────


def _warmed(lang="en"):
    """warm(), and the wait for its worker (and so its sample) to finish."""
    voices.warm([lang])
    deadline = time.time() + 10
    while time.time() < deadline:
        if not any(w.warming for w in voices._workers.values()) and not any(
            t.name == "voice-warm" and t.is_alive() for t in threading.enumerate()
        ):
            return
        time.sleep(0.02)


def test_a_warmed_engine_with_no_rtf_says_one_sentence_and_records_it(
    worker, monkeypatch
):
    monkeypatch.setattr(
        voices, "RTF_MIN_AUDIO_S", 0.1
    )  # the stand-in says a quarter second
    assert "rtf" not in voices.timings().get("piper", {})
    _warmed()
    got = voices.timings()["piper"]
    assert got["rtf"] > 0 and got["cps"] > 0 and got["n"] == 1
    assert [x for x in worker() if x.startswith("said")] == [
        "said " + voices.SPEED_SAMPLES["en"]
    ]
    assert not os.path.exists(voices._dir(voices.TEST_DIR, "piper-speed.wav"))


def test_the_sample_follows_the_rtf_rules_and_is_skipped_when_rtf_exists(worker):
    # The stand-in's quarter second is under RTF_MIN_AUDIO_S: no rtf, as for a real read.
    _warmed()
    assert "rtf" not in voices.timings()["piper"]
    said_before = len([x for x in worker() if x.startswith("said")])
    voices._reset_for_tests()
    voices._note_timing("piper", 2.0, 4.0, 200, cold=False)
    _warmed()
    assert (
        len([x for x in worker() if x.startswith("said")]) == said_before
    ), "a number exists: nothing is said"


def test_the_sample_is_skipped_while_the_lock_is_busy_and_tried_again_at_the_next_warm(
    worker, monkeypatch
):
    monkeypatch.setattr(voices, "RTF_MIN_AUDIO_S", 0.1)
    voices._synth_locks[voices.PIPER].acquire()
    try:
        _warmed()
        assert "rtf" not in voices.timings().get("piper", {})
        assert [x for x in worker() if x.startswith("said")] == []
    finally:
        voices._synth_locks[voices.PIPER].release()
    _warmed()  # already loaded: the warm still looks for the missing number
    deadline = time.time() + 10
    while time.time() < deadline and "rtf" not in voices.timings().get("piper", {}):
        time.sleep(0.02)
    assert voices.timings()["piper"]["rtf"] > 0


def test_a_failed_sample_is_not_repeated_under_the_same_fingerprint(piper, monkeypatch):
    install("en-US")
    calls = []
    monkeypatch.setattr(
        voices, "_timed", lambda *a, **k: calls.append(a) or voices.FAILED
    )
    assert voices._sample_speed("piper", "en") is False
    assert voices._sample_speed("piper", "en") is False
    assert len(calls) == 1, "remembered until the next fingerprint"
    monkeypatch.setattr(voices, "_fingerprint", lambda: "another version")
    voices._forget_fingerprint()
    voices._sample_speed("piper", "en")
    assert len(calls) == 2


def test_a_sample_never_starts_ahead_of_a_queued_request_and_never_delays_one(
    piper, monkeypatch
):
    install("en-US")
    calls = []
    monkeypatch.setattr(voices, "_timed", lambda *a, **k: calls.append(a) or voices.OK)
    with voices._lock:
        voices._synth_waiting["piper"] = (
            1  # a request is queued (the synthesis lock itself is free: nothing else decides this)
        )
    try:
        assert voices._sample_speed("piper", "en") is False and not calls
    finally:
        with voices._lock:
            voices._synth_waiting["piper"] = 0
    assert voices._sample_speed("piper", "en") is True, "nobody waiting: it runs"


def test_a_sample_in_progress_costs_a_request_only_its_own_time(piper, monkeypatch):
    """The stated cost: a request that arrives mid-sample waits for the lock
    as before, and then goes first in line (nothing else is queued)."""
    install("en-US")
    gate = threading.Event()
    monkeypatch.setattr(voices, "_timed", lambda *a, **k: gate.wait(5) and voices.OK)
    t = threading.Thread(target=voices._sample_speed, args=("piper", "en"), daemon=True)
    t.start()
    while not voices._synth_locks[voices.PIPER].locked():
        time.sleep(0.005)
    got = []
    r = threading.Thread(
        target=lambda: got.append(voices._acquire_synth("piper", 5)), daemon=True
    )
    r.start()
    gate.set()
    r.join(5)
    assert got == [True]
    voices._synth_locks[voices.PIPER].release()


def test_a_sample_is_said_in_the_voices_language_with_english_only_where_it_speaks_it(
    piper,
):
    install("en-US")
    assert voices._speed_sample("piper", "en-GB")[1] == voices.SPEED_SAMPLES["en"]
    assert (
        voices._speed_sample("piper", "fr")[1] == voices.SPEED_SAMPLES["en"]
    ), "no French voice: English, which Piper speaks"
    assert (
        voices._speed_sample("piper", "xx")[1] == voices.SPEED_SAMPLES["en"]
    ), "an unknown language: English, which Piper speaks"
    assert (
        voices._speed_sample("espeak", "en") is None
    ), "an engine that is not here says nothing"
    assert all(
        100 <= len(s) <= 160 or p == "zh" for p, s in voices.SPEED_SAMPLES.items()
    )


def test_a_cold_sample_voice_does_not_spend_the_one_try(piper, monkeypatch):
    install("en-US")
    monkeypatch.setattr(voices, "_timed", lambda *a, **k: voices.OK)
    monkeypatch.setattr(voices, "_is_cold", lambda engine, voice: True)
    assert voices._sample_speed("piper", "en") is False
    monkeypatch.setattr(voices, "_is_cold", lambda engine, voice: False)
    assert (
        voices._sample_speed("piper", "en") is True
    ), "the try was kept for a later warm"


def test_what_an_engine_would_spell_out_is_not_sent_to_it():
    """Settings > Hear said "Chinese letter" for a random English Wiktionary title in
    Han: an engine spells out a letter of a script it does not speak."""
    from zimi import voices

    assert voices.speakable("Some dictionary words are: cat, 漢字, dog.", "en") == "Some dictionary words are: cat, , dog."
    assert voices.speakable("漢字", "en") is None
    assert voices.speakable("★ Wikipédia → livre", "pt") == "Wikipédia → livre"
    assert voices.speakable("大 Wikipedia", "zh") == "大 Wikipedia"
    assert voices.speakable("дом 漢", "ru") == "дом"
    assert voices.script_ok("café", "fr") and not voices.script_ok("漢字", "en")
    assert voices.script_ok("हिन्दी", "hi") and not voices.script_ok("हि", "en")
    # a language whose script is not in the table keeps its own letters, and still drops Han
    assert voices.speakable("அஆ", "ta") == "அஆ" and voices.script_ok("தமிழ்", "ta")
    assert voices.speakable("அஆ 漢", "ta") == "அஆ" and not voices.script_ok("漢", "ta")


def test_every_languages_real_samples_survive_whole():
    """The sentences Settings and the speed sample send, in all ten languages, reach
    the engine unchanged except for spaces."""
    from zimi import voices

    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "static", "i18n")
    for code in ("ar", "de", "en", "es", "fr", "he", "hi", "pt", "ru", "zh"):
        with open(os.path.join(here, code + ".json"), encoding="utf-8") as f:
            line = json.load(f)["voices_sample"].replace("{words}", "word")
        assert voices.speakable(line, code) == line, code
    for code, line in voices.SPEED_SAMPLES.items():
        assert voices.speakable(line, code) == line, code


# ── an accent of a language, and where said audio is kept ────────────────


def test_a_region_is_chosen_saved_and_said(three):
    assert voices.choose("en") == ("kokoro", "en-US") or voices.choose("en")[1] == "en-US"
    assert voices.set_region("en", "GB") is True
    assert voices.choose("en")[1] == "en-GB", "no accent asked: the chosen one"
    assert voices.choose("en", "US")[1] == "en-US", "an accent asked wins"
    voices._reset_for_tests()  # read back from the prefs file
    assert voices.region_choices() == {"en": "GB"}
    assert voices.choose("en")[1] == "en-GB"
    assert "en:GB" in voices._stamp(voices.installed()), "a new address for every word"
    # The home region, or none, is the default again; a region nobody has is refused.
    assert voices.set_region("en", "US") and voices.region_choices() == {}
    assert voices.set_region("en", "ZZ") is False
    assert voices.set_region("../x", "GB") is False


def test_a_language_row_offers_its_regions_even_with_one_here(piper):
    row = voices._lang_row("en", {}, {}, True)
    regions = {r["region"]: r for r in row["regions"]}
    assert set(regions) >= {"US", "GB"}
    assert regions["GB"]["tag"] == "en-GB" and regions["GB"]["here"] is False
    assert row["regions"][0]["region"] == "US", "home first"
    assert voices._lang_row("ca", {}, {}, True)["regions"] == [], "one region: no picker"


def test_said_audio_can_be_kept_elsewhere(data, monkeypatch, tmp_path):
    ram = str(tmp_path / "ram")
    monkeypatch.setenv(voices.CACHE_DIR_ENV, ram)
    path = voices._cache_dir("piper", "en_US-x")
    assert path.startswith(ram + os.sep)
    os.makedirs(path)
    with open(os.path.join(path, "a.wav"), "wb") as f:
        f.write(b"x" * 100)
    voices._trim_cache(limit=0)
    assert not os.listdir(path), "the cap trims the folder it was pointed at"
    # The folder named is shared (a RAM disk): Clear removes Zimi's own folder in it, never a neighbour.
    neighbour = os.path.join(ram, "someone-elses.txt")
    with open(neighbour, "w") as f:
        f.write("keep")
    voices.clear_cache()
    assert os.path.exists(neighbour), "Clear left another program's file alone"
    monkeypatch.delenv(voices.CACHE_DIR_ENV)
    assert voices._cache_dir("piper", "en_US-x").startswith(str(data / "data"))


def test_the_cache_is_a_setting_and_zero_keeps_it_in_memory(data, monkeypatch):
    monkeypatch.delenv(voices.CACHE_DIR_ENV, raising=False)
    monkeypatch.setattr(voices, "_ram_cache_root", lambda: str(data / "ram"))
    assert voices.cache_mb() == 64
    assert voices._cache_root() == os.path.join(str(data / "data"), "voices", "cache")
    for bad in (-1, 1.5, "64", True, 99999, None):
        assert voices.set_cache_mb(bad) is False
    folder = voices._cache_dir("piper", "x")
    os.makedirs(folder)
    with open(os.path.join(folder, "a.wav"), "wb") as f:
        f.write(b"x" * 10)
    assert voices.cache_info() == {"count": 1, "size_bytes": 10}
    assert voices.set_cache_mb(0) is True
    assert not os.path.exists(os.path.join(str(data / "data"), "voices", "cache")), "off removes what was kept"
    assert voices._cache_root() == str(data / "ram"), "and nothing is written to the data folder"
    voices._reset_for_tests()  # read back from the prefs file
    assert voices.cache_mb() == 0
    assert voices.set_cache_mb(16) and voices.cache_mb() == 16
    os.makedirs(voices._cache_dir("piper", "x"))
    open(os.path.join(voices._cache_dir("piper", "x"), "b.wav"), "wb").write(b"yy")
    assert voices.clear_cache() == 2 and voices.cache_info()["count"] == 0


def test_every_region_a_language_offers_can_be_chosen_and_is_said(data, monkeypatch):
    """With every pinned voice here, each region the picker lists is accepted and
    says that region's voice (a region with no voice of its own gives the language's)."""
    kokoro, piper = {}, {}
    for tag in voices.KOKORO_LANGS:
        kokoro.setdefault(voices._primary(tag), {})[tag.split("-", 1)[1].upper() if "-" in tag else ""] = tag
    for tag in voices.VOICES:
        if tag != voices.KOKORO_TAG:
            piper.setdefault(voices._primary(tag), {})[tag.split("-", 1)[1].upper() if "-" in tag else ""] = tag
    engines(monkeypatch, piper=piper, kokoro=kokoro)
    multi = [p for p in set(kokoro) | set(piper) if len(voices.pinned_regions(p)) > 1]
    assert {"en", "pt", "zh"} <= set(multi) or len(multi) >= 3
    for primary in multi:
        row = voices._lang_row(primary, {}, {}, True)
        assert [r["region"] for r in row["regions"]] == list(dict.fromkeys(r["region"] for r in row["regions"]))
        for opt in row["regions"]:
            assert voices.set_region(primary, opt["region"]) is True, (primary, opt)
            if opt["region"] in {**kokoro.get(primary, {}), **piper.get(primary, {})}:
                voice = voices.choose(primary)[1]
                assert voice in (kokoro.get(primary, {}).get(opt["region"]), piper.get(primary, {}).get(opt["region"])) or opt["region"] == voices._HOME_REGION.get(primary, primary.upper()), (primary, opt, voice)


def test_the_cache_cap_is_decimal_megabytes():
    """A 64 MB cap is 64,000,000 bytes, as Settings' other sizes: not 67 MB (it read 66.9 MB beside the label)."""
    assert voices.BYTES_PER_MB == 1000 * 1000


def test_the_prolonged_sound_mark_stays_in_japanese():
    from zimi import voices

    assert voices.speakable("コーヒー", "ja") == "コーヒー"
    assert voices.script_ok("コーヒー", "ja")
    assert voices.speakable("コーヒー", "en") is None


def test_turning_the_cache_off_mid_synthesis_leaves_nothing_on_disk(piper, monkeypatch, tmp_path):
    install("en-US")
    monkeypatch.delenv(voices.CACHE_DIR_ENV, raising=False)
    monkeypatch.setattr(voices, "_ram_cache_root", lambda: str(tmp_path / "ram"))
    real = voices._synthesize

    def off_meanwhile(engine, voice, text, out):
        done = real(engine, voice, text, out)
        monkeypatch.setattr(voices, "_cache_mb", 0)  # the setting changes after the word was made, before it is filed
        return done

    monkeypatch.setattr(voices, "_synthesize", off_meanwhile)
    body = voices.speak("water", "en")
    assert body and body[:4] == b"RIFF", "the word is still said"
    assert not os.path.exists(voices._dir("cache")), "and the disk cache folder was not recreated"


def test_cache_off_clears_the_override_root_and_keeps_nothing_without_a_ram_disk(data, monkeypatch, tmp_path):
    ram = str(tmp_path / "ram")
    monkeypatch.setenv(voices.CACHE_DIR_ENV, ram)
    folder = voices._cache_dir("piper", "x")
    os.makedirs(folder)
    with open(os.path.join(folder, "a.wav"), "wb") as f:
        f.write(b"x" * 10)
    assert voices.set_cache_mb(0)
    assert voices.cache_info()["count"] == 0, "what the override root held is gone"
    monkeypatch.delenv(voices.CACHE_DIR_ENV)
    monkeypatch.setattr(voices, "_has_ram_disk", lambda: False)
    path = os.path.join(voices._cache_dir("piper", "x"), "b.wav")
    assert voices._kept(path) is False, "off, and the temp folder is the disk: not kept"
    voices.set_cache_mb(16)
    assert voices._kept(os.path.join(voices._cache_dir("piper", "x"), "b.wav")) is True


# ---- from test_voices_accent_once.py ----
# Voices: a language row with more than one accent shows the chips and what they reach, not a spec sentence under every row.
#
# Run: pytest tests/test_voices_accent_once.py -v
import glob
import json
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "zimi", "static")


def test_no_accent_sentence_under_the_rows():
    app = open(os.path.join(ROOT, "app.js"), encoding="utf-8").read()
    start = app.index("function _voiceSegHtml")
    body = app[start : app.index("function _voiceAccentPick", start)]
    assert "voices_accent_hint" not in body, "the accent chips say it; no sentence per row"
    for path in glob.glob(os.path.join(ROOT, "i18n", "*.json")):
        assert "voices_accent_hint" not in json.load(open(path, encoding="utf-8")), path


def test_a_cori_install_from_the_tag_keyed_manifest_still_loads_as_cori(piper):
    """British English once pinned cori under the tag: a machine holding it
    (a manifest keyed "en-GB") still has cori, now one of the tag's voices,
    keeps speaking with it, downloads nothing, and the default is alba."""
    pin = voices.VOICES["en-GB"][0]
    assert pin.id == "en_GB-alba-medium" and pin.license == "CC BY 4.0"
    assert "Edinburgh" in pin.credit and "CSTR" in pin.credit
    assert [size for _n, _u, size in pin.files] == [4888, 63201294]
    assert "en_GB-alan-medium" in voices.EXCLUDED
    folder = voices._engine_dir(voices.PIPER)
    os.makedirs(folder)
    for name in ("en_GB-cori-medium.onnx", "en_GB-cori-medium.onnx.json"):
        open(os.path.join(folder, name), "wb").close()
    old = {
        "en-GB": {
            "id": "en_GB-cori-medium",
            "revision": voices.PIPER_REVISION,
            "bytes": 1,
            "voice": None,
        }
    }
    with open(os.path.join(folder, voices.MANIFEST), "w") as f:
        json.dump(old, f)
    have = voices.installed()
    assert list(have) == ["en_GB-cori-medium"] and have["en_GB-cori-medium"]["tag"] == "en-GB"
    tag_row = {t["tag"]: t for t in voices.manage_payload()["tags"]}["en-GB"]
    here = {v["id"]: v["here"] for v in tag_row["voices"] if v["kind"] == "piper"}
    assert here == {
        "piper:en_GB-alba-medium": False,
        "piper:en_GB-northern_english_male-medium": False,
        "piper:en_GB-cori-medium": True,
    }
    row = {r["tag"]: r for r in voices.manage_payload()["voices"]}["en-GB"]
    assert not row["installed"] and not row["newer"], "alba, the default, is not here"
    assert voices.choose("en-GB") == ("piper", "en-GB"), "cori on disk still speaks"
    assert voices._request("piper", "en-GB")["model"].endswith("en_GB-cori-medium.onnx")
    voices._set_installed(voices.PIPER, "en_GB-cori-medium", None)
    assert voices.installed() == {}, "removed by its id"
