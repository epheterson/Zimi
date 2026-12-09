"""The emulated phone every browser test shares: 390 x 844, touch, mobile.

    from tests.phonekit import PHONE_VIEW, phone_args, phone_context

    ctx = browser.new_context(**phone_args(), service_workers="block")
    ctx = phone_context(browser, color_scheme="dark")
"""

PHONE_VIEW = {"width": 390, "height": 844}

# An iPhone with a home indicator: the games' shell keeps the indicator's strip clear for this user agent on a full-height window.
IPHONE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"


def phone_args(viewport=None, **extra):
    """Keyword arguments for `new_context` that make it a phone (a different `viewport` for a wider or taller one)."""
    return {"viewport": PHONE_VIEW if viewport is None else viewport, "has_touch": True, "is_mobile": True, **extra}


def phone_context(browser, viewport=None, **extra):
    """A browser context that is a phone: the viewport, touch and the mobile flag, plus whatever `extra` asks for."""
    return browser.new_context(**phone_args(viewport, **extra))


_ACCOUNT_KNOWN = "() => { try { return !!_accountId && JSON.parse(localStorage.getItem('zimi_pref_sync')).owner === _accountId; } catch (e) { return false; } }"
_NOTHING_PENDING = "() => { try { return !Object.keys(JSON.parse(localStorage.getItem('zimi_pref_sync')).pending || {}).length; } catch (e) { return true; } }"
ACCOUNT_WAIT_MS = 10_000


def set_app_theme(page, theme, articles=None, timeout=30_000):
    """Set Zimi's theme (and, if asked, the articles') on a page of a server that may be open.

    An open server signs the page in as its admin and settings sync with the account. A theme written before the page knows
    its account is not the account's, and the next load takes the account's older value over it. So wait for the account (a
    server with accounts off never has one: that wait times out and the write goes on), write, and wait until the account
    has taken it. Every test that sets the theme on a live server goes through here."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout

    page.wait_for_function("() => typeof _setAppTheme === 'function' && typeof _setArticleTheme === 'function'", timeout=timeout)
    try:
        page.wait_for_function(_ACCOUNT_KNOWN, timeout=ACCOUNT_WAIT_MS)
    except PlaywrightTimeout:
        pass
    page.evaluate("([app, articles]) => { _setAppTheme(app); if (articles) _setArticleTheme(articles); }", [theme, articles])
    page.wait_for_function(_NOTHING_PENDING, timeout=timeout)
