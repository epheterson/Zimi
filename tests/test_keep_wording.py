"""The kept-offline strings name no phone: they show on a laptop too, and the
download note is one short line."""

import json
import os

I18N = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "static", "i18n")
KEYS = ("keep_kept", "keep_pulling", "keep_remove")
STAY_OPEN_MAX = 60  # one line at 390 px beside nothing else


def _en():
    with open(os.path.join(I18N, "en.json"), encoding="utf-8") as f:
        return json.load(f)


def test_kept_strings_say_device_not_phone():
    en = _en()
    for k in KEYS:
        assert "phone" not in en[k].lower(), (k, en[k])
        assert "device" in en[k].lower(), (k, en[k])


def test_download_note_is_one_short_line_in_every_language():
    for name in sorted(os.listdir(I18N)):
        if not name.endswith(".json"):
            continue
        with open(os.path.join(I18N, name), encoding="utf-8") as f:
            note = json.load(f)["keep_stay_open"]
        assert len(note) <= STAY_OPEN_MAX, (name, len(note), note)
