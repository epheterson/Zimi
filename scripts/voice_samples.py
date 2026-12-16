"""Build the voice picker's clips into zimi/assets/voice-samples/.

    python3 scripts/voice_samples.py             # every missing clip
    python3 scripts/voice_samples.py --all       # rebuild every clip
    python3 scripts/voice_samples.py piper:en_GB-alba-medium kokoro:bf_emma

A clip is the voice saying a sentence, mono AAC at about 32 kbps and about
four seconds (roughly 15 KB), shipped inside Zimi so hearing a voice before
choosing it needs no download and no network at run time.

- A Piper voice's clip is cut from the sample its repository publishes at the
  pinned revision (samples/speaker_0.mp3): fetched here, once, by this script.
- A Kokoro speaker's clip is rendered on this machine with the pinned model,
  and only where Kokoro is installed (zimi doctor says). Without it that clip
  is left out and says so.

Needs ffmpeg. The tests never fetch: they only check that each clip is there.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from zimi import voices  # noqa: E402

CLIP_SECONDS = 4.0
FADE_SECONDS = 0.35  # the cut lands on a fade, not in the middle of a click
BITRATE = "32k"
SAMPLE_RATE = 22050
KOKORO_SENTENCE = "The quick brown fox jumps over the lazy dog."
FETCH_TIMEOUT_S = 60
RENDER_TIMEOUT_S = 120
# Kokoro's sentence per language, said by that language's speakers.
KOKORO_SENTENCES = {
    "es": "El veloz zorro marrón salta sobre el perro perezoso.",
    "fr": "Le rapide renard brun saute par-dessus le chien paresseux.",
    "it": "La rapida volpe marrone salta sopra il cane pigro.",
    "pt-BR": "A rápida raposa marrom pula sobre o cão preguiçoso.",
    "hi": "तेज़ भूरी लोमड़ी आलसी कुत्ते के ऊपर से कूदती है।",
    "zh": "敏捷的棕色狐狸跳过了那只懒狗。",
}


def piper_sample_url(pin):
    """The repository's own sample of a Piper voice, at the pinned revision."""
    base = voices._voice_url(pin.id, "", pin.revision)
    return base.rsplit("/", 1)[0] + "/samples/speaker_0.mp3"


def encode(src, dest):
    """``src`` (any audio ffmpeg reads) as the clip: mono, trimmed, faded, AAC."""
    fade_from = CLIP_SECONDS - FADE_SECONDS
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error", "-i", src,
        "-t", str(CLIP_SECONDS), "-ac", "1", "-ar", str(SAMPLE_RATE),
        "-af", "afade=t=out:st=%.2f:d=%.2f" % (fade_from, FADE_SECONDS),
        "-c:a", "aac", "-b:a", BITRATE, "-movflags", "+faststart", dest,
    ]  # fmt: skip
    subprocess.run(cmd, check=True, timeout=RENDER_TIMEOUT_S)


def build_piper(pin, dest, work):
    src = os.path.join(work, "sample.mp3")
    req = urllib.request.Request(
        piper_sample_url(pin), headers={"User-Agent": "zimi-voice-samples"}
    )
    with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT_S) as r, open(src, "wb") as f:
        shutil.copyfileobj(r, f)
    encode(src, dest)


def kokoro_ready():
    folder = voices._engine_dir(voices.KOKORO)
    return bool(voices.kokoro_command()) and all(
        os.path.isfile(os.path.join(folder, n)) for n in (voices.KOKORO_MODEL, voices.KOKORO_VOICES)
    )


def build_kokoro(tag, speaker, dest, work):
    wav = os.path.join(work, "kokoro.wav")
    folder = voices._engine_dir(voices.KOKORO)
    code = voices.KOKORO_LANGS[tag][0]
    cmd = voices.kokoro_command() + [
        "--model", os.path.join(folder, voices.KOKORO_MODEL),
        "--voices", os.path.join(folder, voices.KOKORO_VOICES),
        "--voice", speaker, "--lang", code, "-f", wav,
    ]  # fmt: skip
    text = KOKORO_SENTENCES.get(tag, KOKORO_SENTENCE)
    subprocess.run(cmd, input=text.encode("utf-8"), check=True, timeout=RENDER_TIMEOUT_S)
    encode(wav, dest)


def wanted():
    """[(voice id, how to build it)] for every voice the picker has a clip for."""
    out = []
    for tag, pins in voices.VOICES.items():
        if tag == voices.KOKORO_TAG:
            continue
        for pin in pins:
            out.append((voices.voice_id(voices.PIPER, pin.id), ("piper", pin)))
    for tag, (_code, speakers) in voices.KOKORO_LANGS.items():
        for sp in speakers:
            out.append((voices.voice_id(voices.KOKORO, sp.key), ("kokoro", tag, sp.key)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ids", nargs="*", help="voice ids to build (default: the missing ones)")
    ap.add_argument("--all", action="store_true", help="rebuild clips that exist too")
    args = ap.parse_args(argv)
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg is needed")
    os.makedirs(voices.SAMPLES_DIR, exist_ok=True)
    todo = [(v, how) for v, how in wanted() if not args.ids or v in args.ids]
    skipped = []
    with tempfile.TemporaryDirectory() as work:
        for vid, how in todo:
            dest = os.path.join(voices.SAMPLES_DIR, voices.sample_name(vid))
            if os.path.isfile(dest) and not (args.all or args.ids):
                continue
            if how[0] == "kokoro" and not kokoro_ready():
                skipped.append(vid)
                continue
            try:
                if how[0] == "piper":
                    build_piper(how[1], dest, work)
                else:
                    build_kokoro(how[1], how[2], dest, work)
            except Exception as e:  # one voice failing does not stop the rest
                print("FAILED %s: %s" % (vid, e), file=sys.stderr)
                skipped.append(vid)
                continue
            print("%s  %d bytes" % (vid, os.path.getsize(dest)))
    if skipped:
        print("not built (%d): %s" % (len(skipped), ", ".join(skipped)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
