"""Discover in every language: the day's cards read each wiki in its own words.

The fixtures in tests/fixtures/discover_i18n are the wikis' own pages, cut
short: Wikipedia's page for 25 September in each of the ten languages the
interface speaks, Wiktionary entries from each edition, and Wikiquote pages
as Kiwix ships them. Every test here failed before Discover learned the
languages: On this day only knew "September_25" and "Events", Word of the
day only knew <h2 id="English">, and Quote of the day only knew the English
Wikiquote's nested lists.

Run: pytest tests/test_discover_languages.py -v
"""

import os
import random
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from zimi import datepages, search  # noqa: E402

FIX = os.path.join(HERE, "fixtures", "discover_i18n")
LANGS = ("en", "de", "fr", "es", "pt", "ru", "zh", "ar", "he", "hi")


def _fixture(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


# ── On this day ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "lang,expected",
    [
        ("en", ["September_25"]),
        ("de", ["25._September"]),
        ("fr", ["25_septembre"]),
        ("es", ["25_de_septiembre"]),
        ("pt", ["25_de_setembro"]),
        ("ru", ["25_сентября"]),
        ("zh", ["9月25日"]),
        ("ar", ["25_سبتمبر"]),
        ("he", ["25_בספטמבר"]),
        # Hindi files the page as "२५ सितम्बर"; "25 सितंबर" redirects to it.
        ("hi", ["25_सितंबर", "२५_सितंबर", "25_सितम्बर", "२५_सितम्बर"]),
    ],
)
def test_a_day_page_is_named_in_the_wikis_own_words(lang, expected):
    assert datepages.date_page_titles(lang, "0925") == expected


def test_the_first_of_the_month_and_unknown_languages():
    assert datepages.date_page_titles("fr", "0101") == ["1er_janvier"]
    assert datepages.date_page_titles("de", "0301") == ["1._März"]
    assert datepages.date_page_titles("zh", "1231") == ["12月31日"]
    assert datepages.date_page_titles("en", "1301") == []


# The first dated line of each page whose article the line names, as the
# card shows it: the year without its leading zero or 年, and the sentence
# with its links flattened and no space pushed into a Hebrew prefix letter
# or between Chinese words.
FIRST_EVENT = {
    "en": ("275", "Marcus_Claudius_Tacitus", "For the last time, the Roman Senate"),
    "de": ("275", "Tacitus_(Kaiser)", "Marcus Claudius Tacitus wird durch den Senat"),
    "fr": ("70", "Première_guerre_judéo-romaine", "destruction de Jérusalem"),
    "es": ("275", "Claudio_Tácito", "en Roma, tras el asesinato"),
    "pt": ("233", "Alexandre_Severo", "Alexandre Severo é derrotado"),
    "ru": ("1066", "Битва_при_Стамфорд-Бридже", "битва при Стамфорд-Бридже"),
    "zh": ("275", "羅馬元老院", "在奧勒良遭到軍官暗殺身亡後，羅馬元老院推舉"),
    "ar": ("275", "ماركوس_كلاوديوس_تاسيتس", "للمرة الأخيرة، مجلس الشيوخ"),
    "he": ("275", "טקיטוס_(קיסר_רומי)", "קלאודיוס טקיטוס מתמנה לקיסר"),
    "hi": ("2011", "करबला", "इराक के शिया मुसलमानों"),
}


def _events(lang):
    return datepages.extract_events(_fixture(f"otd_{lang}.html"), lang)


@pytest.mark.parametrize("lang", LANGS)
def test_on_this_day_reads_each_wikipedias_date_page(lang):
    events = _events(lang)
    # Hindi's events section is two lines long on this day; the rest of the
    # page is births and deaths, which On this day does not read.
    assert len(events) >= (2 if lang == "hi" else 5), lang
    year, link, text = FIRST_EVENT[lang]
    assert (events[0]["year"], events[0]["link"]) == (year, link)
    assert events[0]["text"].startswith(text), events[0]["text"]


def test_russian_holidays_before_the_events_are_not_events():
    # ru.wikipedia puts "Праздники и памятные дни" above "События".
    events = _events("ru")
    assert all(e["year"].isdigit() and int(e["year"]) >= 1000 for e in events)


def test_links_that_leave_the_wiki_are_not_picked():
    # he.wikipedia follows a name with "(אנג')", a link to the English
    # article. It is not in the ZIM, so it must not be the line's pick.
    for ev in _events("he"):
        assert not ev["link"].isascii(), ev


def test_a_two_character_chinese_title_is_an_article():
    # 明朝 (the Ming dynasty) is a whole title; "A" is not.
    assert not search._title_too_short("明朝")
    assert not search._title_too_short("水")
    assert search._title_too_short("A1")
    assert not search._title_too_short("Ulm")


# ── On this day, through a real ZIM ───────────────────────────────────────


def _html_zim(path, language, name, pages):
    """A ZIM of HTML pages: ``pages`` is {path: (title, html)}."""
    from conftest_zim import _Article
    from libzim.writer import Creator

    with Creator(path).config_indexing(False, "eng") as creator:
        creator.set_mainpath(next(iter(pages)))
        for p, (title, body) in pages.items():
            creator.add_item(_Article(p, title, body.encode("utf-8")))
        for key, value in (
            ("Title", name),
            ("Name", name),
            ("Language", language),
            ("Description", "fixture"),
        ):
            creator.add_metadata(key, value)
    return path


OTD_ZIMS = {
    # lang: (ISO 639-3 as Kiwix writes it, the page's path, the article)
    "de": ("deu", "25._September", "Tacitus_(Kaiser)"),
    "zh": ("zho", "9月25日", "羅馬元老院"),
    "he": ("heb", "25_בספטמבר", "טקיטוס_(קיסר_רומי)"),
    "hi": ("hin", "२५_सितम्बर", "करबला"),
}


@pytest.mark.parametrize("lang", sorted(OTD_ZIMS))
def test_the_dated_pick_comes_from_the_wikis_own_date_page(tmp_path, lang):
    from libzim.reader import Archive

    iso3, page, article = OTD_ZIMS[lang]
    name = f"wikipedia_{lang}_all"
    path = _html_zim(
        str(tmp_path / f"{name}_nopic_2026-07.zim"),
        iso3,
        name,
        {
            page: (page.replace("_", " "), _fixture(f"otd_{lang}.html")),
            article: (article.replace("_", " "), "<p>article</p>"),
        },
    )
    archive = Archive(path)
    got = search._get_dated_entry(archive, name, "0925", rng=random.Random(1))
    assert got and got["path"] == article, got
    assert got["event_year"] == FIRST_EVENT[lang][0]
    listed = search.otd_events(archive, "0925")
    assert [e["path"] for e in listed] == [article]


class _Watched:
    """A real archive, with each entry lookup watched: whether Zimi's lock
    was held, and a damaged entry for every line but the one named."""

    def __init__(self, archive, page, article, damaged=False):
        self._a, self._keep, self.damaged = archive, {page, article}, damaged
        self.locked = []

    def __getattr__(self, name):
        return getattr(self._a, name)

    def get_entry_by_path(self, path):
        import zimi.server as srv

        self.locked.append(srv._zim_lock.locked())
        if self.damaged and path not in self._keep and not path.startswith("A/"):
            raise RuntimeError("damaged cluster")
        return self._a.get_entry_by_path(path)


def _otd_archive(tmp_path, lang="de"):
    from libzim.reader import Archive

    iso3, page, article = OTD_ZIMS[lang]
    name = f"wikipedia_{lang}_all"
    path = _html_zim(
        str(tmp_path / f"{name}_nopic_2026-07.zim"),
        iso3,
        name,
        {
            page: (page.replace("_", " "), _fixture(f"otd_{lang}.html")),
            article: (article.replace("_", " "), "<p>article</p>"),
        },
    )
    return name, page, article, Archive(path)


def test_a_damaged_event_article_is_passed_over_not_a_lost_card(tmp_path):
    name, page, article, archive = _otd_archive(tmp_path)
    watched = _Watched(archive, page, article, damaged=True)
    for seed in range(5):
        got = search._get_dated_entry(watched, name, "0925", rng=random.Random(seed))
        assert got and got["path"] == article, got


def test_the_days_events_take_the_lock_for_each_read_not_the_walk(tmp_path):
    """Wiki's On this day and Discover's share one walk, which holds
    Zimi's lock for a read at a time so a search is never held behind it."""
    import zimi.server as srv

    _name, page, article, archive = _otd_archive(tmp_path)
    watched = _Watched(archive, page, article)
    listed = search.otd_events(watched, "0925", "de")
    assert [e["path"] for e in listed] == [article]
    assert len(watched.locked) > 2 and all(watched.locked)
    assert not srv._zim_lock.locked()


# ── Word of the day ───────────────────────────────────────────────────────

# fixture -> (part of speech, the definition starts with), from each
# edition's entry for a word of its own language.
WORDS = {
    "wikt_en_kettle.html": ("Noun", "(cooking) A vessel for boiling a liquid"),
    "wikt_de_Haus.html": (
        "Substantiv, n",
        "zu einem bestimmten Zweck erbautes Gebäude",
    ),
    "wikt_fr_maison.html": ("Nom commun", "(Construction) Bâtiment servant de logis"),
    "wikt_es_casa.html": ("Sustantivo femenino", "Edificación destinada a vivienda."),
    "wikt_pt_casa.html": ("Substantivo", "construção que serve de moradia"),
    "wikt_ru_dom.html": (
        "Существительное",
        "архитектурное сооружение, предназначенное",
    ),
    "wikt_zh_diannao.html": ("名詞", "原用於數字計算的電子計算機"),
    "wikt_ar_qahafa.html": ("فعل", "قحف المطرُ ـ قَحْفًا: اشتدّ فجأة"),
    "wikt_he_revava.html": ("שם־עצם", "עשרת אלפים; 10,000."),
    "wikt_hi_ghar.html": ("संज्ञा", "निवास या रहने का स्थान।"),
    # Hindi Wiktionary's transcriptions of a printed dictionary: headword,
    # grammar and etymology, then the numbered senses.
    "wikt_hi_chinghad.html": ("संज्ञा", "चीख मारने का शब्द । चिल्लाहट ।"),
}
# The headwords of the fixtures whose file names are transliterated, so the
# repository's paths stay ASCII.
HEADWORDS = {
    "dom": "дом",
    "diannao": "電腦",
    "qahafa": "قَحَفَ",
    "revava": "רבבה",
    "ghar": "घर",
    "chinghad": "चिंघाड़",
    "Haeuser": "Häuser",
}


def _word(fixture):
    from zimi.previews import _extract_preview_wiktionary

    _, lang, word = fixture[: -len(".html")].split("_", 2)
    word = HEADWORDS.get(word, word)
    result = {}
    _extract_preview_wiktionary(
        _fixture(fixture), f"wiktionary_{lang}_all", result, lang, word
    )
    return result


@pytest.mark.parametrize("fixture", sorted(WORDS))
def test_word_of_the_day_reads_the_editions_own_language_section(fixture):
    got = _word(fixture)
    pos, definition = WORDS[fixture]
    assert got.get("part_of_speech") == pos
    assert (got.get("blurb") or "").startswith(definition), got
    assert not got.get("other_language") and not got.get("boring")


@pytest.mark.parametrize(
    "fixture",
    [
        "wikt_de_house.html",  # "house (Englisch)"
        "wikt_es_house.html",  # "Inglés"
        "wikt_pt_house.html",  # "Inglês"
        "wikt_ru_house.html",  # "Английский"
        "wikt_zh_house.html",  # "英語"
        "wikt_ar_mashers.html",  # "إنجليزية"
    ],
)
def test_a_word_of_another_language_is_passed_over(fixture):
    assert _word(fixture).get("other_language") is True


@pytest.mark.parametrize(
    "fixture",
    [
        "wikt_en_houses.html",  # "plural of house"
        "wikt_de_Haeuser.html",  # "Deklinierte Form"
        "wikt_fr_maisons.html",  # "Forme de nom commun"
        "wikt_pt_casas.html",  # "Forma de substantivo"
    ],
)
def test_an_inflected_form_is_passed_over(fixture):
    assert _word(fixture).get("boring") is True


def test_a_french_word_on_french_wiktionary_is_french_even_when_english_too():
    # fr.wiktionary's "house" opens with a French section (house music);
    # that is the word of the day there, not the English noun below it.
    got = _word("wikt_fr_house.html")
    assert got.get("part_of_speech") == "Nom commun"
    assert "Genre musical" in got.get("blurb", "")


def test_the_card_passes_over_what_it_cannot_show():
    from zimi.http import _random_pick_verdict

    def verdict(preview):
        return _random_pick_verdict(
            {"path": "A/x"},
            dict({"thumbnail": None, "blurb": "a sense"}, **preview),
            is_gutenberg=False,
            is_wiktionary=True,
            is_wikiquote=False,
            require_thumb=True,
        )

    assert verdict({}) == "accept"
    assert verdict({"other_language": True}) == "fallback"
    assert verdict({"boring": True}) == "fallback"
    assert verdict({"blurb": None}) == "fallback"


def test_a_hebrew_wiktionary_zim_reads_as_hebrew(tmp_path):
    """Through the ZIM, as /random reads it: the language comes from the
    archive's own metadata, not from its file name."""
    from libzim.reader import Archive

    from zimi.previews import _extract_preview

    path = _html_zim(
        str(tmp_path / "renamed.zim"),
        "heb",
        "wiktionary_he_all",
        {
            "רבבה": ("רבבה", _fixture("wikt_he_revava.html")),
            "Geschäft": ("Geschäft", "<h2>Geschäft</h2><ol><li>עסק</li></ol>"),
        },
    )
    archive = Archive(path)
    got = _extract_preview(archive, "renamed-wiktionary", "רבבה")
    assert got["part_of_speech"] == "שם־עצם"
    assert got["blurb"].startswith("עשרת אלפים")
    # A German word on the Hebrew Wiktionary is not the Hebrew word of the day.
    assert _extract_preview(archive, "renamed-wiktionary", "Geschäft").get(
        "other_language"
    )


# ── Quote of the day ──────────────────────────────────────────────────────

# fixture -> (language, page title, the quote starts with, who said it).
# Each edition lays its quotes out its own way (see _wikiquote_candidates).
QUOTES = {
    # German: the quote in its own marks, then "– the work it is from".
    "quote_de_heidegger.html": (
        "de",
        "Martin Heidegger",
        "Der Mensch ist der Nachbar des Seins.",
        "Martin Heidegger",
    ),
    "quote_de_pruederie.html": ("de", "Prüderie", "Prüderie ist eine Art", "Stendhal"),
    # French: <div class="citation">, the source in a list after it.
    "quote_fr_cezanne.html": (
        "fr",
        "Paul Cézanne",
        "Toute ma vie, j'ai travaillé",
        "Paul Cézanne",
    ),
    # Spanish: «…» with the author in a list nested under it.
    "quote_es_fiesta.html": (
        "es",
        "Fiesta",
        "El primer mérito de un cuadro",
        "Eugène Delacroix",
    ),
    # Portuguese: the quote in a list, "- Fonte: Author." indented after it.
    "quote_pt_comic_sans.html": (
        "pt",
        "Comic Sans",
        "Se você ama a Comic Sans",
        "Vincent Connare",
    ),
    # Hebrew: a bare list of quotes on the person's own page.
    "quote_he_richter.html": ("he", "הדוויג ריכטר", "דמוקרטיה היא", "הדוויג ריכטר"),
    # Chinese: "quote。—— author 《work》".
    "quote_zh_hangzhou.html": ("zh", "杭州市", "江南忆，最忆是杭州。", "白居易"),
    # Arabic: a paragraph between «…».
    "quote_ar_einstein.html": (
        "ar",
        "ألبرت أينشتاين",
        "شيئان لا حدود لهما",
        "ألبرت أينشتاين",
    ),
    # Hindi: one quote per list, no marks.
    "quote_hi_gupt.html": ("hi", "मन्मथनाथ गुप्त", "प्रगतिशील होना", "मन्मथनाथ गुप्त"),
}


@pytest.mark.parametrize("fixture", sorted(QUOTES))
def test_quote_of_the_day_reads_each_wikiquotes_layout(fixture):
    from zimi.previews import _extract_preview_wikiquote

    lang, title, quote, author = QUOTES[fixture]
    got = {"title": None}
    _extract_preview_wikiquote(_fixture(fixture), got, title, lang)
    assert (got.get("blurb") or "").startswith("“" + quote), got
    assert got["blurb"].endswith("”")
    assert (got.get("attribution") or "").startswith(author), got


def test_a_quote_in_another_script_is_passed_over_for_one_in_the_wikis_own():
    from zimi.previews import _extract_preview_wikiquote

    page = (
        "<ul><li>It is hard to win an argument with a smart person, but it is "
        "damn near impossible to win an argument with a stupid person.</li></ul>"
        "<ul><li>想要吵贏一個聰明的人是很困難的，但是想要吵贏一個智障根本幾乎不可能。</li></ul>"
    )
    got = {"title": None}
    _extract_preview_wikiquote(page, got, "比爾·莫瑞", "zh")
    assert got["blurb"].startswith("“想要吵贏")
    assert got["attribution"] == "比爾·莫瑞"


def test_a_translation_label_and_a_disambiguation_notice_are_not_the_quote():
    from zimi.previews import _extract_preview_wikiquote

    # he.wikiquote gives a film's English line, then its translation.
    page = (
        "<ul><li>\".You can't stop the time Charlie, Time is changing, People are "
        'changing"<ul><li>תרגום: "אתה לא יכול לעצור את הזמן צ\'רלי, הזמן משתנה, '
        'אנשים משתנים."</li></ul></li></ul>'
    )
    got = {"title": None}
    _extract_preview_wikiquote(page, got, "כבלים", "he")
    assert got["blurb"].startswith("“אתה לא יכול"), got
    # fr.wikiquote opens a disambiguation page with an italic notice.
    page = (
        '<dl><dd><div class=""><i>Cette page d’homonymie répertorie les '
        "différents sujets et articles partageant un même nom.</i></div></dd></dl>"
    )
    got = {"title": None}
    _extract_preview_wikiquote(page, got, "Disque", "fr")
    assert not got.get("blurb")


def test_a_chinese_lead_sentence_is_a_blurb():
    from zimi.previews import _extract_preview_blurb

    assert _extract_preview_blurb("<p>鄞州区是浙江省宁波市的一个市辖区。</p>") == (
        "鄞州区是浙江省宁波市的一个市辖区。"
    )


def test_a_blurb_has_no_space_before_the_mark_after_a_link():
    from zimi.previews import _extract_preview_blurb

    page = (
        '<p><i><a href="Baby_Grand">"Baby Grand"</a></i> is the fourth single off '
        "<a href=\"Billy_Joel\">Billy Joel</a>'s album <i><a href=\"The_Bridge\">The Bridge</a></i>. "
        'A duet with <a href="Ray_Charles">Ray Charles</a>, the song.</p>'
    )
    assert _extract_preview_blurb(page) == (
        "\"Baby Grand\" is the fourth single off Billy Joel's album The Bridge. A duet with Ray Charles, the song."
    )


def _en_word(body, categories=""):
    from zimi.previews import _extract_preview_wiktionary

    html = (
        '<body lang="en"><section><h2 id="English">English</h2><section>'
        '<h3 id="Noun">Noun</h3><ol><li>%s</li></ol>%s</section></section></body>'
    )
    result = {}
    _extract_preview_wiktionary(html % (body, categories), "wiktionary_en_all", result, "en", "word")
    return result


def _category(name):
    return '<link rel="mw:PageProp/Category" href="./Category:%s#WORD"/>' % name


@pytest.mark.parametrize(
    "body, categories",
    [
        ("an act", _category("English_vulgarities")),
        ("an act", _category("en:Sex")),
        ("an act", _category("Termes_vulgaires_en_français")),
        ("an act", _category("Вульгарные_выражения/ru")),
        (
            '<span class="ib-brac">(</span><span class="ib-content qualifier-content">'
            '<span class="usage-label-sense"><span class="ib-content">offensive</span></span>'
            "</span> an act",
            "",
        ),
    ],
)
def test_a_word_the_wiki_files_as_crude_is_passed_over(body, categories):
    got = _en_word(body, categories)
    assert got.get("crude") is True and not got.get("blurb"), got


def test_a_page_whose_config_lists_a_crude_category_is_passed_over():
    # mwoffliner keeps categories only in the head's page config, outside the language section (Simple English Wiktionary's "oral sex")
    head = '<script>RLCONF={"wgCategories":["Nouns","Multiword terms","Uncountable nouns","Sex"],"wgPageViewLanguage":"en"};</script>'
    got = _en_word("a type of sex")
    assert not got.get("crude")
    from zimi.previews import _extract_preview_wiktionary

    result = {}
    html = head + '<body lang="en"><section><h2 id="English">English</h2><section><h3 id="Noun">Noun</h3><ol><li>a type of sex</li></ol></section></section></body>'
    _extract_preview_wiktionary(html, "wiktionary_en-simple", result, "en", "word")
    assert result.get("crude") is True, result
    ok = {}
    _extract_preview_wiktionary(html.replace('"Sex"', '"Places in Essex"'), "wiktionary_en-simple", ok, "en", "word")
    assert not ok.get("crude"), ok


def test_an_ordinary_word_is_not_crude():
    got = _en_word("a thing", _category("English_lemmas") + _category("en:Colors"))
    assert not got.get("crude") and got.get("blurb") == "a thing", got


def test_the_card_passes_over_a_crude_word():
    from zimi.http import _random_pick_verdict

    assert _random_pick_verdict(
        {"path": "A/x"},
        {"thumbnail": None, "blurb": "a sense", "crude": True},
        is_gutenberg=False,
        is_wiktionary=True,
        is_wikiquote=False,
        require_thumb=True,
    ) == "fallback"


def test_vulgar_latin_etymology_is_not_a_crude_word():
    from zimi import previews

    latin = '<a href="/Category:English_terms_derived_from_Vulgar_Latin">x</a>'
    crude = '<a href="/Category:English_vulgarities">x</a>'
    page = '"wgCategories":["Nouns","English terms derived from Vulgar Latin"]'
    assert not previews._WIKT_CRUDE_RE.search(latin)
    assert not previews._WIKT_PAGE_CRUDE_RE.search(page)
    assert previews._WIKT_CRUDE_RE.search(crude)


# ---- from test_discover_say_lang.py ----
# The Discover card's Say speaks the language the server knows, not the
# guess a client makes from a file name.
#
# A Wiktionary or Wikiquote write the word or quote of the day in their own
# language.  The Random endpoint /random?zim=...&day=... (which the Discover
# strip reads for the day's cards) carries that language on the card, so the
# card's Say button reads it back and speaks it, the same way the Dictionary
# does.
#
# Run: pytest tests/test_discover_say_lang.py -v
import datetime
import json
import os
import sys
import threading
import urllib.request

import pytest

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import zimi.server as srv  # noqa: E402
from zimi import wiki  # noqa: E402

# A real English Wiktionary entry: the headword line, a Noun sense with a
# definition, so the word of the day is judicable from its HTML.
_WORD = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "fixtures",
    "discover_i18n",
    "wikt_en_kettle.html",
)

DAY = datetime.date(2026, 9, 25)


def _wiktionary_zim(path):
    """A one-article English Wiktionary (the word "kettle"), named without a
    language in its file name as Simple English builds are."""
    from conftest_zim import _Article
    from libzim.writer import Creator

    with open(_WORD, encoding="utf-8") as f:
        page = f.read()
    with Creator(path).config_indexing(False, "eng") as creator:
        creator.set_mainpath("kettle")
        creator.add_item(_Article("kettle", "kettle", page.encode("utf-8")))
        for key, value in (
            ("Scraper", "mwoffliner 1.14.0"),
            ("Title", "wiktionary_en_simple_all"),
            ("Name", "wiktionary_en_simple_all"),
            ("Language", "eng"),
            ("Description", "fixture"),
        ):
            creator.add_metadata(key, value)
    return path


@pytest.fixture
def served(tmp_path, monkeypatch):
    from http.server import ThreadingHTTPServer

    from zimi.http import ZimHandler

    zdir = tmp_path / "zims"
    zdir.mkdir()
    _wiktionary_zim(str(zdir / "wiktionary_en_simple_all_2026-07.zim"))
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    wiki._reset_for_tests()
    srv.load_cache(force=True)
    monkeypatch.setattr(wiki, "_today", lambda: DAY)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()


def _random(url, name):
    try:
        with urllib.request.urlopen(
            url + "/random?zim=" + name + "&day=" + DAY.strftime("%Y%m%d") + "&seed=1",
            timeout=15,
        ) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_the_discover_word_of_the_day_carries_the_word_zims_language(served):
    """A Wiktionary named without a language code still says its word in the
    language its metadata names: the discover card carries lang "en", and the
    client need not guess it from the file name."""
    status, card = _random(served, "wiktionary_en_simple_all")
    assert status == 200, card
    assert card["lang"] == "en", card
    # The language rides with the word itself, not a stale client guess.
    assert card["zim"] == "wiktionary_en_simple_all"
    assert card["path"]
